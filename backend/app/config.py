"""Nastavení aplikace, načtené z proměnných prostředí s prefixem APP_."""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Nastaveni(BaseSettings):
    """Názvy polí odpovídají proměnným prostředí (APP_ + název velkými písmeny), proto zůstávají anglicky."""

    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    env: str = "prod"  # "dev" zmírní kontrolu tajemství a zapne /api/docs
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://lottery:lottery@localhost:5432/lottery"

    # Relace (JWT v HttpOnly cookie). Platnost se při používání průběžně obnovuje (app.relace).
    jwt_secret: str = "change-me"
    session_ttl_hours: int = 72
    cookie_secure: bool = True
    public_base_url: str = "http://localhost:8080"

    # Proxy, jejichž X-Forwarded-For/-Proto se bere vážně (IP nebo CIDR oddělené čárkou; "*" nikdy
    # v produkci). V k8s adresy, ze kterých se k podu připojuje Traefik (viz README).
    trusted_proxies: str = "127.0.0.1"
    # Další povolené hodnoty hlavičky Host (oddělené čárkou) kromě hostitele z APP_PUBLIC_BASE_URL.
    allowed_hosts: str = ""

    # Odchozí e-maily (ověření, obnova hesla). Bez hostitele se mail neodešle; v produkci je povinný.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "noreply@example.com"
    smtp_starttls: bool = True

    # Stripe. Ceny se zadávají v administraci (/admin-ceny.html), Stripe objekty vytvoří aplikace.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    weekly_pass_days: int = 7

    # Statický frontend servírovaný na `/` (obraz nastaví /app/static; výchozí je adresář v repozitáři)
    static_dir: str = str(Path(__file__).resolve().parents[2] / "frontend" / "public")

    # Správci (e-maily oddělené čárkou). Data tahů nahrávají přes /admin.html.
    admin_emails: str = ""
    upload_max_bytes: int = 20 * 1024 * 1024

    # Limity analýzy (aby běh CronJobu zůstal omezený)
    analysis_max_draws: int = 20000
    backtest_max_steps: int = 2000

    @property
    def mnozina_mailu_spravcu(self) -> frozenset[str]:
        """E-maily správců malými písmeny, bez prázdných položek."""
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    @property
    def je_dev(self) -> bool:
        """Vývojové prostředí (zapnuté /api/docs, odkazy z mailů v logu)."""
        return self.env == "dev"

    @property
    def povolene_hosty(self) -> frozenset[str]:
        """Povolené hodnoty hlavičky Host (bez portu, malými písmeny)."""
        hosty = {urlsplit(self.public_base_url).hostname or ""}
        hosty |= {h.strip().lower() for h in self.allowed_hosts.split(",")}
        return frozenset(h for h in hosty if h)

    def over_pro_provoz(self) -> None:
        """Mimo vývoj odmítne start serveru API s nebezpečným nastavením.

        Volá ji jen továrna aplikace (app.main); úlohy CLI (CronJoby) dostávají jen APP_DATABASE_URL.
        """
        if self.je_dev:
            return
        if self.jwt_secret == "change-me" or len(self.jwt_secret) < 32:
            raise RuntimeError("APP_JWT_SECRET musí být náhodný řetězec o délce alespoň 32 znaků")
        if not self.smtp_host:
            # Bez SMTP by se ověřovací a resetovací odkazy nikam nedostaly (a nesmí skončit v logu).
            raise RuntimeError("APP_SMTP_HOST je v produkci povinný")
        if not self.public_base_url.startswith("https://"):
            raise RuntimeError("APP_PUBLIC_BASE_URL musí v produkci začínat https://")
        if self.stripe_secret_key and not self.stripe_webhook_secret:
            raise RuntimeError("S APP_STRIPE_SECRET_KEY je povinný i APP_STRIPE_WEBHOOK_SECRET")
        if "*" in self.trusted_proxies:
            raise RuntimeError("APP_TRUSTED_PROXIES nesmí v produkci obsahovat *")


@lru_cache
def nacti_nastaveni() -> Nastaveni:
    """Nastavení načtené jednou a uložené v cache (testy ji mažou přes cache_clear)."""
    return Nastaveni()
