"""Stripe integration: checkout, customer portal and webhook event handling.

Plans (prices come from Stripe, ids from configuration):
  weekly    one-time payment, grants APP_WEEKLY_PASS_DAYS days, no renewal
  monthly   recurring subscription
  quarterly recurring subscription
"""
import logging
from datetime import UTC, datetime, timedelta

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import utcnow
from app.mailer import purchase_mail
from app.models import Subscription, User

log = logging.getLogger(__name__)

PLANS = {
    "weekly": {"mode": "payment", "price": "stripe_price_weekly", "label": "Týdenní přístup (7 dní)"},
    "monthly": {"mode": "subscription", "price": "stripe_price_monthly", "label": "Měsíční předplatné"},
    "quarterly": {"mode": "subscription", "price": "stripe_price_quarterly", "label": "Čtvrtletní předplatné"},
}
GRACE = timedelta(days=1)  # Stripe retries renewals; do not cut access mid-retry


def _configure(settings: Settings) -> None:
    if not settings.stripe_secret_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Platby nejsou nakonfigurované.")
    stripe.api_key = settings.stripe_secret_key


def _ensure_customer(db: Session, user: User) -> str:
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email, metadata={"user_id": str(user.id)})
        user.stripe_customer_id = customer["id"]
        db.commit()
    return user.stripe_customer_id


def create_checkout(db: Session, settings: Settings, user: User, plan: str) -> str:
    """Returns the Stripe Checkout URL. Consent was checked by the caller."""
    spec = PLANS.get(plan)
    if spec is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Neznámý tarif.")
    _configure(settings)
    price = getattr(settings, spec["price"])
    if not price:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Tarif není nakonfigurovaný.")
    waiver_at = utcnow().isoformat(timespec="seconds")
    metadata = {"user_id": str(user.id), "plan": plan, "withdrawal_waiver_at": waiver_at}
    base = settings.public_base_url.rstrip("/")
    params = {
        "mode": spec["mode"],
        "customer": _ensure_customer(db, user),
        "client_reference_id": str(user.id),
        "line_items": [{"price": price, "quantity": 1}],
        "metadata": metadata,
        "locale": "cs",
        "success_url": f"{base}/#checkout=success",
        "cancel_url": f"{base}/#checkout=cancel",
    }
    if spec["mode"] == "subscription":
        params["subscription_data"] = {"metadata": metadata}
    session = stripe.checkout.Session.create(**params)
    return session["url"]


def create_portal(settings: Settings, user: User) -> str:
    _configure(settings)
    if not user.stripe_customer_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Žádné předplatné ke správě.")
    session = stripe.billing_portal.Session.create(customer=user.stripe_customer_id,
                                                   return_url=settings.public_base_url)
    return session["url"]


def cancel_subscription(settings: Settings, subscription_id: str) -> None:
    try:
        _configure(settings)
        stripe.Subscription.cancel(subscription_id)
    except Exception:  # noqa: BLE001  account deletion must not fail on Stripe errors
        log.exception("Cancelling Stripe subscription %s failed", subscription_id)


def _ts(value) -> datetime | None:
    if not value:
        return None
    return datetime.fromtimestamp(int(value), UTC).replace(tzinfo=None)


def _period_end(sub: dict) -> datetime | None:
    """current_period_end moved from the subscription to its items in newer API versions."""
    end = sub.get("current_period_end")
    if not end:
        items = (sub.get("items") or {}).get("data") or []
        end = items[0].get("current_period_end") if items else None
    return _ts(end)


def _user_for(db: Session, metadata: dict | None, customer: str | None) -> User | None:
    uid = (metadata or {}).get("user_id")
    if uid and str(uid).isdigit():
        user = db.get(User, int(uid))
        if user:
            return user
    if customer:
        return db.scalars(select(User).where(User.stripe_customer_id == customer)).first()
    return None


def _subscription_row(db: Session, user: User, plan: str) -> Subscription:
    if user.subscription is None:
        user.subscription = Subscription(plan=plan, status="incomplete")
        db.flush()
    return user.subscription


def _on_checkout_completed(db: Session, settings: Settings, obj: dict, now: datetime) -> None:
    user = _user_for(db, obj.get("metadata"), obj.get("customer"))
    if user is None:
        log.error("checkout %s: user not found", obj.get("id"))
        return
    meta = obj.get("metadata") or {}
    plan = meta.get("plan", "monthly")
    row = _subscription_row(db, user, plan)
    row.plan = plan
    if meta.get("withdrawal_waiver_at"):
        row.withdrawal_waiver_at = datetime.fromisoformat(meta["withdrawal_waiver_at"])
    if obj.get("customer") and not user.stripe_customer_id:
        user.stripe_customer_id = obj["customer"]
    if obj.get("mode") == "payment":
        if obj.get("payment_status") != "paid":
            return
        start = row.valid_until if row.is_active(now) and row.valid_until else now
        row.valid_until = start + timedelta(days=settings.weekly_pass_days)
        row.status = "active"
    else:
        row.stripe_subscription_id = obj.get("subscription")
        row.status = "active"
        row.valid_until = max(row.valid_until or now, now + GRACE)  # refined by subscription events
    db.commit()
    purchase_mail(settings, user.email, PLANS.get(plan, {}).get("label", plan), meta.get("withdrawal_waiver_at"))


def _on_subscription_changed(db: Session, obj: dict, deleted: bool) -> None:
    row = db.scalars(select(Subscription).where(Subscription.stripe_subscription_id == obj.get("id"))).first()
    if row is None:
        user = _user_for(db, obj.get("metadata"), obj.get("customer"))
        if user is None:
            log.error("subscription %s: user not found", obj.get("id"))
            return
        row = _subscription_row(db, user, (obj.get("metadata") or {}).get("plan", "monthly"))
        row.stripe_subscription_id = obj.get("id")
    row.status = "canceled" if deleted else obj.get("status", row.status)
    end = _period_end(obj)
    if end and not deleted:
        row.valid_until = end + GRACE
    elif deleted:
        row.valid_until = min(row.valid_until or utcnow(), end or utcnow())
    db.commit()


def handle_event(db: Session, settings: Settings, event: dict, now: datetime | None = None) -> None:
    now = now or utcnow()
    kind = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed" or kind == "checkout.session.async_payment_succeeded":
        _on_checkout_completed(db, settings, obj, now)
    elif kind in ("customer.subscription.created", "customer.subscription.updated"):
        _on_subscription_changed(db, obj, deleted=False)
    elif kind == "customer.subscription.deleted":
        _on_subscription_changed(db, obj, deleted=True)
    else:
        log.debug("Ignoring Stripe event %s", kind)
