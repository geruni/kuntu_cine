"""Cuerpo maximo de E10 §9 (T-054): 64 KB; 1 MB solo en la sincronizacion del lector."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI, Request

from kuntur.plataforma.limites import (
    LIMITE_BYTES,
    LIMITE_SINCRONIZACION_BYTES,
    limite_de,
)
from kuntur.principal import crear_app


def _app() -> FastAPI:
    app = crear_app()

    @app.post("/api/v1/eco")
    async def eco(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    return app


@pytest.fixture
async def cliente() -> AsyncIterator[httpx.AsyncClient]:
    transporte = httpx.ASGITransport(app=_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        yield c


def _es_cuerpo_grande(r: httpx.Response) -> None:
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo = r.json()
    assert cuerpo["codigo"] == "VALIDACION"
    assert cuerpo["datos"]["errores"][0]["campo"] == "cuerpo"
    assert cuerpo["traza_id"] == r.headers["x-traza-id"]


async def _por_trozos(total: int, trozo: int = 8192) -> AsyncIterator[bytes]:
    enviado = 0
    while enviado < total:
        n = min(trozo, total - enviado)
        enviado += n
        yield b"x" * n


async def test_justo_en_el_limite_pasa(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post("/api/v1/eco", content=b"x" * LIMITE_BYTES)
    assert r.status_code == 200
    assert r.json() == {"bytes": LIMITE_BYTES}


async def test_un_byte_de_mas_es_validacion(cliente: httpx.AsyncClient) -> None:
    _es_cuerpo_grande(await cliente.post("/api/v1/eco", content=b"x" * (LIMITE_BYTES + 1)))


async def test_content_length_invalido_es_validacion(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post("/api/v1/eco", content=b"{}", headers={"content-length": "-1"})
    _es_cuerpo_grande(r)


async def test_por_trozos_sin_content_length_tambien_se_corta(cliente: httpx.AsyncClient) -> None:
    """Sin Content-Length nada impide mandar megas: el limite se cuenta al recibir."""
    _es_cuerpo_grande(await cliente.post("/api/v1/eco", content=_por_trozos(LIMITE_BYTES + 1)))


async def test_por_trozos_dentro_del_limite_llega_entero_a_la_app(
    cliente: httpx.AsyncClient,
) -> None:
    r = await cliente.post("/api/v1/eco", content=_por_trozos(LIMITE_BYTES - 10, trozo=1000))
    assert r.status_code == 200
    assert r.json() == {"bytes": LIMITE_BYTES - 10}


async def test_la_sincronizacion_admite_hasta_1_mb(cliente: httpx.AsyncClient) -> None:
    """500 validaciones no caben en 64 KB (E07 §8.3). Sin sesion la ruta responde por permisos,
    no por tamano: el limite no la corto."""
    r = await cliente.post("/api/v1/ingreso/sincronizaciones", content=b"x" * (LIMITE_BYTES * 4))
    assert not (r.status_code == 422 and r.json()["datos"]["errores"][0]["campo"] == "cuerpo")
    grande = await cliente.post(
        "/api/v1/ingreso/sincronizaciones", content=b"x" * (LIMITE_SINCRONIZACION_BYTES + 1)
    )
    _es_cuerpo_grande(grande)


def test_el_limite_de_1_mb_es_solo_para_el_post_de_sincronizacion() -> None:
    assert limite_de("POST", "/api/v1/ingreso/sincronizaciones") == LIMITE_SINCRONIZACION_BYTES
    assert limite_de("POST", "/api/v1/ingreso/sincronizaciones/") == LIMITE_SINCRONIZACION_BYTES
    assert limite_de("GET", "/api/v1/ingreso/sincronizaciones") == LIMITE_BYTES
    assert limite_de("POST", "/api/v1/ingreso/validaciones") == LIMITE_BYTES
