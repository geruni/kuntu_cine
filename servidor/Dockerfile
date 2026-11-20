# Imagen para api y worker (E11 §2.1); KC_PROCESO elige que arranca. El worker se construye con
# KC_EXTRAS=pronostico (pandas y scikit-learn, E03 §2): la API no las lleva.
FROM python:3.13-slim AS base
ARG KC_EXTRAS=""
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app

# Dependencias primero para aprovechar la cache de capas.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project ${KC_EXTRAS:+--extra $KC_EXTRAS}
COPY kuntur ./kuntur
COPY semilla ./semilla
COPY alembic.ini ./
COPY migraciones ./migraciones
RUN uv sync --frozen --no-dev ${KC_EXTRAS:+--extra $KC_EXTRAS}

RUN useradd --no-create-home --uid 10001 kuntur
USER kuntur

COPY arrancar.sh /usr/local/bin/arrancar
ENV KC_PROCESO=api
EXPOSE 8000
CMD ["arrancar"]
