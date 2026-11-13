"""Transaccion por peticion, salud y reloj compartido contra PostgreSQL y Redis reales."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import text

from kuntur.plataforma.bd import BaseDatos, SesionBD, al_confirmar
from kuntur.plataforma.config import Config
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import CLAVE_DESFASE
from kuntur.principal import crear_app


@pytest.fixture
async def app(url_bd: str, url_redis: str) -> AsyncIterator[FastAPI]:
    base = Config()  # type: ignore[call-arg]  # llaves de relleno del conftest raiz
    config = base.model_copy(
        update={"bd_url": SecretStr(url_bd), "redis_url": url_redis, "entorno": "prueba"}
    )
    app = crear_app(config)
    avisos: list[str] = []
    app.state.avisos = avisos

    async with app.state.bd.transaccion() as s:
        await s.execute(text("DROP TABLE IF EXISTS t002"))
        await s.execute(text("CREATE TABLE t002 (n int PRIMARY KEY)"))

    @app.post("/api/v1/insertar/{n}")
    async def insertar(n: int, sesion: SesionBD) -> dict[str, int]:
        await sesion.execute(text("INSERT INTO t002 (n) VALUES (:n)"), {"n": n})

        async def avisar() -> None:
            avisos.append(f"insertado {n}")

        al_confirmar(sesion, avisar)
        if n < 0:
            raise ErrorDeNegocio("ESTADO_INVALIDO")
        return {"n": n}

    @app.get("/api/v1/ahora")
    async def ahora() -> dict[str, str]:
        return {"ahora": app.state.reloj.ahora().isoformat()}

    yield app
    await app.state.redis.delete(CLAVE_DESFASE)
    await app.state.bd.cerrar()
    await app.state.redis.aclose()


@pytest.fixture
async def cliente(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        yield c


async def _filas(app: FastAPI) -> list[int]:
    async with app.state.bd.transaccion() as s:
        return list((await s.execute(text("SELECT n FROM t002 ORDER BY n"))).scalars())


async def test_peticion_exitosa_confirma_y_luego_avisa(
    app: FastAPI, cliente: httpx.AsyncClient
) -> None:
    r = await cliente.post("/api/v1/insertar/1")
    assert r.status_code == 200
    assert await _filas(app) == [1]
    assert app.state.avisos == ["insertado 1"]


async def test_error_de_negocio_revierte_y_no_avisa(
    app: FastAPI, cliente: httpx.AsyncClient
) -> None:
    r = await cliente.post("/api/v1/insertar/-1")
    assert r.status_code == 409
    assert r.json()["codigo"] == "ESTADO_INVALIDO"
    assert await _filas(app) == []
    assert app.state.avisos == []


async def test_fallo_al_confirmar_llega_al_cliente(
    app: FastAPI, cliente: httpx.AsyncClient
) -> None:
    # El COMMIT ocurre antes de enviar la respuesta: una violacion de clave no se ve como 200.
    assert (await cliente.post("/api/v1/insertar/5")).status_code == 200
    async with app.state.bd.transaccion() as s:
        # Restriccion diferida: solo se comprueba en el COMMIT, despues del manejador.
        await s.execute(
            text("ALTER TABLE t002 ADD COLUMN g int GENERATED ALWAYS AS (n % 2) STORED")
        )
        await s.execute(
            text("ALTER TABLE t002 ADD CONSTRAINT t002_g UNIQUE (g) DEFERRABLE INITIALLY DEFERRED")
        )
    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        r = await c.post("/api/v1/insertar/7")
    assert r.status_code == 500
    assert r.json()["codigo"] == "ERROR_INTERNO"
    assert await _filas(app) == [5]
    assert app.state.avisos == ["insertado 5"]


async def test_nivel_de_aislamiento_read_committed(app: FastAPI) -> None:
    base: BaseDatos = app.state.bd
    async with base.transaccion() as s:
        nivel = (await s.execute(text("SHOW transaction_isolation"))).scalar_one()
    assert nivel == "read committed"


async def test_salud_listo_con_dependencias_reales(cliente: httpx.AsyncClient) -> None:
    r = await cliente.get("/api/v1/salud/listo")
    assert r.status_code == 200
    assert r.json() == {"estado": "ok", "bd": True, "redis": True}


async def test_salud_listo_503_sin_bd(url_redis: str) -> None:
    base = Config()  # type: ignore[call-arg]
    config = base.model_copy(update={"redis_url": url_redis})  # bd_url apunta a un puerto cerrado
    app = crear_app(config)
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        r = await c.get("/api/v1/salud/listo")
    await app.state.redis.aclose()
    assert r.status_code == 503
    assert r.json() == {"estado": "no_listo", "bd": False, "redis": True}


async def test_reloj_lee_el_desfase_compartido_en_cada_peticion(
    app: FastAPI, cliente: httpx.AsyncClient
) -> None:
    from datetime import datetime

    antes = datetime.fromisoformat((await cliente.get("/api/v1/ahora")).json()["ahora"])
    # Otro proceso (la API de prueba en otra replica) mueve el reloj.
    await app.state.redis.set(CLAVE_DESFASE, "7200")
    despues = datetime.fromisoformat((await cliente.get("/api/v1/ahora")).json()["ahora"])
    assert 7200 <= (despues - antes).total_seconds() < 7260
