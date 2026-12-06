FROM postgres:16-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends python3 python3-venv ca-certificates \
    && python3 -m venv /opt/backup-venv \
    && /opt/backup-venv/bin/pip install --no-cache-dir --upgrade "setuptools>=78.1.1" \
    && /opt/backup-venv/bin/pip install --no-cache-dir "boto3>=1.35.0,<2.0" "cryptography>=50.0.0,<51.0" \
    && rm -f /usr/local/bin/gosu \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/backup-venv/bin:${PATH}"
COPY app ./app
USER postgres
CMD ["python", "-m", "app.scripts.database_backup"]
