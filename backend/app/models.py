"""ORM modely: uživatelé, předplatné, ceny, jednorázové tokeny, tahy a uložené analýzy.

Názvy tříd, atributů, tabulek a sloupců jsou součástí schématu databáze, proto zůstávají anglicky.
"""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, ted_utc


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), index=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc)

    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", order_by="Subscription.product"
    )
    tokens: Mapped[list["AuthToken"]] = relationship(cascade="all, delete-orphan")


class Subscription(Base):
    """Předplatné jednoho produktu (`product` = slug hry, nebo 'vse' pro všechny loterie)."""

    __tablename__ = "subscriptions"
    __table_args__ = (UniqueConstraint("user_id", "product", name="uq_subscription_user_product"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    product: Mapped[str] = mapped_column(String(32), default="vse")
    plan: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), index=True, default=None)
    withdrawal_waiver_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc, onupdate=ted_utc)

    user: Mapped[User] = relationship(back_populates="subscriptions")

    def je_aktivni(self, now: datetime) -> bool:
        """Platí předplatné v okamžiku `now`?"""
        return (
            self.status in ("active", "trialing")
            and self.valid_until is not None
            and self.valid_until > now
        )


class Price(Base):
    """Cena tarifu jednoho produktu v celých Kč a odpovídající Product/Price ve Stripe."""

    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("product", "plan", name="uq_price_product_plan"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    product: Mapped[str] = mapped_column(String(32))  # slug hry | "vse"
    plan: Mapped[str] = mapped_column(String(16))  # weekly | monthly | quarterly
    amount_czk: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    stripe_price_id: Mapped[str | None] = mapped_column(String(255), default=None)
    stripe_product_id: Mapped[str | None] = mapped_column(String(255), default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc, onupdate=ted_utc)


class AuthToken(Base):
    """Jednorázové tokeny pro ověření e-mailu a obnovu hesla (ukládá se jen hash)."""

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # "verify" | "reset"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


class Draw(Base):
    """Jeden tah. `numbers` mapuje název osudí -> čísla v pořadí tažení.

    `drawn_at` je místní čas Europe/Prague. `line` rozlišuje více tahů zveřejněných
    pod jedním zdrojovým ID (Sportka losuje dva řádky: line 1 a 2).
    """

    __tablename__ = "draws"
    __table_args__ = (
        UniqueConstraint("game", "source_id", "line", name="uq_draw_source"),
        Index("ix_draws_game_time", "game", "drawn_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    game: Mapped[str] = mapped_column(String(32))
    source_id: Mapped[str] = mapped_column(String(64))
    line: Mapped[int] = mapped_column(Integer, default=1)
    drawn_at: Mapped[datetime] = mapped_column(DateTime)
    slot: Mapped[str | None] = mapped_column(String(16), default=None)
    numbers: Mapped[dict] = mapped_column(JSONB)
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)


class Analysis(Base):
    """Předpočítané statistiky jedné hry, zapisuje je úloha compute."""

    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_game_time", "game", "computed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game: Mapped[str] = mapped_column(String(32))
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc)
    draws_count: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSONB)


class CardConfig(Base):
    """Nastavení jedné karty pro jednu hru; chybějící řádek = výchozí hodnoty z registru karet."""

    __tablename__ = "card_configs"
    __table_args__ = (UniqueConstraint("game", "card_key", name="uq_card_config_game_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game: Mapped[str] = mapped_column(String(32))
    card_key: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    public: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc, onupdate=ted_utc)
