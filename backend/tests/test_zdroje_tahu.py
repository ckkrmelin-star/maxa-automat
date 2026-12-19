"""Skutečné zdroje tahů (Sportka, MAXA) bez sítě: rozbor uložených odpovědí ze živého běhu."""
import json
from datetime import date, datetime
from pathlib import Path

import pytest

from app.games import najdi_hru
from app.sources.types import chyba_validace
from app.stahovani import nacti_zdroje
from app.stahovani.maxa import ChybaMaxa, ZdrojMaxa, na_prazsky_cas, rozeber_odpoved
from app.stahovani.sportka import ChybaFormatu, ZdrojSportka, rozeber_archiv, rozeber_stranku_dne

UKAZKY = Path(__file__).parent / "fixtures"


def ukazka(nazev: str) -> str:
    return (UKAZKY / nazev).read_text(encoding="utf-8")


def test_skutecne_zdroje_jsou_registrovane(monkeypatch):
    monkeypatch.delenv("APP_STAHOVANI_UKAZKA", raising=False)
    zdroje = nacti_zdroje()
    assert isinstance(zdroje["sportka"], ZdrojSportka) and isinstance(zdroje["maxa"], ZdrojMaxa)


# --- Sportka ---------------------------------------------------------------------------------

def test_sportka_archiv_posledni_tazeni():
    den, tahy, dny = rozeber_archiv(ukazka("sportka_archiv.html"))
    assert den == date(2026, 12, 18)
    assert [(t.line, t.slot, t.numbers["main"], t.meta["dodatkove"]) for t in tahy] == [
        (1, "tah1", [14, 38, 2, 29, 44, 15], 16),
        (2, "tah2", [47, 49, 15, 42, 40, 9], 33),
    ]
    assert {t.source_id for t in tahy} == {"sportkasazka|2026-12-18"}
    assert all(t.drawn_at == datetime(2026, 12, 18, 19, 0) for t in tahy)
    assert tahy[0].meta["sance"] == "800519"
    assert date(2026, 12, 16) in dny and dny[-1] == date(2026, 12, 18)
    assert all(chyba_validace(najdi_hru("sportka"), t) is None for t in tahy)


def test_sportka_stranka_dne():
    tahy = rozeber_stranku_dne(ukazka("sportka_den_2026-12-16.html"), date(2026, 12, 16))
    assert [(t.numbers["main"], t.meta["dodatkove"]) for t in tahy] == [
        ([22, 1, 38, 5, 35, 40], 16), ([16, 43, 46, 9, 2, 39], 38)]


def test_sportka_dotahne_dny_od_od():
    nactene = []

    def nacti(url):
        nactene.append(url)
        return ukazka("sportka_den_2026-12-16.html" if "2026-12-16" in url else "sportka_archiv.html")

    tahy = ZdrojSportka(nacti=nacti).stahni(datetime(2026, 12, 15))
    assert nactene[1:] == ["https://www.sportkasazka.cz/vysledky-2026-12-16/"]
    assert [t.drawn_at.date() for t in tahy] == [date(2026, 12, 18)] * 2 + [date(2026, 12, 16)] * 2
    assert len(ZdrojSportka(nacti=nacti).stahni(None)) == 2  # bez od jen poslední tažení


def test_sportka_zmena_stranky_vyhodi_vyjimku():
    with pytest.raises(ChybaFormatu):
        rozeber_archiv("<html><body><h1>Údržba</h1></body></html>")


# --- MAXA ------------------------------------------------------------------------------------

def test_maxa_prevod_casu_api():
    assert na_prazsky_cas("2026-12-19T13:00:00.000Z") == datetime(2026, 12, 19, 14, 0)
    assert na_prazsky_cas("2026-07-01T16:10:00Z") == datetime(2026, 7, 1, 18, 10)  # letní čas
    assert na_prazsky_cas("2026-07-01T18:10:00") == datetime(2026, 7, 1, 18, 10)  # bez zóny = Praha
    assert na_prazsky_cas("2026-07-01") is None


def test_maxa_rozbor_odpovedi_api():
    tahy = rozeber_odpoved(json.loads(ukazka("maxa_grouped_2026-12-16.json")))
    assert [t.source_id for t in tahy][:3] == ["2026-12-16|odpoledne", "2026-12-16|vecer", "2026-12-17|odpoledne"]
    assert tahy[-1].source_id == "2026-12-19|odpoledne"  # večerní tah ještě nebyl
    prvni = tahy[0]
    assert prvni.drawn_at == datetime(2026, 12, 16, 14, 10) and prvni.line == 1
    assert prvni.numbers == {"main": [7, 18, 22, 32, 41, 45]}
    assert prvni.meta == {"zdroj": "maxa.cz", "cas_api": "2026-12-16T13:00:00.000Z", "id_tahu": 14124}
    assert all(chyba_validace(najdi_hru("maxa"), t) is None for t in tahy)


def test_maxa_svatecni_vecerni_tah_odpoledne():
    tahy = {t.source_id: t for t in rozeber_odpoved(json.loads(ukazka("maxa_grouped_svatky_2024-12.json")))}
    vecer = tahy["2024-12-24|vecer"]  # na Štědrý den se „večerní“ tah losoval v 15:00
    assert vecer.meta["cas_api"] == "2024-12-24T14:00:00.000Z" and vecer.drawn_at == datetime(2024, 12, 24, 18, 10)
    assert vecer.numbers["main"] == [21, 24, 27, 34, 47, 49]
    assert all(t.line == 1 for t in tahy.values()) and len(tahy) == 10


def test_maxa_spatny_format_vyhodi_vyjimku():
    with pytest.raises(ChybaMaxa):
        rozeber_odpoved({"status": 401, "title": "Unauthenticated"})


class FalesnyProhlizec:
    """Místo Chromia vrací uloženou odpověď API a pamatuje si dotazy."""

    dotazy: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def nacti_json(self, url):
        FalesnyProhlizec.dotazy.append(url)
        return json.loads(ukazka("maxa_grouped_2026-12-16.json"))


def test_maxa_stahni_od_filtruje_a_pta_se_na_spravny_rozsah():
    FalesnyProhlizec.dotazy = []
    tahy = ZdrojMaxa(prohlizec=FalesnyProhlizec, dnes=date(2026, 12, 19)).stahni(datetime(2026, 12, 17, 18, 10))
    assert FalesnyProhlizec.dotazy == [
        "https://www.maxa.cz/rest/maxa/v4/statistics/draws/grouped?from=2026-12-17&to=2026-12-20"
        "&lotteryType=DAILY&page=0&size=200&sort=date%2Cdesc"]
    assert [t.source_id for t in tahy] == ["2026-12-17|vecer", "2026-12-18|odpoledne", "2026-12-18|vecer",
                                           "2026-12-19|odpoledne"]
