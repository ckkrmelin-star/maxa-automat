from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import models  # noqa: F401
from app.db import Base, nacti_engine


def test_migrace_odpovidaji_modelum(url_testovaci_db):
    with nacti_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_init_db_prepocita_analyzu_ve_starem_formatu(relace_db, tahy_maxa):
    from sqlalchemy import func, select

    from app.analysis import ma_strukturu_karet, posledni_analyza
    from app.cli import hlavni
    from app.models import Analysis

    stara = {"game": "maxa", "draws_count": 300, "slices": {"all": {"draws": 300, "frequency": []}}}
    relace_db.add(Analysis(game="maxa", draws_count=300, data=stara))
    relace_db.commit()
    assert not ma_strukturu_karet(posledni_analyza(relace_db, "maxa"))

    assert hlavni(["init-db", "--seed-maxa", "/neexistuje.json"]) == 0
    relace_db.expire_all()
    nova = posledni_analyza(relace_db, "maxa")
    assert ma_strukturu_karet(nova) and nova.data["karty"]
    pocet = relace_db.scalar(select(func.count()).select_from(Analysis))
    assert pocet == 2  # hry bez tahů se nepočítají

    assert hlavni(["init-db", "--seed-maxa", "/neexistuje.json"]) == 0  # aktuální formát se nepřepočítává
    assert relace_db.scalar(select(func.count()).select_from(Analysis)) == pocet
