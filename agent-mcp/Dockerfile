

# Build from the repo root: docker build -f agent-mcp/Dockerfile -t sentinel-agent .

FROM python:3.11.18-slim-bookworm

ARG TARGETARCH

WORKDIR /app/agent-mcp

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GITLEAKS_BIN=/usr/local/bin/gitleaks

# Install Node.js 24 from NodeSource
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg cloc default-jdk-headless maven \
    && install -d -m 0755 /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && chmod 0644 /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_24.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && install -d -m 0755 /usr/share/keyrings \
    && curl -fsSL https://dl.k6.io/key.gpg | gpg --dearmor -o /usr/share/keyrings/k6-archive-keyring.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/k6-archive-keyring.gpg] https://dl.k6.io/deb stable main" > /etc/apt/sources.list.d/k6.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends k6 \
    && rm -rf /var/lib/apt/lists/* \
    && case "$TARGETARCH" in \
         amd64) GITLEAKS_ARCH=x64 ;; \
         arm64) GITLEAKS_ARCH=arm64 ;; \
         *) echo "Unsupported build architecture for Gitleaks: $TARGETARCH" >&2; exit 1 ;; \
       esac \
    && curl -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_${GITLEAKS_ARCH}.tar.gz" \
    | tar xz -C /usr/local/bin gitleaks

# Copy Python requirements
COPY agent-mcp/requirements.txt ./
COPY security-tools/requirements.txt /tmp/st-req.txt

# Install Agent runtime dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install security and testing dependencies
RUN pip install --no-cache-dir -r /tmp/st-req.txt
COPY security-tools/database-requirements.txt /tmp/database-requirements.txt

RUN python -m venv /opt/database-tools \
    && /opt/database-tools/bin/pip install --no-cache-dir -r /tmp/database-requirements.txt


# Install Node.js testing and analysis tools
RUN npm install --global \
    eslint prettier @biomejs/biome jscpd depcheck knip madge \
    dependency-cruiser markdownlint-cli jest vitest newman \
    @usebruno/cli dredd @stryker-mutator/core \
    @stryker-mutator/jest-runner @stryker-mutator/vitest-runner artillery@^2

# Copy project files
COPY agent-mcp/ ./
COPY security-tools/ /app/security-tools/

# Create non-root user
RUN useradd -m app \
    && chown -R app /app \
    && mkdir -p /data/storage \
    && chown -R app /data/storage

USER app

EXPOSE 9000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "9000"]
