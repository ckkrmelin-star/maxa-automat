"""Billing endpoints. Checkout requires explicit consent to the terms and the withdrawal waiver."""
import json
import logging

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import billing
from app.config import get_settings
from app.db import get_db
from app.deps import require_user, require_verified
from app.models import User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])


class CheckoutIn(BaseModel):
    plan: str
    accept_terms: bool = False
    waive_withdrawal: bool = False


@router.post("/checkout")
def checkout(body: CheckoutIn, user: User = Depends(require_verified), db: Session = Depends(get_db)) -> dict:
    if not (body.accept_terms and body.waive_withdrawal):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Pro objednávku je potřeba souhlas s podmínkami a s okamžitým zpřístupněním obsahu.")
    return {"url": billing.create_checkout(db, get_settings(), user, body.plan)}


@router.post("/portal")
def portal(user: User = Depends(require_user)) -> dict:
    return {"url": billing.create_portal(get_settings(), user)}


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if not settings.stripe_webhook_secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook není nakonfigurovaný.")
    payload = await request.body()
    try:
        stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""),
                                       settings.stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        log.warning("Rejected Stripe webhook: %s", exc)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Neplatný podpis.") from exc
    billing.handle_event(db, settings, json.loads(payload))
    return {"received": True}
