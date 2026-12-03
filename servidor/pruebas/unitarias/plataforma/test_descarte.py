"""Descarte de carga (T-053, duda 400): pasado el tope de peticiones en curso, 503 al instante."""

import asyncio
import time
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from kuntur.plataforma.descarte import MAX_EN_CURSO, MAX_ESPERA_SEG, MiddlewareDescarte
from kuntur.principal import crear_app


def _app_con_espera(max_en_curso: int) -> tuple[FastAPI, asyncio.Event]:
    soltar = asyncio.Event()
    app = FastAPI()

    @app.get("/api/v1/lenta")
    async def lenta() -> dict[str, bool]:
        await soltar.wait()
        return {"ok": True}

    @app.get("/api/v1/eventos")
    async def eventos() -> dict[str, bool]:
        await soltar.wait()
        return {"ok": True}

    @app.get("/api/v1/salud/listo")
    async def listo() -> dict[str, bool]:
        return {"ok": True}

    app.add_middleware(MiddlewareDescarte, max_en_curso=max_en_curso)
    return app, soltar


@pytest.fixture
def armado() -> tuple[FastAPI, asyncio.Event]:
    return _app_con_espera(2)


@pytest.fixture
async def cliente(armado: tuple[FastAPI, asyncio.Event]) -> AsyncIterator[httpx.AsyncClient]:
    transporte = httpx.ASGITransport(app=armado[0])
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        yield c


async def _hasta(condicion, segundos: float = 2.0) -> None:  # type: ignore[no-untyped-def]
    for _ in range(int(segundos / 0.01)):
        if condicion():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("no se cumplio a tiempo")


def _middleware(app: FastAPI) -> MiddlewareDescarte:
    if app.middleware_stack is None:
        # La misma pila que usara la app (si no, la arma de nuevo en la primera peticion).
        app.middleware_stack = app.build_middleware_stack()
    pila = app.middleware_stack
    while not isinstance(pila, MiddlewareDescarte):
        pila = pila.app  # type: ignore[attr-defined]
    return pila


async def test_pasado_el_tope_responde_503_con_retry_after(
    armado: tuple[FastAPI, asyncio.Event], cliente: httpx.AsyncClient
) -> None:
    app, soltar = armado
    primeras = [asyncio.create_task(cliente.get("/api/v1/lenta")) for _ in range(2)]
    await _hasta(lambda: app.middleware_stack is not None and _middleware(app).en_curso == 2)

    r = await cliente.get("/api/v1/lenta")
    assert r.status_code == 503
    assert r.headers["retry-after"] == "1"
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo = r.json()
    assert cuerpo["codigo"] == "ERROR_INTERNO"  # E02 §11 no tiene otro; el estado es el real
    assert cuerpo["status"] == 503

    soltar.set()
    assert [p.status_code for p in await asyncio.gather(*primeras)] == [200, 200]
    # Al terminar, el contador vuelve a 0 y se atiende de nuevo.
    assert _middleware(app).en_curso == 0
    assert (await cliente.get("/api/v1/lenta")).status_code == 200


async def test_el_sse_y_la_salud_no_cuentan_ni_se_descartan(
    armado: tuple[FastAPI, asyncio.Event], cliente: httpx.AsyncClient
) -> None:
    app, soltar = armado
    sse = [asyncio.create_task(cliente.get("/api/v1/eventos")) for _ in range(5)]
    lentas = [asyncio.create_task(cliente.get("/api/v1/lenta")) for _ in range(2)]
    await _hasta(lambda: app.middleware_stack is not None and _middleware(app).en_curso == 2)

    # Con el proceso lleno, la salud sigue diciendo la verdad.
    assert (await cliente.get("/api/v1/salud/listo")).status_code == 200
    soltar.set()
    respuestas = await asyncio.gather(*sse, *lentas)
    assert all(r.status_code == 200 for r in respuestas)


async def test_un_error_de_la_app_no_deja_el_contador_arriba() -> None:
    app = FastAPI()

    @app.get("/api/v1/falla")
    async def falla() -> None:
        raise RuntimeError("x")

    app.add_middleware(MiddlewareDescarte, max_en_curso=1)
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        for _ in range(3):
            assert (await c.get("/api/v1/falla")).status_code == 500
    assert _middleware(app).en_curso == 0


async def test_en_la_app_real_el_503_lleva_traza_id() -> None:
    app = crear_app()
    _middleware(app).max_en_curso = 0  # todo se descarta
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        r = await c.get("/api/v1/sedes")
    assert r.status_code == 503
    assert r.json()["traza_id"] == r.headers["x-traza-id"]
    assert r.headers["cache-control"] == "no-store"


def test_el_tope_deja_pasar_la_rafaga_de_la_4_3() -> None:
    # 1 000 apartados a la vez entre 4 procesos (2 replicas x 2, el minimo de E03 §9).
    assert MAX_EN_CURSO >= 1000 / 4


@pytest.mark.parametrize(
    ("enviada", "estado"),
    [
        (lambda: time.time() - MAX_ESPERA_SEG - 1, 503),  # espero de mas en la cola
        (lambda: time.time() - 0.2, 200),
        (lambda: "no-es-un-numero", 200),  # mal formada: no es motivo para rechazar
    ],
)
async def test_se_descarta_lo_que_espero_demasiado_desde_el_proxy(enviada, estado: int) -> None:  # type: ignore[no-untyped-def]
    app, soltar = _app_con_espera(100)
    soltar.set()
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        r = await c.get("/api/v1/lenta", headers={"X-KC-Enviada": str(enviada())})
        assert r.status_code == estado
        # El SSE y la salud no se descartan ni por espera.
        assert (
            await c.get("/api/v1/salud/listo", headers={"X-KC-Enviada": "1"})
        ).status_code == 200
