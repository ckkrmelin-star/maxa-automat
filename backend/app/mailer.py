"""Odchozí e-maily. Bez APP_SMTP_HOST se zpráva jen zapíše do logu (vývoj)."""
import logging
import smtplib
from email.message import EmailMessage

from app.config import Nastaveni

log = logging.getLogger(__name__)


def posli_mail(settings: Nastaveni, to: str, subject: str, body: str) -> None:
    """Odešle e-mail přes SMTP; chyba se jen zaloguje, požadavek kvůli ní nespadne."""
    if not settings.smtp_host:
        log.warning("SMTP není nastavené; mail pro %s se neposlal. Předmět: %s\n%s", to, subject, body)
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
        log.exception("Odeslání mailu pro %s selhalo", to)


def mail_overeni(settings: Nastaveni, to: str, token: str) -> None:
    """Mail s odkazem na potvrzení e-mailové adresy."""
    link = f"{settings.public_base_url.rstrip('/')}/#verify={token}"
    posli_mail(settings, to, "Potvrzení e-mailu",
               f"Dobrý den,\n\npro potvrzení e-mailové adresy otevřete tento odkaz (platí 24 hodin):\n{link}\n\n"
               "Pokud jste si účet nezakládali, zprávu ignorujte.\n")


def mail_obnovy_hesla(settings: Nastaveni, to: str, token: str) -> None:
    """Mail s odkazem na nastavení nového hesla."""
    link = f"{settings.public_base_url.rstrip('/')}/#reset={token}"
    posli_mail(settings, to, "Obnovení hesla",
               f"Dobrý den,\n\nnové heslo si nastavíte na tomto odkazu (platí 1 hodinu):\n{link}\n\n"
               "Pokud jste o obnovení nežádali, zprávu ignorujte.\n")


def mail_o_nakupu(settings: Nastaveni, to: str, plan_label: str, waiver_at: str | None) -> None:
    """Potvrzení na trvalém nosiči včetně vzdání se práva na odstoupení (§ 1837 písm. l) OZ)."""
    waiver = (
        f"Dne {waiver_at} (UTC) jste výslovně souhlasili se zpřístupněním digitálního obsahu před "
        "uplynutím lhůty pro odstoupení a vzali jste na vědomí, že tím právo na odstoupení od smlouvy zaniká.\n"
        if waiver_at else ""
    )
    posli_mail(settings, to, "Potvrzení objednávky",
               f"Dobrý den,\n\nděkujeme za objednávku: {plan_label}.\n{waiver}\n"
               f"Obchodní podmínky: {settings.public_base_url.rstrip('/')}/metodika.html#vop\n")
