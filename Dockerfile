FROM node:24-slim AS web
WORKDIR /web
RUN npm install --global pnpm@12.6.0
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.17 /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/browsers \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    HOME=/home/jot \
    DATA_DIR=/data \
    PORT=8080

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

# Playwright needs libatomic1 to run at all, before it can install the rest
RUN apt-get update \
    && apt-get install --yes --no-install-recommends libatomic1 \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ backend/
COPY --from=web /web/dist web/dist/
RUN useradd --create-home jot && python -m compileall -q backend

# The kept disk belongs to root when it is first attached. Chrome opens pages
# from the internet, so everything after that runs without root.
CMD ["sh", "-c", "mkdir -p $DATA_DIR && chown -R jot:jot $DATA_DIR && exec setpriv --reuid=jot --regid=jot --init-groups uvicorn backend.server.app:app --host 0.0.0.0 --port $PORT"]
