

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
    && curl --retry 5 --retry-all-errors --retry-delay 3 --connect-timeout 20 --max-time 300 -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && chmod 0644 /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_24.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && case "$TARGETARCH" in \
         amd64|arm64) K6_ARCH="$TARGETARCH" ;; \
         *) echo "Unsupported build architecture for k6: $TARGETARCH" >&2; exit 1 ;; \
       esac \
    && curl --retry 5 --retry-all-errors --retry-delay 3 --connect-timeout 20 --max-time 300 -fsSL "https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-linux-${K6_ARCH}.tar.gz" \
    | tar xz --strip-components=1 -C /usr/local/bin "k6-v2.4.0-linux-${K6_ARCH}/k6" \
    && case "$TARGETARCH" in \
         amd64) GITLEAKS_ARCH=x64 ;; \
         arm64) GITLEAKS_ARCH=arm64 ;; \
         *) echo "Unsupported build architecture for Gitleaks: $TARGETARCH" >&2; exit 1 ;; \
       esac \
    && curl --retry 5 --retry-all-errors --retry-delay 3 --connect-timeout 20 --max-time 300 -fsSL "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_${GITLEAKS_ARCH}.tar.gz" \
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


# Install Node.js testing and analysis tools in smaller layers.
# Keeping each npm transaction bounded avoids oversized single image layers
# when the registry is behind a request-size-limited proxy.
RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --global \
    eslint prettier @biomejs/biome jscpd depcheck knip madge

RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --global \
    dependency-cruiser markdownlint-cli jest vitest newman

RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --global \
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
