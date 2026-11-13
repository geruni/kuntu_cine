"""Piezas comunes de las pruebas de integracion de plataforma."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from sqlalchemy import text

from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import Reloj


@asynccontextmanager
async def recursos(
    url_bd: str, url_redis: str, *, conexiones: int = 5, desborde: int = 10
) -> AsyncIterator[tuple[BaseDatos, "Redis", Reloj, PuntosDeFalla]]:
    bd = BaseDatos(url_bd, tamano=conexiones, desborde=desborde)
    redis: Redis = Redis.from_url(url_redis)
    await redis.flushdb()
    async with bd.transaccion() as s:
        await s.execute(text("TRUNCATE outbox_evento, ejecucion_trabajo"))
    reloj = Reloj(con_desfase=True, lector=redis)
    fallas = PuntosDeFalla(habilitado=True, almacen=redis)
    try:
        yield bd, redis, reloj, fallas
    finally:
        await bd.cerrar()
        await redis.aclose()


@asynccontextmanager
async def conexiones(url_bd: str, url_redis: str) -> AsyncIterator[tuple[BaseDatos, "Redis"]]:
    """Como ``recursos`` pero sin vaciar nada (para mirar lo que dejo otro proceso)."""
    bd = BaseDatos(url_bd)
    redis: Redis = Redis.from_url(url_redis)
    try:
        yield bd, redis
    finally:
        await bd.cerrar()
        await redis.aclose()
