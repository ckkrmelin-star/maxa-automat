"""Sváteční dvojité tahy MAXA: import historie, migrace 0004 a následné stahování se shodují."""
import json
from datetime import date, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app.db import nacti_engine
from app.ingest import importuj_historii_maxa
from app.models import Draw
from app.stahovani.maxa import ZdrojMaxa, rozeber_odpoved
from app.stahovani.zaklad import stahni_a_uloz

ROOT = Path(__file__).resolve().parents[1]
UKAZKA = Path(__file__).parent / "fixtures" / "maxa_grouped_svatky_2024-12.json"
SVATKY = ("2024-12-24", "2024-12-25", "2024-12-26")


def _api() -> dict[tuple[str, str], list[int]]:
    """(den, slot) -> čísla podle API (EVENING = vecer, AFTERNOON = odpoledne)."""
    return {(t.drawn_at.date().isoformat(), t.slot): t.numbers["main"]
            for t in rozeber_odpoved(json.loads(UKAZKA.read_text(encoding="utf-8")))}


def _historie() -> dict:
    """Export historie jako v seedu: o svátcích dva tahy „odpoledne“, první je ve skutečnosti večerní."""
    api = _api()
    draws, dates, times = [], [], []
    for den in sorted({d for d, _ in api}):
        poradi = [("vecer", "odpoledne"), ("odpoledne", "odpoledne")] if den in SVATKY else \
            [("odpoledne", "odpoledne"), ("vecer", "vecer")]
        for skutecny, oznaceny in poradi:
            draws.append(api[(den, skutecny)])
            dates.append(den)
            times.append(oznaceny)
    return {"draws": draws, "dates": dates, "times": times}


class Prohlizec:
    """Místo Chromia vrací uloženou odpověď API se svátky 2024."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def nacti_json(self, url):
        return json.loads(UKAZKA.read_text(encoding="utf-8"))


def _over_spravny_tvar(db):
    api = _api()
    rows = db.scalars(select(Draw).where(Draw.game == "maxa")).all()
    tahy = {(r.source_id, r.line): r for r in rows}
    assert len(rows) == 10 and all(r.line == 1 for r in rows)
    for den in SVATKY:
        vecer, odpo = tahy[(f"{den}|vecer", 1)], tahy[(f"{den}|odpoledne", 1)]
        assert vecer.slot == "vecer" and vecer.drawn_at == datetime.fromisoformat(f"{den}T18:10")
        assert odpo.slot == "odpoledne" and odpo.drawn_at == datetime.fromisoformat(f"{den}T14:10")
        assert vecer.numbers["main"] == api[(den, "vecer")] and odpo.numbers["main"] == api[(den, "odpoledne")]
    # Stažení téhož období z API nenajde nic nového (stejné klíče tahů).
    v = stahni_a_uloz(db, ZdrojMaxa(prohlizec=Prohlizec, dnes=date(2024, 12, 28)), od=datetime(2024, 12, 20),
                      suchy_beh=True)
    assert (v.stazeno, v.novych, v.duplicit) == (10, 0, 10)


def test_import_historie_prevede_svatecni_dvojici_na_vecer_a_odpoledne(relace_db, tmp_path):
    seed = tmp_path / "maxa.json"
    seed.write_text(json.dumps(_historie()))
    assert importuj_historii_maxa(relace_db, seed) == 10
    _over_spravny_tvar(relace_db)


def _alembic() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    return cfg


def _stary_tvar() -> set[tuple]:
    with nacti_engine().connect() as conn:
        return set(conn.execute(text("SELECT source_id, line, slot, drawn_at FROM draws")).all())


def test_migrace_0004_prevede_stary_tvar_a_jde_vratit(relace_db):
    cfg = _alembic()
    with nacti_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(cfg, "0003")
    h = _historie()
    with nacti_engine().begin() as conn:
        radky: dict[str, int] = {}
        for nums, den, slot in zip(h["draws"], h["dates"], h["times"], strict=True):
            radky[f"{den}|{slot}"] = line = radky.get(f"{den}|{slot}", 0) + 1  # starý import: 14:10, 14:11
            cas = ("14:10" if slot == "odpoledne" else "18:10") if line == 1 else "14:11"
            conn.execute(text("INSERT INTO draws (game, source_id, line, drawn_at, slot, numbers, meta) "
                              "VALUES ('maxa', :sid, :line, :at, :slot, CAST(:nums AS jsonb), '{}')"),
                         {"sid": f"{den}|{slot}", "line": line, "at": datetime.fromisoformat(f"{den}T{cas}"),
                          "slot": slot, "nums": json.dumps({"main": nums})})
    stary = _stary_tvar()
    assert sum(1 for sid, line, *_ in stary if line == 2) == 3

    command.upgrade(cfg, "0004")
    relace_db.expire_all()
    _over_spravny_tvar(relace_db)
    relace_db.rollback()

    command.downgrade(cfg, "0003")
    assert _stary_tvar() == stary
    command.upgrade(cfg, "0004")
    command.stamp(cfg, "0003")
    command.upgrade(cfg, "0004")  # opakované spuštění na už převedených datech nic nezmění
    relace_db.expire_all()
    _over_spravny_tvar(relace_db)
    relace_db.rollback()
    command.upgrade(cfg, "head")
