"""Generátor: metody a jejich parametry, výběr se zpětným testem, rozpis do sázek, ceny, CSV a přístup."""
import math
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import ted_utc
from app.games import GAMES
from app.generator import NADPIS, UPOZORNENI
from app.generator.metody import METODY
from app.generator.rozpis import zkraceny_rozpis
from app.generator.vyber import KROKY, kroky_v_rozpoctu
from app.models import CardConfig, Subscription, User

HESLO = "correct horse battery"


@pytest.fixture(autouse=True)
def _cista_pamet():
    from app.api.generator import vyber_limiter
    from app.generator import vyber

    vyber._PAMET.clear()
    vyber_limiter.vynuluj()
    yield
    vyber._PAMET.clear()


def prihlas_s_pristupem(klient, db, email="gen@example.com", product="maxa") -> User:
    """Zaregistruje uživatele (klient je pak přihlášený), ověří e-mail a dá mu předplatné produktu."""
    assert klient.post("/api/auth/register", json={"email": email, "password": HESLO}).status_code == 201
    user = db.scalars(select(User).where(User.email == email)).one()
    user.email_verified_at = ted_utc()
    if product:
        db.add(Subscription(user_id=user.id, product=product, plan="weekly", status="active",
                            valid_until=ted_utc() + timedelta(days=7)))
    db.commit()
    return user


def test_pristup_jen_s_predplatnym_dane_loterie(klient, relace_db, tahy_maxa):
    assert klient.get("/api/generator/maxa/metody").status_code == 401
    prihlas_s_pristupem(klient, relace_db)
    assert klient.get("/api/generator/maxa/metody").status_code == 200
    assert klient.get("/api/generator/sportka/metody").status_code == 402
    assert klient.post("/api/generator/sportka/vyber", json={"metoda": "ziva_vlna"}).status_code == 402
    rozpis = {"cisla": {"main": [1, 2, 3, 4, 5, 6]}, "typ": "sloupec", "rezim": "plny"}
    assert klient.post("/api/generator/sportka/rozpis", json=rozpis).status_code == 402
    assert klient.get("/api/generator/sportka/rozpis.csv?typ=sloupec&rezim=plny&c_main=1,2,3,4,5,6").status_code == 402
    assert klient.get("/api/generator/neexistuje/metody").status_code == 404


def test_metody_maji_parametry_a_vychozi_hodnoty_z_konfigurace_karty(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    relace_db.add(CardConfig(game="maxa", card_key="ziva_vlna", enabled=True, public=False, position=0,
                             params={"ema": 77}))
    relace_db.commit()
    data = klient.get("/api/generator/maxa/metody").json()
    metody = {m["klic"]: m for m in data["metody"]}
    assert {"ziva_vlna", "krizovy_prunik", "turnaj", "finalni_desitka"} <= set(metody)
    assert metody["ziva_vlna"]["vychozi"]["ema"] == 77
    assert metody["krizovy_prunik"]["vychozi"]["ema"] == 150
    schema = {p["nazev"]: p for p in metody["ziva_vlna"]["schema"]}
    assert schema["ema"]["vychozi"] == 77 and schema["ema"]["min"] == 2 and "pocet" not in schema
    assert {p["nazev"] for p in metody["turnaj"]["schema"]} >= {"strategie", "ema"}
    assert data["upozorneni"] == UPOZORNENI and data["nadpis"] == NADPIS
    assert [t["klic"] for t in data["typy_sazek"]] == ["kombi", "kombi_plus", "sestka"]
    assert data["casy_tahu"] == ["odpoledne", "vecer"]


def test_vyber_je_deterministicky_a_odpovida_pravidlu(klient, relace_db, tahy_maxa):
    from app.generator import vyber

    prihlas_s_pristupem(klient, relace_db)
    body = {"metoda": "ziva_vlna", "pocet": 8, "okno": 200, "kroky": 40, "parametry": {"ema": 100}}
    prvni = klient.post("/api/generator/maxa/vyber", json=body)
    assert prvni.status_code == 200, prvni.text
    vyber._PAMET.clear()
    druhy = klient.post("/api/generator/maxa/vyber", json=body).json()
    data = prvni.json()
    assert data == druhy
    hlavni = data["osudi"][0]
    assert len(hlavni["cisla"]) == 8 and len(set(hlavni["cisla"])) == 8
    assert hlavni["serazena"] == sorted(hlavni["cisla"])
    assert data["parametry"]["ema"] == 100 and data["upozorneni"] == UPOZORNENI

    # Stejné pravidlo spuštěné přímo na posledních 200 tazích dává stejná čísla.
    seqs = [sorted(t.numbers["main"]) for t in tahy_maxa][-200:]
    m = METODY["ziva_vlna"]
    p = m.vychozi(GAMES["maxa"]) | {"ema": 100}
    assert m.poradi(seqs, 49, 6, 8, p)[0][:8] == hlavni["cisla"]

    rozbor = hlavni["rozbor"]
    assert [r["c"] for r in rozbor] == hlavni["cisla"] and rozbor[0]["poradi"] == 1
    assert {"skore", "ema", "gap", "rezim"} <= set(rozbor[0])

    zt = hlavni["zpetny_test"]
    assert zt["kroky"] == 40 and zt["okno"] == 200 and not zt["omezeno"]
    assert zt["nahoda_prumer"] == round(8 * 6 / 49, 4)
    assert zt["ci95"][0] <= zt["prumer"] <= zt["ci95"][1]
    assert 0 <= zt["p"] <= 1
    assert sum(r["pozorovano"] for r in zt["rozdeleni"]) == 40
    assert math.isclose(sum(r["ocekavano"] for r in zt["rozdeleni"]), 40, abs_tol=0.05)


def test_vyber_dalsich_metod_a_casu_tahu(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    for body in ({"metoda": "turnaj", "parametry": {"strategie": "T3"}, "kroky": 10},
                 {"metoda": "finalni_desitka", "pocet": 10, "kroky": 10},
                 {"metoda": "ortogonalni_rozpis", "pocet": 9, "kroky": 10, "cas_tahu": "vecer"}):
        r = klient.post("/api/generator/maxa/vyber", json=body)
        assert r.status_code == 200, (body, r.text)
        assert len(r.json()["osudi"][0]["cisla"]) == body.get("pocet", 8)
    data = r.json()
    assert data["tahu"] == 150 and data["cas_tahu"] == "vecer"


@pytest.mark.parametrize("body", [
    {"metoda": "neexistuje"},
    {"metoda": "ziva_vlna", "pocet": 49},
    {"metoda": "ziva_vlna", "kroky": KROKY[1] + 1},
    {"metoda": "ziva_vlna", "okno": 10},
    {"metoda": "ziva_vlna", "parametry": {"ema": 1}},
    {"metoda": "ziva_vlna", "parametry": {"neznamy": 1}},
    {"metoda": "ziva_vlna", "cas_tahu": "pulnoc"},
    {"metoda": "finalni_desitka", "pocet": 3},
])
def test_vyber_odmitne_neplatne_zadani(klient, relace_db, tahy_maxa, body):
    prihlas_s_pristupem(klient, relace_db)
    assert klient.post("/api/generator/maxa/vyber", json=body).status_code == 400


def test_omezeni_vypoctu(klient, relace_db, tahy_maxa):
    s10 = GAMES["stastnych10"].hlavni_osudi
    assert kroky_v_rozpoctu(s10, 2000, 300) < 300
    assert kroky_v_rozpoctu(GAMES["maxa"].hlavni_osudi, 500, 300) == 300
    from app.api.generator import vyber_limiter

    prihlas_s_pristupem(klient, relace_db)
    vyber_limiter.limit = 2
    try:
        body = {"metoda": "hazard", "kroky": 10}
        assert klient.post("/api/generator/maxa/vyber", json=body).status_code == 200
        assert klient.post("/api/generator/maxa/vyber", json=body).status_code == 200
        assert klient.post("/api/generator/maxa/vyber", json=body).status_code == 429
    finally:
        vyber_limiter.limit = 20


def _rozpis(klient, slug, cisla, typ, rezim, **kw):
    return klient.post(f"/api/generator/{slug}/rozpis", json={"cisla": cisla, "typ": typ, "rezim": rezim, **kw})


def test_pocty_sazek_podle_typu(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db, product="vse")
    osm = list(range(10, 18))
    r = _rozpis(klient, "maxa", {"main": osm}, "kombi", "struktura", struktura={"3": 1, "2": 2, "1": 1}).json()
    assert r["pocet_sazek"] == 4
    assert [s["cisla"] for s in r["sazky"]] == [[10, 11, 12], [13, 14], [15, 16], [17]]
    assert [s["druh"] for s in r["sazky"]] == ["trojice", "dvojice", "dvojice", "sólo"]
    sestnact = list(range(1, 17))
    r = _rozpis(klient, "maxa", {"main": sestnact}, "kombi_plus", "struktura", struktura={"3": 3, "2": 3, "1": 1})
    assert r.json()["pocet_sazek"] == 7
    assert _rozpis(klient, "maxa", {"main": osm}, "kombi", "struktura",
                   struktura={"3": 3, "2": 3, "1": 1}).status_code == 400  # potřeba 16 čísel
    assert _rozpis(klient, "maxa", {"main": osm}, "kombi", "vsechny", velikost=3).json()["pocet_sazek"] == 56
    assert _rozpis(klient, "sportka", {"main": osm}, "sloupec", "plny").json()["pocet_sazek"] == math.comb(8, 6)
    assert _rozpis(klient, "maxa", {"main": osm}, "sestka", "plny").json()["pocet_sazek"] == 28
    ej = _rozpis(klient, "eurojackpot", {"main": [1, 2, 3, 4, 5, 6, 7], "euro": [1, 2, 3]}, "sloupec", "plny").json()
    assert ej["pocet_sazek"] == math.comb(7, 5) * math.comb(3, 2)
    assert ej["sazky"][0]["doplnkova"] == {"euro": [1, 2]}
    em = _rozpis(klient, "euromiliony", {"main": list(range(1, 9)), "bonus": [2, 4]}, "sloupec", "plny").json()
    assert em["pocet_sazek"] == 8 * 2
    s10 = _rozpis(klient, "stastnych10", {"main": list(range(1, 13))}, "tiket", "jeden", velikost=10).json()
    assert s10["pocet_sazek"] == 1 and s10["sazky"][0]["cisla"] == list(range(1, 11))
    zk = _rozpis(klient, "sportka", {"main": list(range(1, 13))}, "sloupec", "zkraceny", zaruka=3).json()
    assert zk["pocet_sazek"] < math.comb(12, 6)
    assert _rozpis(klient, "sportka", {"main": list(range(1, 21))}, "sloupec", "plny").status_code == 400  # > 5000
    for spatne in ({"main": [1, 1, 2, 3, 4, 5]}, {"main": [0, 1, 2, 3, 4, 5]}, {"main": [1, 2, 3, 4, 5, 50]}):
        assert _rozpis(klient, "sportka", spatne, "sloupec", "plny").status_code == 400
    assert _rozpis(klient, "eurojackpot", {"main": [1, 2, 3, 4, 5], "euro": [1]}, "sloupec", "plny").status_code == 400
    assert _rozpis(klient, "sportka", {"main": osm}, "kombi", "plny").status_code == 400


def test_zkraceny_rozpis_pokryva_vsechny_t_tice():
    from itertools import combinations

    cisla = list(range(1, 11))
    sloupce = zkraceny_rozpis(cisla, 6, 3)
    assert all(len(s) == 6 for s in sloupce)
    assert all(any(set(t) <= set(s) for s in sloupce) for t in combinations(cisla, 3))
    assert sloupce == zkraceny_rozpis(list(reversed(cisla)), 6, 3)  # deterministický


def test_cena_a_historie_skupin(klient, relace_db, tahy_maxa, monkeypatch):
    from app.config import nacti_nastaveni

    monkeypatch.setenv("APP_ADMIN_EMAILS", "gen@example.com")
    nacti_nastaveni.cache_clear()
    prihlas_s_pristupem(klient, relace_db)
    osm = list(range(10, 18))
    body = {"cisla": {"main": osm}, "typ": "kombi", "rezim": "struktura", "struktura": {"3": 1, "2": 2, "1": 1}}
    r = klient.post("/api/generator/maxa/rozpis", json=body).json()
    assert r["cena_celkem"] is None and r["sazky"][0]["cena"] is None

    ceny = [{"game": "maxa", "bet_type": "kombi", "size": 0, "amount_czk": 10},
            {"game": "maxa", "bet_type": "kombi", "size": 3, "amount_czk": 12.5}]
    assert klient.put("/api/admin/bet-prices", json=ceny).status_code == 200
    r = klient.post("/api/generator/maxa/rozpis", json=body).json()
    assert [s["cena"] for s in r["sazky"]] == [12.5, 10, 10, 10]
    assert r["cena_celkem"] == 42.5

    # historie: dvojice [13, 14] spočítaná ručně z uložených tahů
    spolecne = sum(1 for t in tahy_maxa if {13, 14} <= set(t.numbers["main"]))
    h = r["sazky"][1]["historie"]
    assert h["spolecne"] == spolecne
    assert h["ocekavano"] == round(300 * math.comb(47, 4) / math.comb(49, 6), 2)
    assert 0 <= h["p"] <= 1 and h["q"] >= h["p"]
    assert r["historie"] == {"tahu": 300, "spocteno": True, "skupin": 4, "vyznamnych": r["historie"]["vyznamnych"]}

    assert klient.put("/api/admin/bet-prices", json=[ceny[0] | {"size": 9}]).status_code == 400
    assert klient.put("/api/admin/bet-prices", json=[ceny[0] | {"bet_type": "x"}]).status_code == 400
    assert klient.put("/api/admin/bet-prices", json=[ceny[0] | {"amount_czk": 1.234}]).status_code == 400
    assert klient.put("/api/admin/bet-prices", json=[ceny[0], ceny[0]]).status_code == 400
    assert len(klient.get("/api/admin/bet-prices").json()["ceny"]) == 2
    nacti_nastaveni.cache_clear()


def test_ceny_sazek_jen_pro_spravce(klient, relace_db):
    prihlas_s_pristupem(klient, relace_db, product=None)
    assert klient.get("/api/admin/bet-prices").status_code == 403
    assert klient.put("/api/admin/bet-prices", json=[]).status_code == 403


def test_export_csv(klient, relace_db, tahy_maxa):
    prihlas_s_pristupem(klient, relace_db)
    r = klient.get("/api/generator/maxa/rozpis.csv?typ=kombi&rezim=struktura&struktura=3:1,2:2,1:1"
                   "&c_main=10,11,12,13,14,15,16,17&metoda=ziva_vlna")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lines = r.text.lstrip("﻿").splitlines()
    assert lines[0] == NADPIS and lines[1] == UPOZORNENI
    assert "Metoda;Živá Vlna & Momentum" in lines
    assert "Počet sázek;4" in lines
    assert any(line.startswith("1;trojice;10 11 12;") for line in lines)
    assert klient.get("/api/generator/maxa/rozpis.csv?typ=kombi&rezim=struktura&c_main=a,b").status_code == 400
