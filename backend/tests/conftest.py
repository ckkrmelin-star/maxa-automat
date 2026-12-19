import os
import random
from datetime import datetime, timedelta

import pytest

os.environ["APP_ENV"] = "dev"
os.environ["APP_COOKIE_SECURE"] = "false"
os.environ["APP_JWT_SECRET"] = "testovaci-tajemstvi-jwt-alespon-32-znaku"
os.environ["APP_STRIPE_WEBHOOK_SECRET"] = ""


TEST_DB_URL = os.environ.get("APP_TEST_DATABASE_URL",
                             "postgresql+psycopg://lottery:lottery@localhost:5432/lottery_test")


@pytest.fixture()
def url_testovaci_db(monkeypatch):
    """Čisté schéma Postgresu pro každý test, migrované Alembicem."""
    monkeypatch.setenv("APP_DATABASE_URL", TEST_DB_URL)
    from sqlalchemy import text

    from app import config, db

    config.nacti_nastaveni.cache_clear()
    db.zahod_engine()
    with db.nacti_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    db.inicializuj_db()
    yield TEST_DB_URL
    db.zahod_engine()
    config.nacti_nastaveni.cache_clear()


@pytest.fixture()
def relace_db(url_testovaci_db):
    from app.db import nova_db_relace

    with nova_db_relace() as s:
        yield s


@pytest.fixture()
def klient(url_testovaci_db):
    from fastapi.testclient import TestClient

    from app.deps import auth_limiter, mail_limiter
    from app.main import vytvor_aplikaci

    auth_limiter.vynuluj()
    mail_limiter.vynuluj()
    with TestClient(vytvor_aplikaci(), headers={"X-Requested-With": "fetch"}) as c:
        yield c


def nahodne_tahy(n: int, size: int = 49, drawn: int = 6, seed: int = 1) -> list[list[int]]:
    rng = random.Random(seed)
    return [rng.sample(range(1, size + 1), drawn) for _ in range(n)]


@pytest.fixture()
def tahy_maxa(relace_db):
    """300 náhodných tahů MAXA uložených v databázi."""
    from app.ingest import uloz_tahy
    from app.sources.types import VstupniTah

    start = datetime(2025, 1, 1)
    items = []
    for i, nums in enumerate(nahodne_tahy(300)):
        slot = "odpoledne" if i % 2 == 0 else "vecer"
        day = start + timedelta(days=i // 2)
        items.append(VstupniTah("maxa", f"{day.date()}|{slot}", 1, day.replace(hour=14 if i % 2 == 0 else 18),
                                slot, {"main": nums}))
    uloz_tahy(relace_db, items)
    return items
