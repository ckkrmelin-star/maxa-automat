import pytest
from sqlalchemy import select

from app.db import utcnow
from app.models import Analysis, Draw, User

ADMIN = {"email": "Admin@Example.com", "password": "correct horse battery"}
OTHER = {"email": "user@example.com", "password": "correct horse battery"}
EJ_CSV = ("drawn_at,slot,line,main,euro\n"
          "2024-01-05 20:00,,1,1 2 3 4 5,1 2\n"
          "2024-01-12 20:00,,1,6 7 8 9 10,3 4\n"
          "2024-01-19 20:00,,1,6 7 8 9 99,3 4\n")


@pytest.fixture()
def admin_env(monkeypatch, db_url):
    from app import config

    monkeypatch.setenv("APP_ADMIN_EMAILS", "someone@else.cz, admin@example.com")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def _login(client, session, creds, verified=True):
    assert client.post("/api/auth/register", json=creds).status_code == 201
    if verified:
        user = session.scalars(select(User).where(User.email == creds["email"].lower())).one()
        user.email_verified_at = utcnow()
        session.commit()


def _upload(client, text, dry_run=False, name="data.csv"):
    return client.post("/api/admin/games/eurojackpot/import", files={"file": (name, text.encode(), "text/csv")},
                       data={"dry_run": "true" if dry_run else "false"})


def test_non_admin_is_rejected(client, session, admin_env):
    assert client.get("/api/admin/games/eurojackpot/draws").status_code == 401
    _login(client, session, OTHER)
    assert client.get("/api/auth/me").json()["admin"] is False
    assert client.get("/api/admin/games/eurojackpot/draws").status_code == 403
    assert _upload(client, EJ_CSV).status_code == 403
    assert client.get("/api/admin/template/eurojackpot.csv").status_code == 403


def test_unverified_admin_is_rejected(client, session, admin_env):
    _login(client, session, ADMIN, verified=False)
    assert client.get("/api/auth/me").json()["admin"] is False
    assert client.get("/api/admin/games/eurojackpot/draws").status_code == 403


def test_csrf_header_required_for_upload(client, session, admin_env):
    _login(client, session, ADMIN)
    resp = client.post("/api/admin/games/eurojackpot/import", files={"file": ("a.csv", b"x", "text/csv")},
                       headers={"X-Requested-With": ""})
    assert resp.status_code == 403


def test_dry_run_then_import_recomputes(client, session, admin_env):
    _login(client, session, ADMIN)
    assert client.get("/api/auth/me").json()["admin"] is True
    dry = _upload(client, EJ_CSV, dry_run=True).json()
    assert dry["dry_run"] and (dry["parsed"], dry["valid"], dry["inserted"], dry["duplicates"]) == (3, 2, 0, 0)
    assert dry["errors"][0]["row"] == 4 and dry["draws_count"] == 0
    assert session.scalar(select(Draw.id)) is None

    res = _upload(client, EJ_CSV).json()
    assert (res["inserted"], res["draws_count"], res["recomputed"]) == (2, 2, True)
    assert session.scalars(select(Analysis).where(Analysis.game == "eurojackpot")).first().draws_count == 2
    stats = client.get("/api/games/eurojackpot/stats").json()
    assert stats["draws_count"] == 2

    again = _upload(client, EJ_CSV).json()
    assert (again["inserted"], again["duplicates"], again["recomputed"]) == (0, 2, False)


def test_json_upload_and_bad_files(client, session, admin_env):
    _login(client, session, ADMIN)
    body = '[{"drawn_at": "2024-01-05T20:00", "numbers": {"main": [1,2,3,4,5], "euro": [1,2]}}]'
    assert _upload(client, body, name="d.json").json()["inserted"] == 1
    assert _upload(client, "").status_code == 400
    bad = _upload(client, "{oops", name="d.json").json()
    assert bad["inserted"] == 0 and bad["error_count"] == 1
    assert client.post("/api/admin/games/nope/import", files={"file": ("a.csv", b"x", "text/csv")}).status_code == 404


def test_upload_size_limit(client, session, admin_env, monkeypatch):
    from app import config

    _login(client, session, ADMIN)
    monkeypatch.setenv("APP_UPLOAD_MAX_BYTES", "100")
    config.get_settings.cache_clear()
    assert _upload(client, EJ_CSV * 3).status_code == 413


def test_add_list_and_delete_single_draw(client, session, admin_env):
    _login(client, session, ADMIN)
    draw = {"drawn_at": "2024-05-01T18:10", "slot": "vecer", "numbers": {"main": [1, 2, 3, 4, 5, 6]}}
    resp = client.post("/api/admin/games/maxa/draws", json=draw)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["draws_count"] == 1 and created["recomputed"]
    assert created["draw"]["source_id"] == "2024-05-01|vecer" and created["draw"]["manual"]
    assert client.post("/api/admin/games/maxa/draws", json=draw).status_code == 409
    bad = {**draw, "numbers": {"main": [1, 2, 3, 4, 5, 50]}}
    resp = client.post("/api/admin/games/maxa/draws", json=bad)
    assert resp.status_code == 422 and "1–49" in resp.json()["detail"]

    listing = client.get("/api/admin/games/maxa/draws?limit=10").json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == created["draw"]["id"]

    draw_id = created["draw"]["id"]
    assert client.delete(f"/api/admin/games/sportka/draws/{draw_id}").status_code == 404
    deleted = client.delete(f"/api/admin/games/maxa/draws/{draw_id}").json()
    assert deleted["draws_count"] == 0
    assert client.get("/api/games/maxa/stats").status_code == 404  # stale statistics were dropped
    assert client.delete(f"/api/admin/games/maxa/draws/{draw_id}").status_code == 404


def test_template_and_recompute(client, session, admin_env, maxa_draws):
    _login(client, session, ADMIN)
    resp = client.get("/api/admin/template/eurojackpot.csv")
    assert resp.status_code == 200 and resp.text.startswith("drawn_at,slot,line,main,euro\n")
    assert "attachment" in resp.headers["content-disposition"]
    res = client.post("/api/admin/games/maxa/recompute").json()
    assert res == {"recomputed": True, "draws_count": 300}
