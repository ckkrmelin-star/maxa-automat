"""Rámec automatického stahování: registr, kontrola tahů, uložení a příkaz `stahni`."""
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app import stahovani
from app.cli import hlavni
from app.models import Analysis, Draw
from app.sources.types import VstupniTah
from app.stahovani import nacti_zdroje, registruj_zdroj
from app.stahovani.ukazka import UkazkovyZdroj
from app.stahovani.zaklad import PREKRYV, spocitej_od, stahni_a_uloz

DNES = date(2025, 1, 8)


@pytest.fixture()
def registr(monkeypatch):
    """Prázdný registr zdrojů; po testu se vrátí původní obsah.

    Moduly skutečných zdrojů se naimportují předem, aby se nacti_zdroje() v testu už znovu
    neregistrovaly (a testy nesahaly na síť).
    """
    monkeypatch.delenv("APP_STAHOVANI_UKAZKA", raising=False)
    nacti_zdroje()
    puvodni = dict(stahovani.ZDROJE)
    stahovani.ZDROJE.clear()
    yield stahovani.ZDROJE
    stahovani.ZDROJE.clear()
    stahovani.ZDROJE.update(puvodni)


def pocet_tahu(db, hra="maxa") -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Draw).where(Draw.game == hra))


class ZdrojSNeplatnymi(UkazkovyZdroj):
    def stahni(self, od):
        tahy = super().stahni(od)
        return tahy + [
            VstupniTah("maxa", "spatny|pocet", 1, datetime(2025, 1, 5, 14, 10), "odpoledne", {"main": [1, 2, 3]}),
            VstupniTah("sportka", "cizi-hra", 1, datetime(2025, 1, 5, 20, 0), "tah1", {"main": [1, 2, 3, 4, 5, 6]}),
            VstupniTah("maxa", "spatny|cas", 1, datetime(2025, 1, 5, 9, 0), "rano", {"main": [1, 2, 3, 4, 5, 6]}),
            VstupniTah("maxa", "", 1, datetime(2025, 1, 5, 9, 0), "vecer", {"main": [1, 2, 3, 4, 5, 6]}),
        ]


class RozbityZdroj:
    hra = "sportka"

    def stahni(self, od):
        raise ConnectionError("server neodpovídá")


def test_ukazka_se_registruje_jen_s_promennou(registr, monkeypatch):
    assert "maxa" not in nacti_zdroje()
    monkeypatch.setenv("APP_STAHOVANI_UKAZKA", "1")
    assert isinstance(nacti_zdroje()["maxa"], UkazkovyZdroj)


def test_registruj_zdroj_odmitne_neznamou_hru_a_druhy_zdroj(registr):
    class Neznama:
        hra = "loto"

        def stahni(self, od):
            return []

    with pytest.raises(ValueError, match="neznámá hra"):
        registruj_zdroj(Neznama)
    registruj_zdroj(UkazkovyZdroj)
    with pytest.raises(ValueError, match="už má zdroj"):
        registruj_zdroj(ZdrojSNeplatnymi)


def test_stahni_vlozi_tahy_prepocita_a_opakovany_beh_nic_neprida(registr, relace_db):
    registr["maxa"] = UkazkovyZdroj(dnes=DNES)
    assert hlavni(["stahni", "--hra", "maxa"]) == 0
    assert pocet_tahu(relace_db) == 14  # 7 dní × 2 tahy, od=None -> výchozí týden
    assert relace_db.scalar(select(func.count()).select_from(Analysis).where(Analysis.game == "maxa")) == 1
    posledni = datetime(2025, 1, 7, 18, 10)
    assert spocitej_od(relace_db, "maxa") == posledni - PREKRYV

    assert hlavni(["stahni"]) == 0
    assert pocet_tahu(relace_db) == 14
    # nic nového -> žádný další přepočet
    assert relace_db.scalar(select(func.count()).select_from(Analysis).where(Analysis.game == "maxa")) == 1


def test_od_z_prikazove_radky(registr, relace_db):
    registr["maxa"] = UkazkovyZdroj(dnes=DNES)
    assert hlavni(["stahni", "--hra", "maxa", "--od", "2025-01-06"]) == 0
    assert pocet_tahu(relace_db) == 4


def test_opakovany_beh_neprida_tahy_ulozene_pod_jinym_klicem(registr, relace_db):
    zdroj = UkazkovyZdroj(dnes=DNES)
    tahy = zdroj.stahni(None)
    for t in tahy:
        t.source_id = "manual|" + t.source_id
    from app.ingest import uloz_tahy

    uloz_tahy(relace_db, tahy)
    v = stahni_a_uloz(relace_db, zdroj, od=datetime(2025, 1, 1))
    assert (v.stazeno, v.vlozeno, v.duplicit) == (14, 0, 14)


def test_neplatne_tahy_se_preskoci_a_spocitaji(registr, relace_db):
    v = stahni_a_uloz(relace_db, ZdrojSNeplatnymi(dnes=DNES), od=datetime(2025, 1, 1))
    assert (v.stazeno, v.platnych, v.neplatnych, v.novych, v.vlozeno) == (18, 14, 4, 14, 14)
    assert pocet_tahu(relace_db) == 14 and pocet_tahu(relace_db, "sportka") == 0


def test_cas_se_zonou_se_prevede_na_prazsky(registr, relace_db):
    class ZdrojUtc:
        hra = "maxa"

        def stahni(self, od):
            utc = datetime(2025, 1, 5, 13, 10, tzinfo=UTC)
            return [VstupniTah("maxa", "2025-01-05|odpoledne", 1, utc, "odpoledne", {"main": [1, 2, 3, 4, 5, 6]})]

    assert stahni_a_uloz(relace_db, ZdrojUtc()).vlozeno == 1
    assert relace_db.scalar(select(Draw.drawn_at)) == datetime(2025, 1, 5, 14, 10)


def test_rozbity_zdroj_vrati_1_ale_ostatni_dobehnou(registr, relace_db):
    registr["maxa"] = UkazkovyZdroj(dnes=DNES)
    registr["sportka"] = RozbityZdroj()
    assert hlavni(["stahni"]) == 1
    assert pocet_tahu(relace_db) == 14


def test_hra_bez_zdroje_vrati_2(registr, relace_db):
    registr["maxa"] = UkazkovyZdroj(dnes=DNES)
    assert hlavni(["stahni", "--hra", "sportka"]) == 2
    assert hlavni(["stahni", "--hra", "neexistuje"]) == 2
    assert pocet_tahu(relace_db) == 0


def test_bez_zdroju_neni_co_delat(registr, relace_db):
    assert hlavni(["stahni"]) == 0


def test_suchy_beh_nic_neulozi(registr, relace_db):
    registr["maxa"] = UkazkovyZdroj(dnes=DNES)
    assert hlavni(["stahni", "--hra", "maxa", "--suchy-beh"]) == 0
    assert pocet_tahu(relace_db) == 0
    v = stahni_a_uloz(relace_db, registr["maxa"], suchy_beh=True)
    assert (v.novych, v.vlozeno) == (14, 0)
    assert relace_db.scalar(select(func.count()).select_from(Analysis)) == 0


def test_vychozi_od_je_posledni_tah_minus_prekryv(registr, relace_db):
    zdroj = UkazkovyZdroj(dnes=DNES)
    stahni_a_uloz(relace_db, zdroj)
    zdroj.dnes = DNES + timedelta(days=2)
    v = stahni_a_uloz(relace_db, zdroj)
    assert v.od == datetime(2025, 1, 5, 18, 10)
    assert v.vlozeno == 4 and pocet_tahu(relace_db) == 18
