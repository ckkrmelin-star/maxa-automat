"""Předplatné per loterie: tabulka cen a sloupec `product` u předplatného.

Stávající předplatná se převedou na balíček všech loterií (`product='vse'`).

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prices",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("product", sa.String(32), nullable=False),
        sa.Column("plan", sa.String(16), nullable=False),
        sa.Column("amount_czk", sa.Integer, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("stripe_price_id", sa.String(255), nullable=True),
        sa.Column("stripe_product_id", sa.String(255), nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("product", "plan", name="uq_price_product_plan"),
    )
    # Výchozí hodnota sloupce převede existující řádky; pak ji odstraníme (model ji nemá).
    op.add_column("subscriptions", sa.Column("product", sa.String(32), nullable=False, server_default="vse"))
    op.alter_column("subscriptions", "product", server_default=None)
    op.drop_constraint("subscriptions_user_id_key", "subscriptions", type_="unique")
    op.create_unique_constraint("uq_subscription_user_product", "subscriptions", ["user_id", "product"])


def downgrade() -> None:
    # Původní schéma dovolí jen jedno předplatné na uživatele: zůstane balíček, ostatní se zahodí.
    op.execute("DELETE FROM subscriptions s WHERE s.product <> 'vse' AND EXISTS "
               "(SELECT 1 FROM subscriptions o WHERE o.user_id = s.user_id AND o.id <> s.id "
               "AND (o.product = 'vse' OR o.id < s.id))")
    op.drop_constraint("uq_subscription_user_product", "subscriptions", type_="unique")
    op.drop_column("subscriptions", "product")
    op.create_unique_constraint("subscriptions_user_id_key", "subscriptions", ["user_id"])
    op.drop_table("prices")
