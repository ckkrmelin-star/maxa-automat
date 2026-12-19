"""Příkazová řádka pro úlohy v Kubernetes a lokální vývoj.

Data tahů zadávají správci (web /admin.html nebo import-csv); žádné stahování z webu tu není.

  python -m app.cli init-db [--seed-maxa PATH]
  python -m app.cli compute [--game SLUG]
  python -m app.cli import-csv --game SLUG [--dry-run] [--no-compute] PATH   # CSV nebo JSON
"""
import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.config import nacti_nastaveni
from app.db import inicializuj_db, nova_db_relace
from app.games import GAMES, najdi_hru
from app.models import Draw

log = logging.getLogger("app.cli")
DEFAULT_SEED = Path(__file__).resolve().parent.parent / "seed" / "maxa_full_chronological.json"


def prikaz_init_db(args) -> int:
    """Aplikuje migrace a do prázdné databáze nahraje historii MAXA."""
    inicializuj_db()
    log.info("Schéma databáze je připravené")
    seed = Path(args.seed_maxa) if args.seed_maxa else DEFAULT_SEED
    if seed.exists():
        from app.ingest import importuj_historii_maxa

        with nova_db_relace() as db:
            if not db.scalar(select(func.count()).select_from(Draw).where(Draw.game == "maxa")):
                log.info("Nahrávám historii MAXA: přidáno %d tahů", importuj_historii_maxa(db, seed))
    return 0


def prikaz_compute(args) -> int:
    """Přepočítá statistiky jedné nebo všech her; chyba jedné hry nezastaví ostatní."""
    from app.analysis import spocitej_a_uloz

    games = [najdi_hru(args.game)] if args.game else list(GAMES.values())
    failed = 0
    with nova_db_relace() as db:
        for game in games:
            try:
                spocitej_a_uloz(db, game)
            except Exception:  # noqa: BLE001  jedna rozbitá hra nesmí zastavit ostatní
                db.rollback()
                failed += 1
                log.exception("%s: analýza selhala", game.slug)
    return 1 if failed else 0


def prikaz_import_csv(args) -> int:
    """Importuje tahy ze souboru CSV nebo JSON a případně přepočítá statistiky."""
    from app.ingest import importuj_soubor

    game = najdi_hru(args.game)
    with nova_db_relace() as db:
        report = importuj_soubor(db, game, Path(args.path), dry_run=args.dry_run)
        for err in report.errors:
            log.warning("řádek %s: %s", err["row"], err["message"])
        log.info("Import %s: přečteno=%d platných=%d vloženo=%d duplicit=%d chyb=%d%s", game.slug,
                 report.parsed, report.valid, report.inserted, report.duplicates, report.error_count,
                 " (zkušební běh)" if args.dry_run else "")
        if report.inserted and not args.no_compute:
            from app.analysis import spocitej_a_uloz

            spocitej_a_uloz(db, game)
    return 1 if report.error_count else 0


def hlavni(argv: list[str] | None = None) -> int:
    """Rozebere argumenty a spustí zvolený příkaz; vrací návratový kód procesu."""
    settings = nacti_nastaveni()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="vytvoří tabulky a do prázdné databáze nahraje historii MAXA")
    p.add_argument("--seed-maxa", default=None)
    p.set_defaults(func=prikaz_init_db)

    p = sub.add_parser("compute", help="přepočítá statistiky")
    p.add_argument("--game", choices=sorted(GAMES), default=None)
    p.set_defaults(func=prikaz_compute)

    p = sub.add_parser("import-csv",
                       help="importuje tahy ze souboru CSV nebo JSON (stejné formáty jako nahrávání ve správě)")
    p.add_argument("--game", choices=sorted(GAMES), required=True)
    p.add_argument("--dry-run", action="store_true", help="jen zkontroluje a spočítá")
    p.add_argument("--no-compute", action="store_true", help="nepřepočítávat potom statistiky")
    p.add_argument("path")
    p.set_defaults(func=prikaz_import_csv)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(hlavni())
