"""Bandeja de salida (E03 §7.2) contra PostgreSQL y Redis reales."""

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.plataforma import outbox
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.fallas import CLAVE_FALLAS
from kuntur.plataforma.outbox import Despachador, Evento, RegistroSuscriptores

from .apoyo import conexiones, recursos

AQUI = Path(__file__).resolve().parent


async def _estado(bd: BaseDatos, evento_id: object) -> tuple[int, str | None, object]:
    async with bd.transaccion() as s:
        fila = (
            await s.execute(
                text(
                    "SELECT intentos, ultimo_error, procesado_en FROM outbox_evento WHERE id = :i"
                ),
                {"i": evento_id},
            )
        ).one()
    return fila.intentos, fila.ultimo_error, fila.procesado_en


async def test_publicar_es_parte_de_la_transaccion(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, _f):
        with pytest.raises(RuntimeError):
            async with bd.transaccion() as s:
                await outbox.publicar(s, "compra.completada", "c-1", {"a": 1}, ahora=reloj.ahora())
                raise RuntimeError("se revierte el cambio de estado")
        async with bd.transaccion() as s:
            assert await outbox.resumen(s) == {"pendientes": 0, "con_error": 0}


async def test_tipo_fuera_de_E02_se_rechaza(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, _f):
        with pytest.raises(ValueError, match="E02"):
            async with bd.transaccion() as s:
                await outbox.publicar(s, "compra.pagada", "c-1", {}, ahora=reloj.ahora())
        with pytest.raises(ValueError, match="E02"):
            RegistroSuscriptores().suscribir("compra.pagada", _nada)


async def _nada(_: AsyncSession, __: Evento) -> None:
    return None


async def test_entrega_a_todos_los_suscriptores_y_marca(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        recibidos: list[tuple[str, str, dict[str, object]]] = []
        registro = RegistroSuscriptores()

        async def uno(s: AsyncSession, e: Evento) -> None:
            recibidos.append(("uno", e.agregado_id, dict(e.datos)))

        async def dos(s: AsyncSession, e: Evento) -> None:
            recibidos.append(("dos", e.agregado_id, dict(e.datos)))

        registro.suscribir("compra.completada", uno)
        registro.suscribir("compra.completada", dos)
        async with bd.transaccion() as s:
            evento_id = await outbox.publicar(
                s, "compra.completada", "c-9", {"compra_id": "c-9"}, ahora=reloj.ahora()
            )
            # Un evento sin suscriptores igual se marca.
            otro = await outbox.publicar(s, "preventa.agotada", "p-1", {}, ahora=reloj.ahora())
        assert await Despachador(bd, reloj, fallas, registro).ciclo() is False
        assert sorted(recibidos) == [
            ("dos", "c-9", {"compra_id": "c-9"}),
            ("uno", "c-9", {"compra_id": "c-9"}),
        ]
        for i in (evento_id, otro):
            intentos, error, procesado = await _estado(bd, i)
            assert (intentos, error) == (0, None) and procesado is not None
        # Volver a despachar no entrega de nuevo lo ya marcado.
        await Despachador(bd, reloj, fallas, registro).ciclo()
        assert len(recibidos) == 2


async def test_suscriptor_que_falla_se_reintenta_con_espera(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        registro = RegistroSuscriptores()
        llamadas: list[int] = []

        async def fragil(s: AsyncSession, e: Evento) -> None:
            # Lo escrito por un suscriptor que falla se revierte junto con el resto.
            await s.execute(text("SELECT 1"))
            llamadas.append(e.intentos)
            if len(llamadas) < 3:
                raise RuntimeError("fallo con dato ana@x.pe")

        registro.suscribir("entrada.emitida", fragil)
        despachador = Despachador(bd, reloj, fallas, registro)
        async with bd.transaccion() as s:
            evento_id = await outbox.publicar(s, "entrada.emitida", "e-1", {}, ahora=reloj.ahora())

        await despachador.ciclo()
        intentos, error, procesado = await _estado(bd, evento_id)
        assert intentos == 1 and procesado is None
        assert error is not None and error.startswith("RuntimeError") and "ana@x.pe" not in error

        # Espera de 2 s: antes no se reintenta.
        reloj.fijar_desfase_local(1)
        await despachador.ciclo()
        assert len(llamadas) == 1
        reloj.fijar_desfase_local(3)
        await despachador.ciclo()
        assert len(llamadas) == 2
        # Segunda falla: 4 s mas.
        reloj.fijar_desfase_local(6)
        await despachador.ciclo()
        assert len(llamadas) == 2
        reloj.fijar_desfase_local(8)
        await despachador.ciclo()
        assert llamadas == [0, 1, 2]
        intentos, _, procesado = await _estado(bd, evento_id)
        assert intentos == 2 and procesado is not None


async def test_tras_10_intentos_queda_con_error(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        registro = RegistroSuscriptores()

        async def siempre_falla(s: AsyncSession, e: Evento) -> None:
            raise ValueError("roto")

        registro.suscribir("reclamo.registrado", siempre_falla)
        despachador = Despachador(bd, reloj, fallas, registro)
        async with bd.transaccion() as s:
            evento_id = await outbox.publicar(s, "reclamo.registrado", "r", {}, ahora=reloj.ahora())
        esperas = []
        for n in range(1, 13):
            await despachador.ciclo()
            async with bd.transaccion() as s:
                disponible = (
                    await s.execute(
                        text("SELECT disponible_en FROM outbox_evento WHERE id = :i"),
                        {"i": evento_id},
                    )
                ).scalar_one()
            esperas.append(round((disponible - reloj.ahora()).total_seconds()))
            # Salta justo hasta que vuelve a estar disponible.
            reloj.fijar_desfase_local(reloj.desfase_seg + max(esperas[-1], 0) + 1)
            del n
        intentos, error, procesado = await _estado(bd, evento_id)
        assert intentos == 10 and procesado is None and error == "ValueError: roto"
        assert esperas[:9] == [2, 4, 8, 16, 32, 64, 128, 256, 300]
        async with bd.transaccion() as s:
            assert await outbox.resumen(s) == {"pendientes": 1, "con_error": 1}


async def test_cinco_mil_eventos_en_menos_de_60_s(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        registro = RegistroSuscriptores()
        vistos: set[str] = set()

        async def anotar(s: AsyncSession, e: Evento) -> None:
            vistos.add(e.agregado_id)

        registro.suscribir("entrada.emitida", anotar)
        async with bd.transaccion() as s:
            await s.execute(
                text(
                    "INSERT INTO outbox_evento "
                    "(id, tipo, agregado_id, datos, creado_en, disponible_en) "
                    "SELECT gen_random_uuid(), 'entrada.emitida', g::text, '{}', :a, :a "
                    "FROM generate_series(1, 5000) g"
                ),
                {"a": reloj.ahora()},
            )
        despachador = Despachador(bd, reloj, fallas, registro)
        inicio = time.perf_counter()
        lotes = 1
        # Como el trabajo despachar_outbox: lote lleno -> el siguiente sin esperar.
        while await despachador.ciclo():
            lotes += 1
        duracion = time.perf_counter() - inicio
        assert len(vistos) == 5000
        assert lotes == 51  # 50 llenos y uno vacio
        assert duracion < 60, f"tardo {duracion:.1f} s"
        async with bd.transaccion() as s:
            assert await outbox.resumen(s) == {"pendientes": 0, "con_error": 0}


async def test_dos_despachadores_no_entregan_el_mismo_evento_a_la_vez(
    url_bd: str, url_redis: str
) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        registro = RegistroSuscriptores()
        conteo: dict[str, int] = {}

        async def lento(s: AsyncSession, e: Evento) -> None:
            conteo[e.agregado_id] = conteo.get(e.agregado_id, 0) + 1
            await asyncio.sleep(0.01)

        registro.suscribir("entrada.emitida", lento)
        async with bd.transaccion() as s:
            for i in range(200):
                await outbox.publicar(s, "entrada.emitida", str(i), {}, ahora=reloj.ahora())
        a = Despachador(bd, reloj, fallas, registro)
        b = Despachador(bd, reloj, fallas, registro)
        await asyncio.gather(a.ciclo(), b.ciclo(), a.ciclo(), b.ciclo())
        while await a.ciclo():
            pass
        assert len(conteo) == 200
        assert set(conteo.values()) == {1}


def test_un_evento_se_entrega_aunque_el_worker_muera_a_mitad(url_bd: str, url_redis: str) -> None:
    """Al menos una vez: el proceso muere tras ejecutar los suscriptores y antes de marcar."""

    async def preparar() -> str:
        async with recursos(url_bd, url_redis) as (bd, redis, reloj, _):
            await redis.hset(CLAVE_FALLAS, "outbox_antes_de_marcar", "matar:una_vez")
            async with bd.transaccion() as s:
                evento_id = await outbox.publicar(
                    s, "compra.completada", "c-77", {}, ahora=reloj.ahora()
                )
            return str(evento_id)

    evento_id = asyncio.run(preparar())
    entorno = {**os.environ, "T003_BD": url_bd, "T003_REDIS": url_redis}
    comando = [sys.executable, str(AQUI / "worker_que_entrega.py")]
    primero = subprocess.run(comando, env=entorno, check=False, timeout=60)  # noqa: S603
    assert primero.returncode == 1, "el punto de falla debia matar el proceso"
    segundo = subprocess.run(comando, env=entorno, check=False, timeout=60)  # noqa: S603
    assert segundo.returncode == 0

    async def comprobar() -> None:
        async with conexiones(url_bd, url_redis) as (bd, redis):
            lista = await redis.lrange("t003:entregas", 0, -1)
            entregas = [x.decode() if isinstance(x, bytes) else x for x in lista]
            # El suscriptor (efecto externo, fuera de la transaccion) vio el evento dos veces:
            # por eso los suscriptores deben ser idempotentes.
            assert entregas == [evento_id, evento_id]
            _, _, procesado = await _estado(bd, evento_id)
            assert procesado is not None

    asyncio.run(comprobar())
