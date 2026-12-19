"""Outgoing e-mail. Without APP_SMTP_HOST the message is only logged (development)."""
import logging
import smtplib
from email.message import EmailMessage

from app.config import Settings

log = logging.getLogger(__name__)


def send_mail(settings: Settings, to: str, subject: str, body: str) -> None:
    if not settings.smtp_host:
        log.warning("SMTP not configured; mail to %s not sent. Subject: %s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password or "")
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException):
        log.exception("Sending mail to %s failed", to)


def verification_mail(settings: Settings, to: str, token: str) -> None:
    link = f"{settings.public_base_url.rstrip('/')}/#verify={token}"
    send_mail(settings, to, "Potvrzení e-mailu",
              f"Dobrý den,\n\npro potvrzení e-mailové adresy otevřete tento odkaz (platí 24 hodin):\n{link}\n\n"
              "Pokud jste si účet nezakládali, zprávu ignorujte.\n")


def reset_mail(settings: Settings, to: str, token: str) -> None:
    link = f"{settings.public_base_url.rstrip('/')}/#reset={token}"
    send_mail(settings, to, "Obnovení hesla",
              f"Dobrý den,\n\nnové heslo si nastavíte na tomto odkazu (platí 1 hodinu):\n{link}\n\n"
              "Pokud jste o obnovení nežádali, zprávu ignorujte.\n")


def purchase_mail(settings: Settings, to: str, plan_label: str, waiver_at: str | None) -> None:
    """Confirmation on a durable medium, including the withdrawal waiver (§ 1837 l) OZ)."""
    waiver = (
        f"Dne {waiver_at} (UTC) jste výslovně souhlasili se zpřístupněním digitálního obsahu před "
        "uplynutím lhůty pro odstoupení a vzali jste na vědomí, že tím právo na odstoupení od smlouvy zaniká.\n"
        if waiver_at else ""
    )
    send_mail(settings, to, "Potvrzení objednávky",
              f"Dobrý den,\n\nděkujeme za objednávku: {plan_label}.\n{waiver}\n"
              f"Obchodní podmínky: {settings.public_base_url.rstrip('/')}/metodika.html#vop\n")
