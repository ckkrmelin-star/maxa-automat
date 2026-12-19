"""Příkazová řádka pro úlohy v Kubernetes a lokální vývoj.

Data tahů zadávají správci (web /admin.html nebo import-csv), nebo je stahují zdroje
z app.stahovani (příkaz stahni, viz docs/stahovani.md).

  python -m app.cli init-db [--seed-maxa PATH]
  python -m app.cli compute [--game SLUG]
  python -m app.cli import-csv --game SLUG [--dry-run] [--no-compute] PATH   # CSV nebo JSON
  python -m app.cli stahni [--hra SLUG] [--od YYYY-MM-DD] [--suchy-beh]
"""
import argparse
import logging
import sys
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select

from app.config import nacti_nastaveni
from app.db import inicializuj_db, nova_db_relace
from app.games import GAMES, najdi_hru
from app.models import Draw

log = logging.getLogger("app.cli")
DEFAULT_SEED = Path(__file__).resolve().parent.parent / "seed" / "maxa_full_chronological.json"


def prikaz_init_db(args) -> int:
    """Aplikuje migrace, do prázdné databáze nahraje historii MAXA a přepočítá zastaralé analýzy."""
    inicializuj_db()
    log.info("Schéma databáze je připravené")
    seed = Path(args.seed_maxa) if args.seed_maxa else DEFAULT_SEED
    if seed.exists():
        from app.ingest import importuj_historii_maxa

        with nova_db_relace() as db:
            if not db.scalar(select(func.count()).select_from(Draw).where(Draw.game == "maxa")):
                log.info("Nahrávám historii MAXA: přidáno %d tahů", importuj_historii_maxa(db, seed))
    prepocitej_zastarale()
    return 0


def prepocitej_zastarale() -> list[str]:
    """Přepočítá hry, které mají tahy, ale chybí jim analýza nebo je uložená ve starém formátu bez karet.

    Díky tomu nasazení s novým formátem ukáže karty hned, bez čekání na CronJob přepočtu.
    Chyba přepočtu jen zaloguje (stará data zůstanou), nasazení nezastaví. Vrací slugy přepočítaných her.
    """
    from app.analysis import ma_strukturu_karet, posledni_analyza, spocitej_a_uloz

    hotove = []
    with nova_db_relace() as db:
        s_tahy = set(db.scalars(select(Draw.game).distinct()).all())
        for game in GAMES.values():
            if game.slug not in s_tahy or ma_strukturu_karet(posledni_analyza(db, game.slug)):
                continue
            log.info("%s: analýza chybí nebo je ve starém formátu, přepočítávám", game.slug)
            try:
                spocitej_a_uloz(db, game)
                hotove.append(game.slug)
            except Exception:  # noqa: BLE001  nasazení nesmí padnout kvůli přepočtu jedné hry
                db.rollback()
                log.exception("%s: přepočet při init-db selhal", game.slug)
    return hotove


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


def prikaz_stahni(args) -> int:
    """Stáhne tahy ze zaregistrovaných zdrojů, uloží nové a přepočítá statistiky dotčených her.

    Návratový kód: 0 vše v pořádku, 1 některý zdroj (nebo přepočet) selhal, 2 hra nemá zdroj.
    Chyba jednoho zdroje nezastaví ostatní.
    """
    from app.stahovani import nacti_zdroje
    from app.stahovani.zaklad import stahni_a_uloz

    zdroje = nacti_zdroje()
    if args.hra:
        if args.hra not in zdroje:
            log.error("Hra %s nemá registrovaný zdroj stahování (registrované: %s)", args.hra,
                      ", ".join(sorted(zdroje)) or "žádné")
            return 2
        vybrane = [zdroje[args.hra]]
    else:
        vybrane = [zdroje[slug] for slug in sorted(zdroje)]
        if not vybrane:
            log.info("Žádný zdroj stahování není registrovaný, není co dělat")
    od = datetime.combine(args.od, datetime.min.time()) if args.od else None
    selhalo = 0
    with nova_db_relace() as db:
        for zdroj in vybrane:
            try:
                v = stahni_a_uloz(db, zdroj, od=od, suchy_beh=args.suchy_beh)
            except Exception:  # noqa: BLE001  rozbitý zdroj nesmí zastavit ostatní
                db.rollback()
                selhalo += 1
                log.exception("%s: stahování selhalo", zdroj.hra)
                continue
            log.info("Stahování %s (od %s): staženo=%d platných=%d neplatných=%d nových=%d vloženo=%d "
                     "duplicit=%d%s", v.hra, v.od.isoformat(sep=" ") if v.od else "začátku", v.stazeno,
                     v.platnych, v.neplatnych, v.novych, v.vlozeno, v.duplicit,
                     " (suchý běh, nic se neuložilo)" if args.suchy_beh else "")
            if v.vlozeno:
                from app.analysis import spocitej_a_uloz

                try:
                    spocitej_a_uloz(db, najdi_hru(v.hra))
                    log.info("%s: statistiky přepočítány", v.hra)
                except Exception:  # noqa: BLE001
                    db.rollback()
                    selhalo += 1
                    log.exception("%s: přepočet statistik po stažení selhal", v.hra)
    return 1 if selhalo else 0


def hlavni(argv: list[str] | None = None) -> int:
    """Rozebere argumenty a spustí zvolený příkaz; vrací návratový kód procesu."""
    settings = nacti_nastaveni()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-db", help="vytvoří tabulky, do prázdné databáze nahraje historii MAXA "
                                       "a přepočítá analýzy ve starém formátu")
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

    p = sub.add_parser("stahni", help="stáhne nové tahy ze zaregistrovaných zdrojů (docs/stahovani.md)")
    p.add_argument("--hra", default=None, help="jen tato hra (slug); bez něj všechny registrované zdroje")
    p.add_argument("--od", type=date.fromisoformat, default=None,
                   help="stahovat od data YYYY-MM-DD (výchozí: poslední uložený tah minus překryv)")
    p.add_argument("--suchy-beh", action="store_true", help="jen stáhne, zkontroluje a spočítá; nic neuloží")
    p.set_defaults(func=prikaz_stahni)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(hlavni())
