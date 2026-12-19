import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

import app
from app.db import ted_utc
from app.games import najdi_hru
from app.karty.registr import KARTY, REGISTR, sluc_konfiguraci
from app.karty.zaklad import ChybaParametru
from app.models import Draw, Subscription, User
from tests.regrese_karet import ocekavane_karty

FIXTURES = Path(__file__).parent / "fixtures"
ADMIN = {"email": "admin@example.com", "password": "correct horse battery"}


class PevneDatum(datetime):
    """Den příštího tahu ve fixture: čtvrtek 17. 12. 2026."""

    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 17, 12, 0, tzinfo=tz)


def _historie_maxa() -> list[Draw]:
    """Seed MAXA v tvaru, ze kterého vznikla fixture: sváteční dvojice ještě jako dva odpolední tahy.

    Import historie je od migrace 0004 převádí na večerní + odpolední tah; regresní test karet ale
    porovnává kód nad stejnými vstupy, proto řádky skládá postaru (bez té úpravy).
    """
    from app.importer import VysledekRozboru, _posbirej

    data = json.loads((Path(app.__file__).parents[1] / "seed" / "maxa_full_chronological.json").read_text())
    radky = ((i + 1, {"day": day, "slot": slot, "numbers": {"main": nums}, "meta": {}})
             for i, (nums, day, slot) in enumerate(zip(data["draws"], data["dates"], data["times"], strict=False)))
    res = _posbirej(najdi_hru("maxa"), VysledekRozboru(), radky)
    draws = [Draw(game="maxa", source_id=t.source_id, line=t.line, drawn_at=t.drawn_at, slot=t.slot,
                  numbers=t.numbers, meta={}) for t in res.draws]
    return sorted(draws, key=lambda d: (d.drawn_at, d.line))


def test_vychozi_registr_dava_stejne_vysledky_jako_puvodni_karty(monkeypatch):
    """Celá historie MAXA: data každé karty = výstup analýzy před zavedením registru (fixture)."""
    import app.analysis as analysis

    monkeypatch.setattr(analysis, "datetime", PevneDatum)
    game = najdi_hru("maxa")
    data = json.loads(json.dumps(analysis.sestav_analyzu(game, _historie_maxa())))
    old = json.loads((FIXTURES / "analyza_maxa_puvodni.json").read_text())
    assert set(data["slices"]) == set(old["slices"])
    for name in data["slices"]:
        new = {k["klic"]: k["data"] for k in analysis.pro_pohled(data, name)["karty"]}
        expected = ocekavane_karty(old, game.verejna_data(), name)
        assert set(new) == set(expected), name
        for klic, value in expected.items():
            assert new[klic] == value, f"{name}/{klic}"


def test_registr_ma_jedinecne_klice_a_platne_vychozi_hodnoty():
    assert len(KARTY) == len(REGISTR) >= 40
    for hra in ("maxa", "eurojackpot", "rychla6", "keno"):
        game = najdi_hru(hra)
        for karta in REGISTR:
            assert karta.klic.isascii() and karta.klic == karta.klic.lower()
            assert karta.over_parametry(game, karta.vychozi_parametry(game)) == karta.vychozi_parametry(game)


def test_validace_parametru():
    game = najdi_hru("maxa")
    hazard = KARTY["hazard"]
    assert hazard.over_parametry(game, {"top": 7})["top"] == 7
    assert hazard.over_parametry(game, {"top": 7.0})["top"] == 7
    assert hazard.over_parametry(game, {})["pocet"] == 6  # výchozí počet pro 6 ze 49
    for bad in ({"top": 0}, {"top": 21}, {"top": 2.5}, {"top": "5"}, {"top": True}, {"neznamy": 1},
                {"zmrzle_mezera": "x"}):
        with pytest.raises(ChybaParametru):
            hazard.over_parametry(game, bad)
    with pytest.raises(ChybaParametru):
        KARTY["zivy_rozbor"].over_parametry(game, {"zobrazit_audit": 1})


def test_neplatny_ulozeny_parametr_se_nahradi_vychozim():
    game = najdi_hru("maxa")
    konf = sluc_konfiguraci(game, {"hazard": {"enabled": False, "public": True, "position": 1,
                                              "params": {"top": 999, "ema": 200}}})
    hazard = next(n for n in konf if n.klic == "hazard")
    assert (hazard.enabled, hazard.public, hazard.params["top"], hazard.params["ema"]) == (False, True, 5, 200)
    assert konf[0].klic == "nejcastejsi_cisla" and konf[1].klic == "hazard"  # pozice 1 = hned za první


@pytest.fixture()
def spravce_s_predplatnym(monkeypatch, klient, relace_db, tahy_maxa):
    from app import config

    monkeypatch.setenv("APP_ADMIN_EMAILS", ADMIN["email"])
    config.nacti_nastaveni.cache_clear()
    assert klient.post("/api/auth/register", json=ADMIN).status_code == 201
    user = relace_db.scalars(select(User)).one()
    user.email_verified_at = ted_utc()
    relace_db.add(Subscription(user_id=user.id, product="maxa", plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=7)))
    relace_db.commit()
    yield klient
    config.nacti_nastaveni.cache_clear()


def _karty(klient, pro=True, slice_name="all") -> dict:
    if pro:
        return {k["klic"]: k for k in klient.get(f"/api/games/maxa/pro?slice={slice_name}").json()["karty"]}
    return {k["klic"]: k for k in klient.get("/api/games/maxa/stats").json()["slices"][slice_name]["karty"]}


def _uloz(klient, *items):
    return klient.put("/api/admin/games/maxa/cards", json=list(items))


def _polozka(cfg: dict, klic: str, **zmena) -> dict:
    k = next(k for k in cfg["karty"] if k["klic"] == klic)
    return {"card_key": klic, "enabled": k["enabled"], "public": k["public"], "position": k["position"],
            "params": k["params"]} | zmena


def test_spravce_meni_karty_a_vystup_se_prepocita(spravce_s_predplatnym):
    klient = spravce_s_predplatnym
    cfg = klient.get("/api/admin/games/maxa/cards").json()
    hazard = next(k for k in cfg["karty"] if k["klic"] == "hazard")
    assert hazard["applicable"] and hazard["params"]["top"] == 5 and hazard["params"]["ema"] == 150
    assert {s["nazev"] for s in hazard["schema"]} >= {"top", "ema", "okno_kratke", "zmrzle_mezera"}
    assert not next(k for k in cfg["karty"] if k["klic"] == "dalsi_osudi")["applicable"]

    resp = _uloz(klient, _polozka(cfg, "hazard", params={"top": 3}))
    assert resp.status_code == 200 and resp.json()["prepocet"]["recomputed"]
    assert len(_karty(klient)["hazard"]["data"]["top"]) == 3

    cfg = resp.json()
    _uloz(klient, _polozka(cfg, "turnaj", enabled=False), _polozka(cfg, "hazard", public=True, position=0))
    pro, free = _karty(klient, slice_name="vecer"), _karty(klient, pro=False, slice_name="vecer")
    assert "turnaj" not in pro and "hazard" in free and free["hazard"]["verejna"]
    assert list(free)[:2] == ["nejcastejsi_cisla", "hazard"] and "srovnavaci_tabulka" not in free
    saved = {k["klic"]: k for k in klient.get("/api/admin/games/maxa/cards").json()["karty"]}
    assert saved["hazard"]["params"]["top"] == 3 and saved["turnaj"]["enabled"] is False


def test_spravce_dostane_chybu_pri_neplatnem_parametru(spravce_s_predplatnym):
    klient = spravce_s_predplatnym
    cfg = klient.get("/api/admin/games/maxa/cards").json()
    for item in (_polozka(cfg, "hazard", params={"top": 1000}), _polozka(cfg, "hazard", params={"nic": 1}),
                 {"card_key": "neexistuje", "enabled": True, "public": False, "position": 0}):
        resp = _uloz(klient, item)
        assert resp.status_code == 422, item
    assert klient.get("/api/admin/games/nope/cards").status_code == 404


def test_pro_vyzaduje_predplatne_konkretni_hry(klient, relace_db, tahy_maxa):
    from app.analysis import spocitej_a_uloz

    spocitej_a_uloz(relace_db, najdi_hru("maxa"))
    assert klient.post("/api/auth/register", json=ADMIN).status_code == 201
    user = relace_db.scalars(select(User)).one()
    relace_db.add(Subscription(user_id=user.id, product="sportka", plan="weekly", status="active",
                               valid_until=ted_utc() + timedelta(days=7)))
    relace_db.commit()
    assert klient.get("/api/games/maxa/pro").status_code == 402
    assert klient.get("/api/admin/games/maxa/cards").status_code == 403
