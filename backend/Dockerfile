# Image backend DMS AI Platform (FastAPI + uvicorn). Konfigurasi lewat env (lihat .env.example), bukan .env di image.
# Bookworm: pg_dump 15 cocok dengan core DB pgvector:pg15 untuk backup sebelum migrasi (init_db.py).
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Driver ODBC 18 untuk sumber SQL Server (pyodbc). Matikan dengan --build-arg ODBC_SQLSERVER=false bila tidak dipakai.
ARG ODBC_SQLSERVER=true
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends postgresql-client ca-certificates curl gnupg; \
    if [ "$ODBC_SQLSERVER" = "true" ]; then \
      curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg; \
      echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
        > /etc/apt/sources.list.d/mssql-release.list; \
      apt-get update; \
      ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc; \
    fi; \
    apt-get purge -y --auto-remove curl gnupg; \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install -r requirements.txt -c constraints.txt

COPY app ./app
COPY sql ./sql
COPY init_db.py ./

# Pengguna tanpa hak root. backups/ untuk dump sebelum migrasi, poc_vanna/_artefak untuk berkas hasil sementara Vanna.
RUN useradd --system --uid 10001 --no-create-home --home-dir /app dms \
    && mkdir -p /app/backups /app/poc_vanna/_artefak \
    && chown -R dms /app/backups /app/poc_vanna
USER dms

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# UVICORN_WORKERS > 1 aman karena staging/production mewajibkan batas laju di Redis.
# ROOT_PATH=/api di belakang nginx frontend supaya URL /docs dan openapi.json benar.
# Konfigurasi divalidasi sebelum uvicorn: dengan banyak worker, supervisor uvicorn terus menghidupkan ulang worker
# yang mati sehingga kontainer tidak pernah keluar walau konfigurasinya salah.
CMD ["sh", "-c", "python -c 'import app.core.config' && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-1} ${ROOT_PATH:+--root-path $ROOT_PATH} --no-server-header"]
