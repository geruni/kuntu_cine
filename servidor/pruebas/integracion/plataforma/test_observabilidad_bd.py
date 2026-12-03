"""Observabilidad (T-052) contra PostgreSQL real: la traza de SQL no lleva valores, el ``worker``
continua la traza del evento y los medidores de la base leen lo que deben."""

from datetime import timedelta
from typing import Any

import pytest
from opentelemetry import trace
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import text

from kuntur.compras import fachada as compras
from kuntur.inventario import fachada as inventario
from kuntur.plataforma import outbox, telemetria
from kuntur.plataforma.outbox import Despachador, Evento, RegistroSuscriptores

from .apoyo import recursos

TRAZA = "0af7651916cd43dd8448eb211c80319c"


@pytest.fixture
def exportados(monkeypatch: pytest.MonkeyPatch) -> Any:
    destino = InMemorySpanExporter()
    proveedor = TracerProvider(sampler=telemetria.MuestreoKuntur())
    proveedor.add_span_processor(SimpleSpanProcessor(telemetria.ExportadorSeguro(destino)))
    monkeypatch.setattr(trace, "get_tracer", lambda *_a, **_k: proveedor.get_tracer("t"))
    monkeypatch.setattr(telemetria, "_configurado", True)
    monkeypatch.setattr(telemetria, "_instrumentado_global", True)
    yield proveedor, destino
    SQLAlchemyInstrumentor().uninstrument()


async def test_el_sql_de_un_span_no_lleva_los_valores(
    exportados: Any, url_bd: str, url_redis: str
) -> None:
    proveedor, destino = exportados
    async with recursos(url_bd, url_redis) as (bd, _, _r, _f):
        telemetria.instrumentar_motor(bd.motor, proveedor)
        # Una peticion de compra (se muestrea siempre): sus consultas cuelgan de ella.
        peticion = {"http.target": "/api/v1/compras"}
        with proveedor.get_tracer("t").start_as_current_span("POST", attributes=peticion):
            async with bd.transaccion() as s:
                await s.execute(
                    text("SELECT CAST(:correo AS text), CAST(:dni AS text)"),
                    {"correo": "ana@correo.pe", "dni": "12345678"},
                )
    sql = [x for x in destino.get_finished_spans() if "db.statement" in (x.attributes or {})]
    assert sql, "SQLAlchemy 2.1 no se instrumento (la instrumentacion declara < 2.1)"
    for span in sql:
        todo = str(dict(span.attributes or {}))
        assert "ana@correo.pe" not in todo
        assert "12345678" not in todo
    # Una consulta de las nuestras se nombra por su operacion: asi la ve Tempo (SELECT, UPDATE...).
    assert any(x.name.split(" ")[0] == "SELECT" for x in sql)


async def test_el_tramo_del_worker_cuelga_de_la_traza_del_evento(
    exportados: Any, url_bd: str, url_redis: str
) -> None:
    _, destino = exportados
    registro = RegistroSuscriptores()
    vistos: list[str | None] = []

    async def suscriptor(_: Any, evento: Evento) -> None:
        vistos.append(evento.traza_id)

    registro.suscribir("compra.completada", suscriptor)
    async with recursos(url_bd, url_redis) as (bd, _, reloj, fallas):
        token = telemetria._traza.set(TRAZA)  # la peticion que publica
        try:
            async with bd.transaccion() as s:
                await outbox.publicar(s, "compra.completada", "c-1", {"a": 1}, ahora=reloj.ahora())
        finally:
            telemetria._traza.reset(token)
        await Despachador(bd, reloj, fallas, registro).ciclo()
    assert vistos == [TRAZA]
    despachos = [x for x in destino.get_finished_spans() if x.name == "outbox.despachar"]
    assert [format(x.context.trace_id, "032x") for x in despachos] == [TRAZA]
    assert dict(despachos[0].attributes or {}) == {"tipo": "compra.completada"}


async def test_medidas_de_la_bandeja_de_salida(url_bd: str, url_redis: str) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, _f):
        ahora = reloj.ahora()
        async with bd.transaccion() as s:
            assert await outbox.medidas(s, ahora) == (0, 0.0)
        async with bd.transaccion() as s:
            await outbox.publicar(
                s, "compra.cobrada", "c-1", {}, ahora=ahora - timedelta(seconds=90)
            )
            await outbox.publicar(
                s, "compra.cobrada", "c-2", {}, ahora=ahora - timedelta(seconds=10)
            )
        async with bd.transaccion() as s:
            pendientes, retraso = await outbox.medidas(s, ahora)
        # El retraso es la edad del evento mas antiguo, medida con el reloj de negocio (:ahora).
        assert pendientes == 2
        assert 89.0 <= retraso <= 91.0


async def test_las_lecturas_de_los_medidores_corren_sobre_una_base_vacia(
    url_bd: str, url_redis: str
) -> None:
    async with recursos(url_bd, url_redis) as (bd, _, reloj, _f):
        ahora = reloj.ahora()
        async with bd.transaccion() as s:
            assert await inventario.contar_apartados_activos(s, ahora) == 0
            assert await compras.medir_atascadas(s, ahora) == {
                "iniciada": 0,
                "cobrada": 0,
                "reembolsando": 0,
            }
