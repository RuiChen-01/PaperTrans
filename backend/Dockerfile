FROM python:3.12-slim AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra engine --no-install-project
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini README.md ./
RUN uv sync --frozen --no-dev --extra engine && useradd --uid 10001 --create-home papertrans && mkdir -p /app/storage && chown papertrans:papertrans /app/storage
USER papertrans
ENV PATH="/app/.venv/bin:$PATH" UV_NO_SYNC=1 PYTHONUNBUFFERED=1
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM runtime AS production
