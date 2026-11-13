"""Formato de error de E07 §2, cabeceras de E07 §1 y transaccion por peticion."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from pydantic import Field

from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada
from kuntur.principal import crear_app


class Entrada(EsquemaEntrada):
    cantidad: int
    items: list[int] = Field(default_factory=list)


def _app() -> FastAPI:
    app = crear_app()

    @app.get("/api/v1/negocio")
    async def negocio() -> None:
        raise ErrorDeNegocio("ASIENTO_NO_DISPONIBLE", "F-12 fue tomado.", asiento_ids=["a", "b"])

    @app.get("/api/v1/limite")
    async def limite() -> None:
        raise ErrorDeNegocio("LIMITE_DE_PETICIONES", cabeceras={"Retry-After": "7"})

    @app.post("/api/v1/entrada")
    async def entrada(cuerpo: Entrada) -> dict[str, int]:
        return {"cantidad": cuerpo.cantidad}

    @app.get("/api/v1/explota")
    async def explota() -> None:
        raise RuntimeError("documento 12345678")

    return app


@pytest.fixture
async def cliente() -> AsyncIterator[httpx.AsyncClient]:
    # Como en produccion: el error no previsto llega al cliente como 500.
    transporte = httpx.ASGITransport(app=_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        yield c


def _es_problema(r: httpx.Response, estado: int, codigo: str) -> dict[str, object]:
    assert r.status_code == estado
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo: dict[str, object] = r.json()
    assert cuerpo["codigo"] == codigo
    assert cuerpo["status"] == estado
    assert cuerpo["type"] == f"https://kuntur.example/errores/{codigo}"
    assert isinstance(cuerpo["title"], str)
    assert cuerpo["traza_id"] == r.headers["x-traza-id"]
    return cuerpo


async def test_error_de_negocio(cliente: httpx.AsyncClient) -> None:
    cuerpo = _es_problema(await cliente.get("/api/v1/negocio"), 409, "ASIENTO_NO_DISPONIBLE")
    assert cuerpo["detalle"] == "F-12 fue tomado."
    assert cuerpo["datos"] == {"asiento_ids": ["a", "b"]}


async def test_error_con_cabeceras(cliente: httpx.AsyncClient) -> None:
    r = await cliente.get("/api/v1/limite")
    _es_problema(r, 429, "LIMITE_DE_PETICIONES")
    assert r.headers["retry-after"] == "7"


async def test_ruta_inexistente_es_no_encontrado(cliente: httpx.AsyncClient) -> None:
    _es_problema(await cliente.get("/api/v1/no-existe"), 404, "NO_ENCONTRADO")
    _es_problema(await cliente.get("/ruta-que-no-existe-en-kuntur"), 404, "NO_ENCONTRADO")


async def test_validacion_con_errores_por_campo(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post("/api/v1/entrada", json={"cantidad": "x", "items": [1, "y"]})
    cuerpo = _es_problema(r, 422, "VALIDACION")
    datos = cuerpo["datos"]
    assert isinstance(datos, dict)
    campos = {e["campo"] for e in datos["errores"]}
    assert campos == {"cantidad", "items[1]"}
    # El valor recibido no vuelve en la respuesta.
    assert '"y"' not in r.text


async def test_campo_desconocido_es_validacion(cliente: httpx.AsyncClient) -> None:
    r = await cliente.post("/api/v1/entrada", json={"cantidad": 1, "precio": "1.00"})
    cuerpo = _es_problema(r, 422, "VALIDACION")
    datos = cuerpo["datos"]
    assert isinstance(datos, dict)
    assert datos["errores"][0]["campo"] == "precio"


async def test_error_no_previsto_sin_detalles(cliente: httpx.AsyncClient) -> None:
    r = await cliente.get("/api/v1/explota")
    cuerpo = _es_problema(r, 500, "ERROR_INTERNO")
    assert "detalle" not in cuerpo
    assert "12345678" not in r.text
    assert "RuntimeError" not in r.text


async def test_toda_respuesta_lleva_traza_y_no_store(cliente: httpx.AsyncClient) -> None:
    a = await cliente.get("/api/v1/salud/vivo")
    b = await cliente.get("/api/v1/salud/vivo")
    for r in (a, b):
        assert len(r.headers["x-traza-id"]) == 32
        assert r.headers["cache-control"] == "no-store"
    assert a.headers["x-traza-id"] != b.headers["x-traza-id"]


def test_codigo_fuera_de_la_lista_es_error_de_programacion() -> None:
    with pytest.raises(ValueError, match="E02"):
        ErrorDeNegocio("ASIENTO_OCUPADO")


def test_ruta_registrada_es_la_plantilla_con_prefijo() -> None:
    from starlette.routing import Route

    from kuntur.plataforma.telemetria import _ruta

    async def nada() -> None: ...

    ruta = Route("/funciones/{funcion_id}", nada)
    scope = {"path": "/api/v1/funciones/0198-abc", "route": ruta}
    assert _ruta(scope) == "/api/v1/funciones/{funcion_id}"
    assert _ruta({"path": "/x"}) == "(sin_ruta)"
