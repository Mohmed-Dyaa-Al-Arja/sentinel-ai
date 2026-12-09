# Build from the repo root:  docker build -f backend/Dockerfile -t sentinel-backend .
FROM python:3.11-slim
WORKDIR /app/backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 GITLEAKS_BIN=/usr/local/bin/gitleaks
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates fonts-dejavu-core && rm -rf /var/lib/apt/lists/* \
 && curl -sL https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz | tar xz -C /usr/local/bin gitleaks
COPY backend/requirements.txt ./
COPY security-tools/requirements.txt /tmp/st-req.txt
RUN pip install --no-cache-dir -r requirements.txt -r /tmp/st-req.txt
COPY backend/ ./
COPY docs/ /app/docs/
COPY security-tools/ /app/security-tools/
RUN useradd -m app && chown -R app /app && mkdir -p /data/storage && chown -R app /data/storage
USER app
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
