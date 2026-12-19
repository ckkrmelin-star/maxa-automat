"""ORM modely: uživatelé, předplatné, jednorázové tokeny, tahy a uložené analýzy.

Názvy tříd, atributů, tabulek a sloupců jsou součástí schématu databáze, proto zůstávají anglicky.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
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

    subscription: Mapped["Subscription | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    tokens: Mapped[list["AuthToken"]] = relationship(cascade="all, delete-orphan")


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    plan: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), index=True, default=None)
    withdrawal_waiver_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ted_utc, onupdate=ted_utc)

    user: Mapped[User] = relationship(back_populates="subscription")

    def je_aktivni(self, now: datetime) -> bool:
        """Platí předplatné v okamžiku `now`?"""
        return (
            self.status in ("active", "trialing")
            and self.valid_until is not None
            and self.valid_until > now
        )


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
