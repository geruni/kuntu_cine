"""Eventos en vivo entre dos procesos ``api`` reales que comparten Redis (T-004)."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from redis.asyncio import Redis

from kuntur.plataforma.vivo import Conexion, Vivo

SERVIDOR = Path(__file__).resolve().parents[3]


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def dos_api(url_redis: str, url_bd: str) -> Iterator[tuple[str, str]]:
    procesos = []
    urls = []
    entorno = {**os.environ, "KC_REDIS_URL": url_redis, "KC_BD_URL": url_bd, "KC_ENTORNO": "prueba"}
    for _ in range(2):
        puerto = _puerto_libre()
        procesos.append(
            subprocess.Popen(  # noqa: S603  (comando fijo)
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "--factory",
                    "pruebas.integracion.plataforma.app_vivo:crear",
                    "--port",
                    str(puerto),
                    "--log-level",
                    "warning",
                ],
                cwd=SERVIDOR,
                env=entorno,
            )
        )
        urls.append(f"http://127.0.0.1:{puerto}")
    try:
        for url in urls:
            limite = time.monotonic() + 30
            while True:
                try:
                    if httpx.get(f"{url}/api/v1/salud/vivo", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > limite:
                    raise RuntimeError(f"{url} no arranco")
                time.sleep(0.2)
        yield urls[0], urls[1]
    finally:
        for p in procesos:
            p.terminate()
            p.wait(timeout=10)


async def _eventos(respuesta: httpx.Response) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    evento = ""
    async for linea in respuesta.aiter_lines():
        if linea.startswith("event: "):
            evento = linea.removeprefix("event: ")
        elif linea.startswith("data: "):
            yield evento, json.loads(linea.removeprefix("data: "))


async def test_mensaje_publicado_en_un_proceso_llega_al_otro_en_menos_de_1_s(
    dos_api: tuple[str, str],
) -> None:
    url_a, url_b = dos_api
    canal = f"compra:{uuid.uuid4()}"
    async with (
        httpx.AsyncClient(timeout=10) as c,
        c.stream("GET", f"{url_a}/api/v1/eventos", params={"canal": canal}) as r,
    ):
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["x-accel-buffering"] == "no"
        assert r.headers["cache-control"] == "no-store"
        eventos = _eventos(r)
        assert await anext(eventos) == ("resincronizar", {"canal": canal, "motivo": "conexion"})
        # El repartidor de A ya esta suscrito (arranco con la app).
        inicio = time.monotonic()
        pub = await c.post(
            f"{url_b}/api/v1/prueba-vivo",
            json={
                "canal": canal,
                "tipo": "compra.actualizada",
                "datos": {"estado": "completada"},
            },
        )
        assert pub.status_code == 200
        evento, datos = await asyncio.wait_for(anext(eventos), 5)
        demora = time.monotonic() - inicio
    assert (evento, datos) == ("compra.actualizada", {"estado": "completada", "canal": canal})
    assert demora < 1.0, f"tardo {demora:.3f} s"


async def test_cambios_de_asientos_llegan_agrupados(dos_api: tuple[str, str]) -> None:
    url_a, url_b = dos_api
    canal = f"funcion:{uuid.uuid4()}"
    async with (
        httpx.AsyncClient(timeout=10) as c,
        c.stream("GET", f"{url_a}/api/v1/eventos", params={"canal": canal}) as r,
    ):
        eventos = _eventos(r)
        await anext(eventos)
        for i in range(5):
            await c.post(
                f"{url_b}/api/v1/prueba-vivo",
                json={
                    "canal": canal,
                    "tipo": "asientos.cambiados",
                    "datos": {
                        "cambios": [{"asiento_id": f"a{i}", "estado": "apartado", "version": 1}]
                    },
                },
            )
        evento, datos = await asyncio.wait_for(anext(eventos), 5)
    assert evento == "asientos.cambiados"
    assert sorted(c["asiento_id"] for c in datos["cambios"]) == [f"a{i}" for i in range(5)]


async def test_cola_llena_produce_resincronizar(url_redis: str) -> None:
    redis: Redis = Redis.from_url(url_redis)
    vivo = Vivo(redis)
    await vivo.repartidor.iniciar()
    await vivo.repartidor.esperar_listo()
    canal = f"compra:{uuid.uuid4()}"
    lento = Conexion(canales=(canal,), sesion_id="s")  # un cliente que no lee
    vivo.repartidor.registrar(lento)
    for i in range(300):
        await vivo.publicar(canal, "compra.actualizada", {"i": i})
    await asyncio.sleep(0.5)
    mensajes = []
    while not lento.cola.empty():
        mensajes.append(lento.cola.get_nowait())
    await vivo.repartidor.detener()
    await redis.aclose()
    assert lento.descartes == 1
    assert mensajes[0] == ("resincronizar", {"canal": canal, "motivo": "mensajes_perdidos"})
    # Tras el aviso siguen llegando los nuevos: 300 - 256 publicados despues del descarte.
    assert [m[1]["i"] for m in mensajes[1:] if m is not None] == list(range(257, 300))


async def test_apagar_la_replica_cierra_sus_conexiones(url_redis: str) -> None:
    redis: Redis = Redis.from_url(url_redis)
    vivo = Vivo(redis)
    await vivo.repartidor.iniciar()
    con = Conexion(canales=(f"compra:{uuid.uuid4()}",), sesion_id="s")
    vivo.repartidor.registrar(con)
    await vivo.repartidor.detener()
    await redis.aclose()
    assert con.cola.get_nowait() is None
