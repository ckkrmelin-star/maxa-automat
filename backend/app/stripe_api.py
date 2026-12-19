"""Klient Stripe (StripeClient) s pevně danou verzí API.

Verze API je přišpendlená v kódu, aby povýšení knihovny `stripe` nezměnilo tvar požadavků ani odpovědí
bez vědomí vývojáře. Při povýšení knihovny verzi zvedni vědomě (a zkontroluj changelog Stripe API);
stejnou verzi nastav i u webhookového endpointu v dashboardu Stripe (viz README).
"""
import stripe
from fastapi import HTTPException, status

from app.config import Nastaveni

STRIPE_API_VERZE = "2026-12-16.endive"


def stripe_klient(api_key: str) -> stripe.StripeClient:
    """Nový klient Stripe pro daný tajný klíč (testy tuto funkci nahrazují falešným klientem)."""
    return stripe.StripeClient(api_key, stripe_version=STRIPE_API_VERZE, max_network_retries=2)


def klient_z_nastaveni(settings: Nastaveni) -> stripe.StripeClient:
    """Klient Stripe podle nastavení; bez klíče 503 (platby nejsou nakonfigurované)."""
    if not settings.stripe_secret_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Platby nejsou nakonfigurované.")
    return stripe_klient(settings.stripe_secret_key)


def over_podpis_webhooku(payload: bytes, podpis: str, tajemstvi: str) -> str:
    """Ověří podpis webhooku a vrátí tělo jako text. Chyba: stripe.SignatureVerificationError / ValueError."""
    text = payload.decode("utf-8")  # UnicodeDecodeError je ValueError
    stripe.WebhookSignature.verify_header(text, podpis, tajemstvi)
    return text
