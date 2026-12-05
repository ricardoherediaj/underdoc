# Underdoc MCP server (root src/), built with uv on Python 3.14.
# Same course Docker style as packages/nova/Dockerfile: multi-stage, uv from the official image.

# ============================================
# Stage 1: Build stage with uv
# ============================================
FROM python:3.14-slim AS builder

# Install uv for fast dependency management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Dependency files first, for layer caching. The lockfile covers the whole uv
# workspace; --package underdoc installs only this server's dependencies.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --package underdoc --no-install-project

# ============================================
# Stage 2: Runtime stage
# ============================================
FROM python:3.14-slim AS runtime

# Create non-root user for security
RUN useradd --create-home --shell /bin/bash underdoc

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder --chown=underdoc:underdoc /app/.venv /app/.venv

# Copy application source code and the voice rules it serves as resources
COPY --chown=underdoc:underdoc src/ /app/src/
COPY --chown=underdoc:underdoc voice/ /app/voice/

USER underdoc

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app" \
    PYTHONUNBUFFERED=1

# Default command: the MCP server over stdio (same entry point as `uv run python -m src.server`).
CMD ["python", "-m", "src.server"]
