"""MAXA: sváteční dvojité tahy z historie převedené na večerní a odpolední tah.

O svátcích bývá večerní tah MAXA už odpoledne (13:45–15:00 UTC). Historický export je podle hodiny
označil oba „odpoledne“, takže se uložily jako `<den>|odpoledne` řádek 1 a 2 (14:10 a 14:11).
Ověřeno proti API maxa.cz (draws/grouped, typ EVENING/AFTERNOON) pro všech 55 takových dní:
řádek 1 je večerní tah, řádek 2 odpolední. Migrace převede:
  řádek 1 → slot vecer, řádek 1, `<den>|vecer`, 18:10
  řádek 2 → slot odpoledne, řádek 1, `<den>|odpoledne`, 14:10
Jen pro ověřené dny níže a jen pokud den má přesně starý tvar (bez večerního tahu), takže je
opakovatelná. Stejný výsledek dává import historie (app.importer._radky_historie_maxa).

Revision ID: 0004
Revises: 0003
"""
from alembic import op
from sqlalchemy import text

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

OVERENE_DNY = [
    "2013-12-24", "2013-12-25", "2013-12-31", "2014-01-01",
    "2014-12-24", "2014-12-25", "2014-12-31", "2015-01-01",
    "2015-12-24", "2015-12-25", "2015-12-31", "2016-01-01",
    "2016-12-24", "2016-12-25", "2016-12-31", "2017-01-01",
    "2017-12-24", "2017-12-25", "2017-12-31", "2018-01-01",
    "2018-12-24", "2018-12-25", "2018-12-26", "2018-12-31", "2019-01-01",
    "2019-12-24", "2019-12-25", "2019-12-26", "2019-12-31", "2020-01-01",
    "2020-12-24", "2020-12-25", "2020-12-26", "2020-12-31", "2021-01-01",
    "2021-12-24", "2021-12-25", "2021-12-26", "2021-12-31", "2022-01-01",
    "2022-12-24", "2022-12-25", "2022-12-26", "2022-12-31", "2023-01-01",
    "2023-12-24", "2023-12-25", "2023-12-26", "2023-12-31", "2024-01-01",
    "2024-12-24", "2024-12-25", "2024-12-26", "2024-12-31", "2025-01-01",
]


def _ma(den: str, slot: str, line: int) -> str:
    """Podmínka SQL: existuje tah MAXA `<den>|<slot>` s daným řádkem."""
    return (f"EXISTS (SELECT 1 FROM draws x WHERE x.game = 'maxa' AND x.source_id = '{den}|{slot}' "
            f"AND x.line = {line})")


def _nema_vecer(den: str) -> str:
    return f"NOT EXISTS (SELECT 1 FROM draws x WHERE x.game = 'maxa' AND x.source_id = '{den}|vecer')"


def upgrade() -> None:
    conn = op.get_bind()
    for den in OVERENE_DNY:
        # Pořadí kvůli uq_draw_source: nejdřív uvolnit (<den>|odpoledne, 1), pak na něj posunout řádek 2.
        conn.execute(text(
            f"UPDATE draws SET slot = 'vecer', source_id = '{den}|vecer', line = 1, "
            f"drawn_at = DATE '{den}' + TIME '18:10' "
            f"WHERE game = 'maxa' AND source_id = '{den}|odpoledne' AND line = 1 "
            f"AND {_ma(den, 'odpoledne', 2)} AND {_nema_vecer(den)}"))
        conn.execute(text(
            f"UPDATE draws SET line = 1, drawn_at = DATE '{den}' + TIME '14:10' "
            f"WHERE game = 'maxa' AND source_id = '{den}|odpoledne' AND line = 2 "
            f"AND NOT {_ma(den, 'odpoledne', 1)} AND {_ma(den, 'vecer', 1)}"))


def downgrade() -> None:
    conn = op.get_bind()
    for den in OVERENE_DNY:
        conn.execute(text(
            f"UPDATE draws SET line = 2, drawn_at = DATE '{den}' + TIME '14:11' "
            f"WHERE game = 'maxa' AND source_id = '{den}|odpoledne' AND line = 1 "
            f"AND NOT {_ma(den, 'odpoledne', 2)} AND {_ma(den, 'vecer', 1)} "
            f"AND NOT {_ma(den, 'vecer', 2)}"))
        conn.execute(text(
            f"UPDATE draws SET slot = 'odpoledne', source_id = '{den}|odpoledne', line = 1, "
            f"drawn_at = DATE '{den}' + TIME '14:10' "
            f"WHERE game = 'maxa' AND source_id = '{den}|vecer' AND line = 1 "
            f"AND {_ma(den, 'odpoledne', 2)} AND NOT {_ma(den, 'odpoledne', 1)}"))
