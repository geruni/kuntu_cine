"""Auditoria encadenada contra PostgreSQL real, con los privilegios de E06 §1.6 (T-006)."""

import asyncio
import itertools
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from kuntur.auditoria import fachada as auditoria
from kuntur.auditoria.fachada import Actor
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.reloj import Reloj
from kuntur.worker import ContextoTrabajo, Trabajo, ancla_auditoria, ejecutar_hora_fija

GERENTE = Actor(id=uuid.UUID("0193a000-0000-7000-8000-0000000000aa"), rol="gerencia_comercial")
AHORA = datetime(2030, 5, 10, 15, 0, tzinfo=UTC)


@pytest.fixture
async def bases(url_bd: str, url_bd_app: str) -> AsyncIterator[tuple[BaseDatos, BaseDatos]]:
    """(dueno/superusuario, kuntur_app), con la auditoria vacia."""
    admin, app = BaseDatos(url_bd), BaseDatos(url_bd_app)
    async with admin.transaccion() as s:
        # Solo un superusuario puede saltarse el disparador (session_replication_role).
        await s.execute(text("SET LOCAL session_replication_role = replica"))
        await s.execute(text("TRUNCATE auditoria, auditoria_ancla, ejecucion_trabajo"))
    yield admin, app
    await admin.cerrar()
    await app.cerrar()


async def _registrar_varios(app: BaseDatos, n: int) -> None:
    for i in range(n):
        async with app.transaccion() as s:
            await auditoria.registrar(
                s,
                GERENTE,
                "parametro.modificado",
                "parametro",
                f"p{i}",
                {"antes": i, "despues": i + 1},
                ahora=AHORA + timedelta(seconds=i),
            )


async def _verificar(base: BaseDatos) -> int | None:
    async with base.transaccion() as s:
        return await auditoria.verificar_cadena(s)


async def _como_dueno(admin: BaseDatos, sql: str) -> None:
    """Un usuario dueno de la tabla desactiva el disparador y altera (E06 §10)."""
    async with admin.transaccion() as s:
        await s.execute(text("SET LOCAL ROLE kuntur_migraciones"))
        await s.execute(text("ALTER TABLE auditoria DISABLE TRIGGER auditoria_inmutable"))
        await s.execute(text(sql))
        await s.execute(text("ALTER TABLE auditoria ENABLE TRIGGER auditoria_inmutable"))


async def test_cadena_intacta_y_consecutiva(bases: tuple[BaseDatos, BaseDatos]) -> None:
    _, app = bases
    assert await _verificar(app) is None  # cadena vacia
    await _registrar_varios(app, 5)
    async with app.transaccion() as s:
        filas = (
            await s.execute(text("SELECT seq, hash_anterior, hash FROM auditoria ORDER BY seq"))
        ).all()
    assert [f.seq for f in filas] == [1, 2, 3, 4, 5]
    assert bytes(filas[0].hash_anterior) == bytes(32)
    for anterior, actual in itertools.pairwise(filas):
        assert bytes(actual.hash_anterior) == bytes(anterior.hash)
    assert await _verificar(app) is None


async def test_registros_concurrentes_no_dejan_huecos(bases: tuple[BaseDatos, BaseDatos]) -> None:
    _, app = bases

    async def uno(i: int) -> int:
        async with app.transaccion() as s:
            return await auditoria.registrar(
                s, GERENTE, "sede.modificada", "sede", str(i), {"i": i}, ahora=AHORA
            )

    seqs = await asyncio.gather(*(uno(i) for i in range(30)))
    assert sorted(seqs) == list(range(1, 31))
    assert await _verificar(app) is None


async def test_registro_se_revierte_con_su_transaccion(bases: tuple[BaseDatos, BaseDatos]) -> None:
    _, app = bases
    with pytest.raises(RuntimeError):
        async with app.transaccion() as s:
            await auditoria.registrar(s, GERENTE, "sede.creada", "sede", "x", {}, ahora=AHORA)
            raise RuntimeError
    await _registrar_varios(app, 1)
    async with app.transaccion() as s:
        assert (await s.execute(text("SELECT max(seq) FROM auditoria"))).scalar_one() == 1


@pytest.mark.parametrize(
    "sentencia",
    [
        "UPDATE auditoria SET datos = '{}' WHERE seq = 1",
        "DELETE FROM auditoria WHERE seq = 1",
        "TRUNCATE auditoria",
        "UPDATE auditoria_ancla SET publicada_en = NULL",
        "DELETE FROM auditoria_ancla",
    ],
)
async def test_kuntur_app_no_puede_alterar_la_auditoria(
    bases: tuple[BaseDatos, BaseDatos], sentencia: str
) -> None:
    _, app = bases
    await _registrar_varios(app, 1)
    with pytest.raises(DBAPIError, match=r"permission denied|inmutable"):
        async with app.transaccion() as s:
            await s.execute(text(sentencia))


@pytest.mark.parametrize(
    "sentencia",
    ["UPDATE auditoria SET datos = '{}'", "DELETE FROM auditoria", "TRUNCATE auditoria"],
)
async def test_el_disparador_frena_incluso_al_dueno(
    bases: tuple[BaseDatos, BaseDatos], sentencia: str
) -> None:
    admin, app = bases
    await _registrar_varios(app, 1)
    with pytest.raises(DBAPIError, match="inmutable"):
        async with admin.transaccion() as s:
            await s.execute(text("SET LOCAL ROLE kuntur_migraciones"))
            await s.execute(text(sentencia))


async def test_alterar_un_registro_falla_en_el_seq_correcto(
    bases: tuple[BaseDatos, BaseDatos],
) -> None:
    admin, app = bases
    await _registrar_varios(app, 6)
    await _como_dueno(
        admin, """UPDATE auditoria SET datos = '{"antes": 2, "despues": 99}' WHERE seq = 3"""
    )
    assert await _verificar(app) == 3


async def test_reescribir_hash_de_un_registro_falla_en_el_siguiente(
    bases: tuple[BaseDatos, BaseDatos],
) -> None:
    admin, app = bases
    await _registrar_varios(app, 6)
    # Quien altera seq 4 y recalcula su hash con cuidado rompe igual el enlace con seq 5.
    await _como_dueno(admin, "UPDATE auditoria SET hash = sha256(hash) WHERE seq = 4")
    assert await _verificar(app) == 4


async def test_borrar_en_medio_y_borrar_el_final(bases: tuple[BaseDatos, BaseDatos]) -> None:
    admin, app = bases
    await _registrar_varios(app, 6)
    async with app.transaccion() as s:
        assert await auditoria.anclar_dia(s, date(2030, 5, 10)) is True
        assert await auditoria.anclar_dia(s, date(2030, 5, 10)) is False  # idempotente
    # Borrar el final: sin el ancla seria indetectable (la cadena restante cuadra).
    await _como_dueno(admin, "DELETE FROM auditoria WHERE seq >= 5")
    assert await _verificar(app) == 5
    await _como_dueno(admin, "DELETE FROM auditoria WHERE seq = 2")
    assert await _verificar(app) == 2


async def test_trabajo_ancla_auditoria_cierra_el_dia_anterior_en_lima(
    bases: tuple[BaseDatos, BaseDatos], url_redis: str
) -> None:
    from redis.asyncio import Redis

    from kuntur.plataforma.fallas import PuntosDeFalla
    from kuntur.worker import HORA_ANCLA

    _, app = bases
    await _registrar_varios(app, 3)
    redis: Redis = Redis.from_url(url_redis)
    reloj = Reloj(con_desfase=True)
    objetivo = datetime.fromisoformat("2030-05-11T00:10:00-05:00")
    reloj.fijar_desfase_local(int((objetivo - datetime.now(UTC)).total_seconds()))
    ctx = ContextoTrabajo(bd=app, reloj=reloj, fallas=PuntosDeFalla(habilitado=False), redis=redis)
    trabajo = Trabajo("ancla_auditoria", ancla_auditoria, programacion=HORA_ANCLA)
    assert await ejecutar_hora_fija(trabajo, ctx) is True
    assert await ejecutar_hora_fija(trabajo, ctx) is False
    async with app.transaccion() as s:
        anclas = (await s.execute(text("SELECT fecha, seq_hasta FROM auditoria_ancla"))).all()
    assert [(a.fecha, a.seq_hasta) for a in anclas] == [(date(2030, 5, 10), 3)]
    assert HORA_ANCLA.hora == time(0, 5)
    await redis.aclose()
