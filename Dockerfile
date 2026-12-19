# syntax=docker/dockerfile:1.7
# Jeden obraz: FastAPI obsluhuje /api i statický frontend (frontend/public -> /app/static).
# Kontext sestavení je kořen repozitáře.
# Cíle:     api (výchozí)  - uvicorn na portu 8000 (API + statické soubory) a úlohy CLI
#                            (python -m app.cli init-db | compute | import-csv)
#           test           - ruff + pytest; potřebuje Postgres (APP_TEST_DATABASE_URL), viz docker-compose.yml
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_STATIC_DIR=/app/static
WORKDIR /app
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY backend/seed ./seed
COPY frontend/public ./static

FROM base AS test
COPY backend/requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY backend/pyproject.toml ./
COPY backend/tests ./tests
RUN ruff check app tests migrations
CMD ["pytest", "-q"]

FROM base AS api
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:vytvor_aplikaci", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
