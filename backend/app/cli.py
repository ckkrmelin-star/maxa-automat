"""Command line entry points used by Kubernetes Jobs and local development.

Draw data is entered by administrators (web /admin.html or import-csv); there are no scrapers.

  python -m app.cli init-db [--seed-maxa PATH]
  python -m app.cli compute [--game SLUG]
  python -m app.cli import-csv --game SLUG [--dry-run] [--no-compute] PATH   # CSV or JSON
"""
import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.config import get_settings
from app.db import init_db, new_session
from app.games import GAMES, get_game
from app.models import Draw

log = logging.getLogger("app.cli")
DEFAULT_SEED = Path(__file__).resolve().parent.parent / "seed" / "maxa_full_chronological.json"


def cmd_init_db(args) -> int:
    init_db()
    log.info("Database schema ready")
    seed = Path(args.seed_maxa) if args.seed_maxa else DEFAULT_SEED
    if seed.exists():
        from app.ingest import import_maxa_json

        with new_session() as db:
            if not db.scalar(select(func.count()).select_from(Draw).where(Draw.game == "maxa")):
                log.info("Seeding MAXA history: %d draws added", import_maxa_json(db, seed))
    return 0


def cmd_compute(args) -> int:
    from app.analysis import compute_and_store

    games = [get_game(args.game)] if args.game else list(GAMES.values())
    failed = 0
    with new_session() as db:
        for game in games:
            try:
                compute_and_store(db, game)
            except Exception:  # noqa: BLE001  one broken game must not stop the rest
                db.rollback()
                failed += 1
                log.exception("%s: analysis failed", game.slug)
    return 1 if failed else 0


def cmd_import_csv(args) -> int:
    from app.ingest import import_file

    game = get_game(args.game)
    with new_session() as db:
        report = import_file(db, game, Path(args.path), dry_run=args.dry_run)
        for err in report.errors:
            log.warning("row %s: %s", err["row"], err["message"])
        log.info("Import %s: parsed=%d valid=%d inserted=%d duplicates=%d errors=%d%s", game.slug,
                 report.parsed, report.valid, report.inserted, report.duplicates, report.error_count,
                 " (dry run)" if args.dry_run else "")
        if report.inserted and not args.no_compute:
            from app.analysis import compute_and_store

            compute_and_store(db, game)
    return 1 if report.error_count else 0


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="create tables and seed MAXA history if empty")
    p.add_argument("--seed-maxa", default=None)
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("compute", help="recompute statistics")
    p.add_argument("--game", choices=sorted(GAMES), default=None)
    p.set_defaults(func=cmd_compute)

    p = sub.add_parser("import-csv", help="import draws from a CSV or JSON file (same formats as the admin upload)")
    p.add_argument("--game", choices=sorted(GAMES), required=True)
    p.add_argument("--dry-run", action="store_true", help="only validate and count")
    p.add_argument("--no-compute", action="store_true", help="do not recompute statistics afterwards")
    p.add_argument("path")
    p.set_defaults(func=cmd_import_csv)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
