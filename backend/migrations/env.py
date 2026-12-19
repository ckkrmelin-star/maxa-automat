"""Prostředí Alembicu: URL databáze se bere z APP_DATABASE_URL, nikdy z alembic.ini."""
from alembic import context

from app import models  # noqa: F401  zaregistruje tabulky v Base.metadata
from app.db import Base, nacti_engine

target_metadata = Base.metadata


def spust_migrace_offline() -> None:
    """Vygeneruje SQL bez připojení k databázi."""
    from app.config import nacti_nastaveni

    context.configure(url=nacti_nastaveni().database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def spust_migrace_online() -> None:
    """Aplikuje migrace přes připojení aplikace."""
    with nacti_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    spust_migrace_offline()
else:
    spust_migrace_online()
