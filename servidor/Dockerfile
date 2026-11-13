# Imagen unica para api y worker (E11 §2.1); KC_PROCESO elige que arranca.
FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# Dependencias primero para aprovechar la cache de capas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY kuntur ./kuntur
COPY semilla ./semilla
COPY alembic.ini ./
COPY migraciones ./migraciones
RUN uv sync --frozen --no-dev

RUN useradd --no-create-home --uid 10001 kuntur
USER kuntur

COPY arrancar.sh /usr/local/bin/arrancar
ENV KC_PROCESO=api
EXPOSE 8000
CMD ["arrancar"]
