"""Cortacircuitos con estado en Redis (E09 §5.4)."""

import pytest

from kuntur.plataforma.cortacircuitos import Cortacircuitos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj

from .apoyo import recursos


async def _rechaza(c: Cortacircuitos) -> int:
    with pytest.raises(ErrorDeNegocio) as exc:
        await c.permitir()
    assert exc.value.codigo == "PASARELA_NO_DISPONIBLE"
    return int(exc.value.cabeceras["Retry-After"])


async def test_recorre_cerrado_abierto_semiabierto_cerrado(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (_, redis, reloj, _f):
        # Dos replicas que comparten el estado.
        a = Cortacircuitos("pasarela", redis, reloj)
        b = Cortacircuitos("pasarela", redis, reloj)

        for _ in range(4):
            await a.permitir()
            await a.falla()
        assert await a.estado() == "cerrado"
        await a.exito()  # un exito reinicia la cuenta de fallas consecutivas
        for _ in range(4):
            await a.falla()
        assert await b.estado() == "cerrado"
        await b.falla()  # quinta falla consecutiva
        assert await a.estado() == "abierto"

        # Abierto: rechaza al instante, en todas las replicas, con Retry-After.
        assert await _rechaza(a) == 30
        reloj.fijar_desfase_local(20)
        assert await _rechaza(b) == 10

        # A los 30 s: una sola llamada de prueba.
        reloj.fijar_desfase_local(30)
        await a.permitir()
        assert await a.estado() == "semiabierto"
        await _rechaza(b)
        await a.exito()
        assert await b.estado() == "cerrado"
        await b.permitir()


async def test_falla_en_semiabierto_vuelve_a_abrir_30_s(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (_, redis, reloj, _f):
        c = Cortacircuitos("pasarela", redis, reloj)
        for _ in range(5):
            await c.falla()
        reloj.fijar_desfase_local(31)
        await c.permitir()
        await c.falla()
        assert await c.estado() == "abierto"
        assert await _rechaza(c) == 30
        reloj.fijar_desfase_local(61)
        await c.permitir()
        assert await c.estado() == "semiabierto"


async def test_llamada_de_prueba_que_nunca_informa_libera_su_turno(
    url_bd: str, url_redis: str
) -> None:
    async with recursos(url_bd, url_redis) as (_, redis, reloj, _f):
        c = Cortacircuitos("pasarela", redis, reloj)
        for _ in range(5):
            await c.falla()
        reloj.fijar_desfase_local(30)
        await c.permitir()  # la prueba "muere" sin llamar exito ni falla
        reloj.fijar_desfase_local(59)
        await _rechaza(c)
        reloj.fijar_desfase_local(60)
        await c.permitir()


async def test_exito_tardio_estando_abierto_no_cierra(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (_, redis, reloj, _f):
        c = Cortacircuitos("pasarela", redis, reloj)
        for _ in range(5):
            await c.falla()
        await c.exito()
        assert await c.estado() == "abierto"


async def test_sin_redis_se_considera_cerrado() -> None:
    from redis.asyncio import Redis

    caido: Redis = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)
    c = Cortacircuitos("pasarela", caido, Reloj(con_desfase=False))
    for _ in range(10):
        await c.falla()
    await c.permitir()
    await c.exito()
    assert await c.estado() == "cerrado"
    await caido.aclose()
