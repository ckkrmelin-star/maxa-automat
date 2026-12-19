import os
import random
from datetime import datetime, timedelta

import pytest

os.environ["APP_ENV"] = "dev"
os.environ["APP_COOKIE_SECURE"] = "false"
os.environ["APP_STRIPE_WEBHOOK_SECRET"] = ""


TEST_DB_URL = os.environ.get("APP_TEST_DATABASE_URL",
                             "postgresql+psycopg://lottery:lottery@localhost:5432/lottery_test")


@pytest.fixture()
def db_url(monkeypatch):
    """A clean Postgres schema per test, migrated with Alembic."""
    monkeypatch.setenv("APP_DATABASE_URL", TEST_DB_URL)
    from sqlalchemy import text

    from app import config, db

    config.get_settings.cache_clear()
    db.reset_engine()
    with db.get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    db.init_db()
    yield TEST_DB_URL
    db.reset_engine()
    config.get_settings.cache_clear()


@pytest.fixture()
def session(db_url):
    from app.db import new_session

    with new_session() as s:
        yield s


@pytest.fixture()
def client(db_url):
    from fastapi.testclient import TestClient

    from app.deps import auth_limiter, mail_limiter
    from app.main import create_app

    auth_limiter.reset()
    mail_limiter.reset()
    with TestClient(create_app(), headers={"X-Requested-With": "fetch"}) as c:
        yield c


def random_draws(n: int, size: int = 49, drawn: int = 6, seed: int = 1) -> list[list[int]]:
    rng = random.Random(seed)
    return [rng.sample(range(1, size + 1), drawn) for _ in range(n)]


@pytest.fixture()
def maxa_draws(session):
    """300 random MAXA draws stored in the database."""
    from app.ingest import store_draws
    from app.sources.types import DrawIn

    start = datetime(2025, 1, 1)
    items = []
    for i, nums in enumerate(random_draws(300)):
        slot = "odpoledne" if i % 2 == 0 else "vecer"
        day = start + timedelta(days=i // 2)
        items.append(DrawIn("maxa", f"{day.date()}|{slot}", 1, day.replace(hour=14 if i % 2 == 0 else 18),
                            slot, {"main": nums}))
    store_draws(session, items)
    return items
