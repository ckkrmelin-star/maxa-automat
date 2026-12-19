"""Úlohy CLI (CronJoby) dostávají jen APP_DATABASE_URL; tajemství JWT/Stripe/SMTP vyžaduje jen server API."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _spust_cli(url_db: str, *argumenty: str) -> subprocess.CompletedProcess:
    """Spustí `python -m app.cli` v čistém prostředí: produkce a jen URL databáze (žádné APP_* tajemství)."""
    prostredi = {"PATH": os.environ.get("PATH", ""), "APP_ENV": "prod", "APP_DATABASE_URL": url_db}
    return subprocess.run([sys.executable, "-m", "app.cli", *argumenty], cwd=BACKEND, env=prostredi,
                          capture_output=True, text=True, timeout=120)


def test_cli_bezi_jen_s_url_databaze(url_testovaci_db):
    for argumenty in (["init-db", "--seed-maxa", "/neexistuje.json"], ["compute", "--game", "keno"],
                      ["stahni", "--hra", "neexistuje"]):
        vysledek = _spust_cli(url_testovaci_db, *argumenty)
        ocekavany = 2 if argumenty[0] == "stahni" else 0  # neznámá hra pro stahování = 2, ne pád
        assert vysledek.returncode == ocekavany, (argumenty, vysledek.stderr)
        assert "APP_JWT_SECRET" not in vysledek.stderr


def test_server_api_bez_tajemstvi_v_produkci_nenastartuje(monkeypatch, url_testovaci_db):
    from app.config import nacti_nastaveni
    from app.main import vytvor_aplikaci

    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.delenv("APP_JWT_SECRET", raising=False)
    nacti_nastaveni.cache_clear()
    with pytest.raises(RuntimeError, match="APP_JWT_SECRET"):
        vytvor_aplikaci()
    nacti_nastaveni.cache_clear()
