"""Odchozí e-maily.

Tělo zprávy ani odkazy s tokeny se nikdy nelogují: kdo čte logy, mohl by převzít účet.
Bez APP_SMTP_HOST (smí jen vývoj, produkce bez něj nenastartuje) se zaloguje jen to, že mail
neodešel; odkaz z mailu se vypíše pouze při APP_ENV=dev, aby šel vývoj vyzkoušet.
"""
import logging
import smtplib
from email.message import EmailMessage

from app.config import Nastaveni

log = logging.getLogger(__name__)


def zamaskuj_mail(adresa: str) -> str:
    """E-mail do logu: jen první znak místní části a doména (a***@example.com)."""
    jmeno, _, domena = adresa.partition("@")
    return f"{jmeno[:1]}***@{domena}" if domena else "***"


def posli_mail(settings: Nastaveni, to: str, subject: str, body: str, odkaz: str | None = None) -> None:
    """Odešle e-mail přes SMTP; chyba se jen zaloguje, požadavek kvůli ní nespadne.

    `odkaz` je odkaz s tokenem obsažený v těle; vypíše se do logu jen ve vývoji bez SMTP.
    """
    if not settings.smtp_host:
        if settings.je_dev:
            log.warning("SMTP není nastavené; mail „%s“ pro %s se neposlal. Odkaz (jen dev): %s",
                        subject, to, odkaz or "–")
        else:
            log.error("SMTP není nastavené; mail „%s“ pro %s se neposlal.", subject, zamaskuj_mail(to))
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
        log.exception("Odeslání mailu „%s“ pro %s selhalo", subject, zamaskuj_mail(to))


def mail_overeni(settings: Nastaveni, to: str, token: str) -> None:
    """Mail s odkazem na potvrzení e-mailové adresy."""
    link = f"{settings.public_base_url.rstrip('/')}/#verify={token}"
    posli_mail(settings, to, "Potvrzení e-mailu",
               f"Dobrý den,\n\npro potvrzení e-mailové adresy otevřete tento odkaz (platí 24 hodin):\n{link}\n\n"
               "Pokud jste si účet nezakládali, zprávu ignorujte.\n", odkaz=link)


def mail_obnovy_hesla(settings: Nastaveni, to: str, token: str) -> None:
    """Mail s odkazem na nastavení nového hesla."""
    link = f"{settings.public_base_url.rstrip('/')}/#reset={token}"
    posli_mail(settings, to, "Obnovení hesla",
               f"Dobrý den,\n\nnové heslo si nastavíte na tomto odkazu (platí 1 hodinu):\n{link}\n\n"
               "Pokud jste o obnovení nežádali, zprávu ignorujte.\n", odkaz=link)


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
