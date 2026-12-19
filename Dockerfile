# syntax=docker/dockerfile:1.7
# Jeden obraz: FastAPI obsluhuje /api i statický frontend (frontend/public -> /app/static).
# Kontext sestavení je kořen repozitáře.
# Cíle:     api (výchozí)  - uvicorn na portu 8000 (API + statické soubory) a úlohy CLI
#                            (python -m app.cli init-db | compute | import-csv | stahni); obsahuje
#                            Chromium + chromedriver pro zdroj MAXA (app/stahovani/maxa.py)
#           test           - ruff + pytest; potřebuje Postgres (APP_TEST_DATABASE_URL), viz docker-compose.yml
FROM python:3.15-slim AS zavislosti
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_STATIC_DIR=/app/static
WORKDIR /app
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

FROM zavislosti AS base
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

FROM zavislosti AS api
# Headless Chromium pro stahování tahů MAXA (Selenium). Jen v obrazu api, testy ho nepotřebují;
# vrstva je před kódem, aby se při změně kódu nestahovala znovu.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*
COPY --from=base /app /app
USER 10001
EXPOSE 8000
# X-Forwarded-For/-Proto vyhodnocuje aplikace jen od proxy z APP_TRUSTED_PROXIES (app.main), uvicorn je ignoruje.
CMD ["uvicorn", "app.main:vytvor_aplikaci", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--no-proxy-headers"]
