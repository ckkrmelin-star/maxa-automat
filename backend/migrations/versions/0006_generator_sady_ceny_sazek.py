"""Generátor: uložené sady uživatelů a ceny sázek spravované v administraci.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_sets",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("game", sa.String(32), nullable=False),
        sa.Column("method", sa.String(64), nullable=False),
        sa.Column("params", JSONB, nullable=False),
        sa.Column("numbers", JSONB, nullable=False),
        sa.Column("layout", JSONB, nullable=True),
        sa.Column("after_draw_at", sa.DateTime, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_saved_sets_user_created", "saved_sets", ["user_id", "created_at"])
    op.create_table(
        "bet_prices",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("game", sa.String(32), nullable=False),
        sa.Column("bet_type", sa.String(32), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("amount_hal", sa.Integer, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("game", "bet_type", "size", name="uq_bet_price_game_type_size"),
    )


def downgrade() -> None:
    op.drop_table("bet_prices")
    op.drop_index("ix_saved_sets_user_created", table_name="saved_sets")
    op.drop_table("saved_sets")
