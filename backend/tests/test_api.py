from datetime import timedelta

from sqlalchemy import select

from app.analysis import compute_and_store
from app.db import utcnow
from app.games import get_game
from app.models import AuthToken, Subscription, User

CREDS = {"email": "Tester@Example.com", "password": "correct horse battery"}


def _register(client):
    resp = client.post("/api/auth/register", json=CREDS)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/ready").status_code == 200


def test_csrf_header_required(client):
    resp = client.post("/api/auth/login", json=CREDS, headers={"X-Requested-With": ""})
    assert resp.status_code == 403


def test_register_login_me_logout(client):
    me = _register(client)
    assert me["email"] == "tester@example.com" and not me["verified"] and not me["pro"]
    assert client.post("/api/auth/register", json=CREDS).status_code == 409
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={**CREDS, "password": "wrong password!"}).status_code == 401
    assert client.post("/api/auth/login", json=CREDS).status_code == 200
    assert client.get("/api/auth/me").json()["email"] == "tester@example.com"


def test_short_password_rejected(client):
    assert client.post("/api/auth/register", json={"email": "a@b.cz", "password": "short"}).status_code == 422


def test_password_change_invalidates_old_session(client, session):
    _register(client)
    old_cookie = client.cookies.get("session")
    user = session.scalars(select(User)).one()
    user.password_hash = "changed"
    session.commit()
    client.cookies.set("session", old_cookie)
    assert client.get("/api/auth/me").status_code == 401


def test_games_and_free_stats(client, session, maxa_draws):
    assert any(g["slug"] == "maxa" for g in client.get("/api/games").json())
    assert client.get("/api/games/maxa/stats").status_code == 404
    compute_and_store(session, get_game("maxa"))
    stats = client.get("/api/games/maxa/stats").json()
    assert stats["draws_count"] == 300
    assert set(stats["slices"]) == {"all", "odpoledne", "vecer"}
    assert "numbers" not in stats["slices"]["all"]["pools"]["main"]  # PRO data stays private
    assert len(client.get("/api/games/maxa/draws?limit=5").json()) == 5
    assert client.get("/api/games/nope/stats").status_code == 404


def test_pro_requires_active_subscription(client, session, maxa_draws):
    compute_and_store(session, get_game("maxa"))
    assert client.get("/api/games/maxa/pro").status_code == 401
    _register(client)
    assert client.get("/api/games/maxa/pro").status_code == 402
    user = session.scalars(select(User)).one()
    session.add(Subscription(user_id=user.id, plan="weekly", status="active",
                             valid_until=utcnow() + timedelta(days=7)))
    session.commit()
    pro = client.get("/api/games/maxa/pro?slice=vecer").json()
    assert pro["slice"] == "vecer" and len(pro["pools"]["main"]["numbers"]) == 49
    assert pro["pools"]["main"]["backtest"]["rules"]


def test_checkout_needs_verified_email_and_consent(client, session):
    _register(client)
    assert client.post("/api/billing/checkout", json={"plan": "weekly"}).status_code == 403
    token_row = session.scalars(select(AuthToken)).one()
    # The raw token is only mailed; simulate the link by issuing a known one.
    from app.security import new_one_time_token

    raw, digest = new_one_time_token()
    token_row.token_hash = digest
    session.commit()
    assert client.post("/api/auth/verify", json={"token": raw}).status_code == 200
    assert client.post("/api/auth/verify", json={"token": raw}).status_code == 400  # one-time
    resp = client.post("/api/billing/checkout", json={"plan": "weekly"})
    assert resp.status_code == 400  # consent missing
    resp = client.post("/api/billing/checkout",
                       json={"plan": "weekly", "accept_terms": True, "waive_withdrawal": True})
    assert resp.status_code == 503  # Stripe not configured in tests


def test_delete_account(client, session):
    _register(client)
    assert client.request("DELETE", "/api/auth/me", json={"password": "nope"}).status_code == 401
    assert client.request("DELETE", "/api/auth/me", json={"password": CREDS["password"]}).status_code == 204
    assert session.scalars(select(User)).first() is None
