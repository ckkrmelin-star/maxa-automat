"""Uložené sady generátoru: uložení, vyhodnocení proti dalším tahům, vlastnictví (IDOR) a smazání s účtem."""
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app.models import SavedSet
from tests.test_generator import HESLO, prihlas_s_pristupem

SADA = {"nazev": "Moje kombi", "hra": "maxa", "metoda": "ziva_vlna", "pocet": 8, "parametry": {"ema": 120},
        "cisla": {"main": [10, 11, 12, 13, 14, 15, 16, 17]},
        "rozpis": {"typ": "kombi", "rezim": "struktura", "struktura": {"3": 1, "2": 2, "1": 1}}}


def _pridej_tahy(db, cisla_tahu):
    """Tahy MAXA po posledním tahu fixture (od 1. 7. 2025)."""
    from app.ingest import uloz_tahy
    from app.sources.types import VstupniTah

    start = datetime(2025, 7, 1, 18, 10)
    uloz_tahy(db, [VstupniTah("maxa", f"po-{i}", 1, start + timedelta(days=i), "vecer", {"main": c})
                   for i, c in enumerate(cisla_tahu)])


def test_ulozeni_a_vyhodnoceni_sady(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    r = klient.post("/api/sady", json=SADA)
    assert r.status_code == 201, r.text
    sada = r.json()
    assert sada["pocet_sazek"] == 4 and sada["metoda_nazev"].startswith("Živá Vlna")
    assert sada["parametry"]["parametry"]["ema"] == 120 and sada["parametry"]["pocet"] == 8
    assert sada["po_tahu"] == "2025-05-30T18:00"  # poslední tah fixture
    assert sada["vyhodnoceni"]["cilovy_tah"] is None and sada["vyhodnoceni"]["tahy"] == []

    _pridej_tahy(relace_db, [[10, 11, 12, 13, 40, 41], [15, 16, 30, 31, 32, 33], [1, 2, 3, 4, 5, 6]])
    detail = klient.get(f"/api/sady/{sada['id']}").json()
    vyh = detail["vyhodnoceni"]
    assert vyh["cilovy_tah"]["drawn_at"] == "2025-07-01T18:10"
    assert [t["zasahy"]["main"] for t in vyh["tahy"]] == [[10, 11, 12, 13], [15, 16], []]
    # sázky: [10,11,12] [13,14] [15,16] [17]
    assert vyh["tahy"][0]["sazky"] == ["3", "1", "0", "0"] and vyh["tahy"][0]["plne_shody"] == 1
    assert vyh["tahy"][1]["sazky"] == ["0", "0", "2", "0"] and vyh["tahy"][1]["plne_shody"] == 1
    assert vyh["tahy"][2]["plne_shody"] == 0
    assert vyh["souhrn"] == {"tahu": 3, "max_zasahu": 4, "prumer_zasahu": 2.0,
                             "nahoda_prumer": round(8 * 6 / 49, 3), "plne_shody": 2}
    assert detail["upozorneni"]

    seznam = klient.get("/api/sady").json()
    assert [s["id"] for s in seznam] == [sada["id"]] and seznam[0]["souhrn"]["tahu"] == 3


def test_sada_bez_rozpisu_a_neplatna_data(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    bez = SADA | {"rozpis": None}
    r = klient.post("/api/sady", json=bez)
    assert r.status_code == 201 and r.json()["pocet_sazek"] == 0
    assert klient.post("/api/sady", json=SADA | {"cisla": {"main": [0, 1]}}).status_code == 400
    assert klient.post("/api/sady", json=SADA | {"metoda": "x"}).status_code == 400
    assert klient.post("/api/sady", json=SADA | {"hra": "sportka", "rozpis": None}).status_code == 402
    assert klient.post("/api/sady", json=SADA | {"hra": "nic"}).status_code == 404
    assert klient.post("/api/sady", json=SADA | {"nazev": ""}).status_code == 422


def test_cizi_sadu_nelze_cist_ani_smazat(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db, email="a@example.com")
    sada_id = klient.post("/api/sady", json=SADA).json()["id"]
    prihlas_s_pristupem(klient, relace_db, email="b@example.com")  # klient je teď přihlášený jako B
    assert klient.get(f"/api/sady/{sada_id}").status_code == 404
    assert klient.delete(f"/api/sady/{sada_id}").status_code == 404
    assert klient.get("/api/sady").json() == []
    assert klient.get("/api/sady/999999").status_code == 404

    assert klient.post("/api/auth/login", json={"email": "a@example.com", "password": HESLO}).status_code == 200
    assert klient.delete(f"/api/sady/{sada_id}").status_code == 204
    assert klient.get(f"/api/sady/{sada_id}").status_code == 404


def test_neprihlaseny_nema_pristup_k_sadam(klient, url_testovaci_db):
    assert klient.get("/api/sady").status_code == 401
    assert klient.post("/api/sady", json=SADA).status_code == 401


def test_smazani_uctu_smaze_sady(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    assert klient.post("/api/sady", json=SADA).status_code == 201
    assert relace_db.scalar(select(func.count()).select_from(SavedSet)) == 1
    r = klient.request("DELETE", "/api/auth/me", json={"password": HESLO})
    assert r.status_code == 204, r.text
    relace_db.expire_all()
    assert relace_db.scalar(select(func.count()).select_from(SavedSet)) == 0
