"""Nastavení aplikace, načtené z proměnných prostředí s prefixem APP_."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Nastaveni(BaseSettings):
    """Názvy polí odpovídají proměnným prostředí (APP_ + název velkými písmeny), proto zůstávají anglicky."""

    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    env: str = "prod"  # "dev" zmírní kontrolu tajemství a zapne /api/docs
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://lottery:lottery@localhost:5432/lottery"

    # Relace (JWT v HttpOnly cookie)
    jwt_secret: str = "change-me"
    session_ttl_hours: int = 24 * 7
    cookie_secure: bool = True
    public_base_url: str = "http://localhost:8080"

    # Odchozí e-maily (ověření, obnova hesla). Bez hostitele se maily jen zapíšou do logu.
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

    def over_pro_provoz(self) -> None:
        """Mimo vývoj odmítne start serveru API se slabým nebo výchozím tajemstvím JWT.

        Volá ji jen továrna aplikace (app.main); úlohy CLI (CronJoby) dostávají jen APP_DATABASE_URL.
        """
        if self.env == "dev":
            return
        if self.jwt_secret == "change-me" or len(self.jwt_secret) < 32:
            raise RuntimeError("APP_JWT_SECRET musí být náhodný řetězec o délce alespoň 32 znaků")


@lru_cache
def nacti_nastaveni() -> Nastaveni:
    """Nastavení načtené jednou a uložené v cache (testy ji mažou přes cache_clear)."""
    return Nastaveni()
