import pytest
from sqlalchemy import select

from app.db import ted_utc
from app.models import Analysis, Draw, User

ADMIN = {"email": "Admin@Example.com", "password": "correct horse battery"}
OTHER = {"email": "user@example.com", "password": "correct horse battery"}
EJ_CSV = ("drawn_at,slot,line,main,euro\n"
          "2024-01-05 20:00,,1,1 2 3 4 5,1 2\n"
          "2024-01-12 20:00,,1,6 7 8 9 10,3 4\n"
          "2024-01-19 20:00,,1,6 7 8 9 99,3 4\n")


@pytest.fixture()
def prostredi_spravce(monkeypatch, url_testovaci_db):
    from app import config

    monkeypatch.setenv("APP_ADMIN_EMAILS", "someone@else.cz, admin@example.com")
    config.nacti_nastaveni.cache_clear()
    yield
    config.nacti_nastaveni.cache_clear()


def _prihlas(klient, relace_db, creds, verified=True):
    assert klient.post("/api/auth/register", json=creds).status_code == 201
    if verified:
        user = relace_db.scalars(select(User).where(User.email == creds["email"].lower())).one()
        user.email_verified_at = ted_utc()
        relace_db.commit()


def _nahraj(klient, text, dry_run=False, name="data.csv"):
    return klient.post("/api/admin/games/eurojackpot/import", files={"file": (name, text.encode(), "text/csv")},
                       data={"dry_run": "true" if dry_run else "false"})


def test_nespravce_je_odmitnut(klient, relace_db, prostredi_spravce):
    assert klient.get("/api/admin/games/eurojackpot/draws").status_code == 401
    _prihlas(klient, relace_db, OTHER)
    assert klient.get("/api/auth/me").json()["admin"] is False
    assert klient.get("/api/admin/games/eurojackpot/draws").status_code == 403
    assert _nahraj(klient, EJ_CSV).status_code == 403
    assert klient.get("/api/admin/template/eurojackpot.csv").status_code == 403


def test_neovereny_spravce_je_odmitnut(klient, relace_db, prostredi_spravce):
    _prihlas(klient, relace_db, ADMIN, verified=False)
    assert klient.get("/api/auth/me").json()["admin"] is False
    assert klient.get("/api/admin/games/eurojackpot/draws").status_code == 403


def test_nahrani_vyzaduje_csrf_hlavicku(klient, relace_db, prostredi_spravce):
    _prihlas(klient, relace_db, ADMIN)
    resp = klient.post("/api/admin/games/eurojackpot/import", files={"file": ("a.csv", b"x", "text/csv")},
                       headers={"X-Requested-With": ""})
    assert resp.status_code == 403


def test_zkusebni_beh_pak_import_prepocita(klient, relace_db, prostredi_spravce):
    _prihlas(klient, relace_db, ADMIN)
    assert klient.get("/api/auth/me").json()["admin"] is True
    dry = _nahraj(klient, EJ_CSV, dry_run=True).json()
    assert dry["dry_run"] and (dry["parsed"], dry["valid"], dry["inserted"], dry["duplicates"]) == (3, 2, 0, 0)
    assert dry["errors"][0]["row"] == 4 and dry["draws_count"] == 0
    assert relace_db.scalar(select(Draw.id)) is None

    res = _nahraj(klient, EJ_CSV).json()
    assert (res["inserted"], res["draws_count"], res["recomputed"]) == (2, 2, True)
    assert relace_db.scalars(select(Analysis).where(Analysis.game == "eurojackpot")).first().draws_count == 2
    stats = klient.get("/api/games/eurojackpot/stats").json()
    assert stats["draws_count"] == 2

    again = _nahraj(klient, EJ_CSV).json()
    assert (again["inserted"], again["duplicates"], again["recomputed"]) == (0, 2, False)


def test_nahrani_json_a_vadne_soubory(klient, relace_db, prostredi_spravce):
    _prihlas(klient, relace_db, ADMIN)
    body = '[{"drawn_at": "2024-01-05T20:00", "numbers": {"main": [1,2,3,4,5], "euro": [1,2]}}]'
    assert _nahraj(klient, body, name="d.json").json()["inserted"] == 1
    assert _nahraj(klient, "").status_code == 400
    bad = _nahraj(klient, "{oops", name="d.json").json()
    assert bad["inserted"] == 0 and bad["error_count"] == 1
    assert klient.post("/api/admin/games/nope/import", files={"file": ("a.csv", b"x", "text/csv")}).status_code == 404


def test_limit_velikosti_nahravaneho_souboru(klient, relace_db, prostredi_spravce, monkeypatch):
    from app import config

    _prihlas(klient, relace_db, ADMIN)
    monkeypatch.setenv("APP_UPLOAD_MAX_BYTES", "100")
    config.nacti_nastaveni.cache_clear()
    assert _nahraj(klient, EJ_CSV * 3).status_code == 413


def test_pridani_vypis_a_smazani_jednoho_tahu(klient, relace_db, prostredi_spravce):
    _prihlas(klient, relace_db, ADMIN)
    draw = {"drawn_at": "2024-05-01T18:10", "slot": "vecer", "numbers": {"main": [1, 2, 3, 4, 5, 6]}}
    resp = klient.post("/api/admin/games/maxa/draws", json=draw)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["draws_count"] == 1 and created["recomputed"]
    assert created["draw"]["source_id"] == "2024-05-01|vecer" and created["draw"]["manual"]
    assert klient.post("/api/admin/games/maxa/draws", json=draw).status_code == 409
    bad = {**draw, "numbers": {"main": [1, 2, 3, 4, 5, 50]}}
    resp = klient.post("/api/admin/games/maxa/draws", json=bad)
    assert resp.status_code == 422 and "1–49" in resp.json()["detail"]

    listing = klient.get("/api/admin/games/maxa/draws?limit=10").json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == created["draw"]["id"]

    draw_id = created["draw"]["id"]
    assert klient.delete(f"/api/admin/games/sportka/draws/{draw_id}").status_code == 404
    deleted = klient.delete(f"/api/admin/games/maxa/draws/{draw_id}").json()
    assert deleted["draws_count"] == 0
    assert klient.get("/api/games/maxa/stats").status_code == 404  # zastaralé statistiky byly smazány
    assert klient.delete(f"/api/admin/games/maxa/draws/{draw_id}").status_code == 404


def test_sablona_a_prepocet(klient, relace_db, prostredi_spravce, tahy_maxa):
    _prihlas(klient, relace_db, ADMIN)
    resp = klient.get("/api/admin/template/eurojackpot.csv")
    assert resp.status_code == 200 and resp.text.startswith("drawn_at,slot,line,main,euro\n")
    assert "attachment" in resp.headers["content-disposition"]
    res = klient.post("/api/admin/games/maxa/recompute").json()
    assert res == {"recomputed": True, "draws_count": 300}
