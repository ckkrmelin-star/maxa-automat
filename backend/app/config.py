"""Application settings, loaded from environment variables with the APP_ prefix."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    env: str = "prod"  # "dev" relaxes the secret checks and enables /api/docs
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://lottery:lottery@localhost:5432/lottery"

    # Sessions (JWT in an HttpOnly cookie)
    jwt_secret: str = "change-me"
    session_ttl_hours: int = 24 * 7
    cookie_secure: bool = True
    public_base_url: str = "http://localhost:8080"

    # Outgoing e-mail (verification, password reset). Without a host, mails are only logged.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "noreply@example.com"
    smtp_starttls: bool = True

    # Stripe. The weekly price must be a one-time price, the others recurring.
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_price_weekly: str | None = None
    stripe_price_monthly: str | None = None
    stripe_price_quarterly: str | None = None
    weekly_pass_days: int = 7

    # Static frontend served at `/` (the image sets /app/static; the default is the repo checkout)
    static_dir: str = str(Path(__file__).resolve().parents[2] / "frontend" / "public")

    # Administrators (comma-separated e-mails). They upload draw data through /admin.html.
    admin_emails: str = ""
    upload_max_bytes: int = 20 * 1024 * 1024

    # Analysis limits (keep CronJob runtimes bounded)
    analysis_max_draws: int = 20000
    backtest_max_steps: int = 2000

    @property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    def validate_for_runtime(self) -> None:
        if self.env == "dev":
            return
        if self.jwt_secret == "change-me" or len(self.jwt_secret) < 32:
            raise RuntimeError("APP_JWT_SECRET must be a random string of at least 32 characters")


@lru_cache
def get_settings() -> Settings:
    return Settings()
