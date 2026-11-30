FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# Apply current Debian security updates before installing Python dependencies.
# This includes the fixed libzstd1 package for CVE-2026-124851.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app --no-create-home app

COPY --chown=app:app app ./app

EXPOSE 8000
USER app
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
