"""ORM models: users, subscriptions, one-time auth tokens, draws and stored analyses."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), index=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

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
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="subscription")

    def is_active(self, now: datetime) -> bool:
        return (
            self.status in ("active", "trialing")
            and self.valid_until is not None
            and self.valid_until > now
        )


class AuthToken(Base):
    """One-time tokens for e-mail verification and password reset (only the hash is stored)."""

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # "verify" | "reset"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


class Draw(Base):
    """One drawing. `numbers` maps pool name -> numbers in drawing order.

    `drawn_at` is local Europe/Prague time. `line` separates several drawings
    published under one source id (Sportka draws two rows: line 1 and 2).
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
    """Precomputed statistics for one game, written by the compute job."""

    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_game_time", "game", "computed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game: Mapped[str] = mapped_column(String(32))
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    draws_count: Mapped[int] = mapped_column(Integer)
    data: Mapped[dict] = mapped_column(JSONB)
