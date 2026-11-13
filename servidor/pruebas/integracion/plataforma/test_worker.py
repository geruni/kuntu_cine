"""Armazon del worker: trabajos de hora fija y errores aislados (E02 §9, E03 §9)."""

import asyncio
from datetime import UTC, datetime, time

from sqlalchemy import text

from kuntur.worker import ContextoTrabajo, Diaria, Trabajo, correr, ejecutar_hora_fija

from .apoyo import recursos


def _desfase_hasta(objetivo: datetime) -> int:
    return int((objetivo - datetime.now(UTC)).total_seconds())


async def test_trabajo_diario_atrasado_corre_al_arrancar_una_sola_vez(
    url_bd: str, url_redis: str
) -> None:
    async with recursos(url_bd, url_redis) as (bd, redis, reloj, fallas):
        corridas: list[datetime] = []

        async def ancla(ctx: ContextoTrabajo) -> None:
            corridas.append(ctx.reloj.ahora())

        trabajo = Trabajo("ancla_auditoria", ancla, programacion=Diaria(time(0, 5)))
        ctx = ContextoTrabajo(bd=bd, reloj=reloj, fallas=fallas, redis=redis)

        # Ultima ejecucion: el dia 10 a las 00:05. El worker estuvo detenido dos dias y arranca
        # el 12 a las 10:00 (hora de Lima): se perdieron dos horas programadas.
        async with bd.transaccion() as s:
            await s.execute(
                text(
                    "INSERT INTO ejecucion_trabajo VALUES "
                    "('ancla_auditoria', '2030-01-10T00:05:00-05:00', 'ok', :a)"
                ),
                {"a": reloj.ahora()},
            )
        reloj.fijar_desfase_local(
            _desfase_hasta(datetime.fromisoformat("2030-01-12T10:00:00-05:00"))
        )

        assert await ejecutar_hora_fija(trabajo, ctx) is True
        assert await ejecutar_hora_fija(trabajo, ctx) is False
        assert await ejecutar_hora_fija(trabajo, ctx) is False
        assert len(corridas) == 1
        async with bd.transaccion() as s:
            fila = (await s.execute(text("SELECT * FROM ejecucion_trabajo"))).one()
        assert fila.ultima_ejecucion_en == datetime.fromisoformat("2030-01-12T00:05:00-05:00")
        assert fila.ultimo_resultado == "ok"

        # Al dia siguiente, pasada la hora, vuelve a correr una vez.
        reloj.fijar_desfase_local(
            _desfase_hasta(datetime.fromisoformat("2030-01-13T00:06:00-05:00"))
        )
        assert await ejecutar_hora_fija(trabajo, ctx) is True
        assert await ejecutar_hora_fija(trabajo, ctx) is False
        assert len(corridas) == 2


async def test_sin_registro_previo_corre_y_un_error_se_reintenta(
    url_bd: str, url_redis: str
) -> None:
    async with recursos(url_bd, url_redis) as (bd, redis, reloj, fallas):
        intentos: list[int] = []

        async def conciliacion(ctx: ContextoTrabajo) -> None:
            intentos.append(1)
            if len(intentos) == 2:
                raise RuntimeError("la pasarela no respondio")

        trabajo = Trabajo("conciliacion_diaria", conciliacion, programacion=Diaria(time(3, 0)))
        ctx = ContextoTrabajo(bd=bd, reloj=reloj, fallas=fallas, redis=redis)
        reloj.fijar_desfase_local(
            _desfase_hasta(datetime.fromisoformat("2030-03-01T04:00:00-05:00"))
        )
        assert await ejecutar_hora_fija(trabajo, ctx) is True  # sin fila: corre
        reloj.fijar_desfase_local(
            _desfase_hasta(datetime.fromisoformat("2030-03-02T04:00:00-05:00"))
        )
        assert await ejecutar_hora_fija(trabajo, ctx) is True  # falla
        async with bd.transaccion() as s:
            fila = (await s.execute(text("SELECT * FROM ejecucion_trabajo"))).one()
        assert fila.ultimo_resultado == "error"
        assert fila.ultima_ejecucion_en == datetime.fromisoformat("2030-03-01T03:00:00-05:00")
        assert await ejecutar_hora_fija(trabajo, ctx) is True  # reintento: ahora sale bien
        async with bd.transaccion() as s:
            fila = (await s.execute(text("SELECT * FROM ejecucion_trabajo"))).one()
        assert fila.ultimo_resultado == "ok"
        assert fila.ultima_ejecucion_en == datetime.fromisoformat("2030-03-02T03:00:00-05:00")
        assert len(intentos) == 3


async def test_un_trabajo_que_falla_no_detiene_a_los_demas(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, redis, reloj, fallas):
        cuentas = {"roto": 0, "sano": 0, "lote": 0}

        async def roto(ctx: ContextoTrabajo) -> None:
            cuentas["roto"] += 1
            raise RuntimeError("siempre falla")

        async def sano(ctx: ContextoTrabajo) -> None:
            cuentas["sano"] += 1

        async def con_lotes(ctx: ContextoTrabajo) -> bool:
            # Devuelve True mientras "quedan" lotes: debe repetirse sin esperar su intervalo.
            cuentas["lote"] += 1
            return cuentas["lote"] < 5

        trabajos = [
            Trabajo("roto", roto, cada_seg=0.05),
            Trabajo("sano", sano, cada_seg=0.05),
            Trabajo("con_lotes", con_lotes, cada_seg=60),
        ]
        ctx = ContextoTrabajo(bd=bd, reloj=reloj, fallas=fallas, redis=redis)
        detener = asyncio.Event()
        tarea = asyncio.create_task(correr(trabajos, ctx, detener))
        await asyncio.sleep(0.5)
        detener.set()
        await asyncio.wait_for(tarea, timeout=5)
        assert cuentas["roto"] >= 3
        assert cuentas["sano"] >= 3
        assert cuentas["lote"] == 5
