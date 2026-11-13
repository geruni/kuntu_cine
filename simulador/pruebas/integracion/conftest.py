"""Redis real (testcontainers) y el simulador con demoras cortas.

Los avisos no salen a la red: un ``httpx.MockTransport`` los recibe y responde lo pedido.
Para cortar conexiones de verdad hace falta Uvicorn real (``servidor_real``).
"""

import asyncio
import hashlib
import hmac
import json
import socket
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
import uvicorn
from redis.asyncio import Redis
from testcontainers.community.redis import RedisContainer

from simulador.config import Config, Tiempos
from simulador.principal import crear_app

SECRETA = "clave-secreta"
PUBLICA = "clave-publica"
SECRETO_WEBHOOK = "secreto-webhook"
TOKEN_COMPROBANTES = "token-comprobantes"

TIEMPOS = Tiempos(
    aviso_demora_s=0.05,
    reintentos_aviso_s=(0.1, 0.1, 0.1, 0.1),
    pendiente_s=0.4,
    respuesta_lenta_s=1.0,
    ciclo_s=0.02,
    aviso_tiempo_limite_s=2.0,
)


@pytest.fixture(scope="session")
def url_redis() -> Iterator[str]:
    with RedisContainer("redis:7") as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/1"


@dataclass
class Receptor:
    """Hace de servidor de Kuntur para los avisos: guarda lo que llega y responde ``codigos``."""

    recibidos: list[httpx.Request] = field(default_factory=list)
    codigos: list[int] = field(default_factory=list)

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.recibidos.append(peticion)
        return httpx.Response(self.codigos.pop(0) if self.codigos else 200)

    def avisos(self) -> list[dict[str, Any]]:
        return [json.loads(p.content) for p in self.recibidos]

    async def esperar(self, cantidad: int, plazo_s: float = 3.0) -> list[dict[str, Any]]:
        bucle = asyncio.get_running_loop()
        fin = bucle.time() + plazo_s
        while len(self.recibidos) < cantidad and bucle.time() < fin:
            await asyncio.sleep(0.02)
        return self.avisos()


def firma_valida(peticion: httpx.Request, secreto: str = SECRETO_WEBHOOK) -> bool:
    partes = dict(p.split("=", 1) for p in peticion.headers["X-Sim-Firma"].split(","))
    esperado = hmac.new(
        secreto.encode(), partes["t"].encode() + b"." + peticion.content, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(esperado, partes["v1"])


@dataclass
class Sim:
    http: httpx.AsyncClient
    receptor: Receptor

    async def token(self, **datos: Any) -> str:
        cuerpo = datos or {"numero": "4111111111111111"}
        if "codigo" in cuerpo:
            cuerpo = {"medio": "yape", "celular": "987654321", **cuerpo}
        else:
            cuerpo = {
                "medio": "tarjeta",
                "vencimiento": "12/30",
                "cvv": "123",
                "titular": "NOMBRE APELLIDO",
                **cuerpo,
            }
        r = await self.http.post(
            "/pasarela/v1/tokens", json=cuerpo, headers={"Authorization": f"Bearer {PUBLICA}"}
        )
        assert r.status_code == 201, r.text
        return str(r.json()["token"])

    async def cobrar(
        self, token: str, clave: str, monto: int = 3750, medio: str = "tarjeta"
    ) -> httpx.Response:
        return await self.http.post(
            "/pasarela/v1/cargos",
            json={
                "monto_centimos": monto,
                "moneda": "PEN",
                "medio": medio,
                "token": token,
                "referencia": "KC-7H2K9QXM",
            },
            headers={"Authorization": f"Bearer {SECRETA}", "Idempotency-Key": clave},
        )

    async def get(self, ruta: str, **params: str) -> httpx.Response:
        return await self.http.get(
            ruta, params=params, headers={"Authorization": f"Bearer {SECRETA}"}
        )


def _config(url_publica: str = "http://kuntur.prueba") -> Config:
    return Config(
        redis_url="",
        clave_secreta=SECRETA,
        clave_publica=PUBLICA,
        secreto_webhook=SECRETO_WEBHOOK,
        token_comprobantes=TOKEN_COMPROBANTES,
        url_publica=url_publica,
        tiempos=TIEMPOS,
    )


async def _redis_limpio(url_redis: str) -> Redis:
    redis = Redis.from_url(url_redis, decode_responses=True)
    await redis.flushdb()
    return redis


@pytest.fixture
async def sim(url_redis: str) -> AsyncIterator[Sim]:
    receptor = Receptor()
    app = crear_app(
        _config(),
        redis=await _redis_limpio(url_redis),
        cliente_avisos=httpx.AsyncClient(transport=httpx.MockTransport(receptor)),
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://sim") as c,
    ):
        yield Sim(c, receptor)


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
async def servidor_real(url_redis: str) -> AsyncIterator[Sim]:
    """El simulador en Uvicorn de verdad: hace falta para cortar la conexion TCP."""
    receptor = Receptor()
    app = crear_app(
        _config(),
        redis=await _redis_limpio(url_redis),
        cliente_avisos=httpx.AsyncClient(transport=httpx.MockTransport(receptor)),
    )
    puerto = _puerto_libre()
    servidor = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning", lifespan="on")
    )
    tarea = asyncio.create_task(servidor.serve())
    while not servidor.started:
        await asyncio.sleep(0.01)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{puerto}") as c:
        yield Sim(c, receptor)
    servidor.should_exit = True
    await tarea
