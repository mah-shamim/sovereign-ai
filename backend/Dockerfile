FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-ben libxml2-dev libxmlsec1-dev libxmlsec1-openssl pkg-config \\
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app --no-create-home app \
    && mkdir -p /var/lib/sovereign/quarantine \
    && chown -R app:app /var/lib/sovereign

COPY --chown=app:app app ./app
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app alembic.ini ./alembic.ini

EXPOSE 8000
USER app
CMD ["sh", "-c", "python -m app.bootstrap_db_role && alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
