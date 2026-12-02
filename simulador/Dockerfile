# Unidad `simulador` (E02 §3, E11 §2.1): pasarela y proveedor de comprobantes de mentira.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv
# T-054 (trivy): parches de Debian pendientes y fuera `pip` (vende librerias vulnerables y aqui
# instala `uv`). Igual que en servidor/Dockerfile.
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y -q pip
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY simulador ./simulador
RUN uv sync --frozen --no-dev

RUN useradd --no-create-home --uid 10001 simulador
USER simulador

EXPOSE 9000
# Un solo proceso: el candado de cargos y reembolsos vive en memoria (simulador/pasarela.py).
CMD ["uvicorn", "--factory", "simulador.principal:crear_app", "--host", "0.0.0.0", "--port", "9000", "--no-access-log"]
