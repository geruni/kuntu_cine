"""Observabilidad (T-052, E11 §6): muestreo, atributos sin datos personales, registros filtrados
antes de exportarse y metricas con sus nombres y etiquetas exactos."""

import logging
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
import structlog
from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import HistogramDataPoint, InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import Decision
from opentelemetry.trace import SpanContext, TraceFlags

from kuntur.plataforma import metricas, registros, telemetria
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.principal import crear_app

# --- muestreo (E11 §6.1) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ruta", "es_compra"),
    [
        ("/api/v1/compras", True),
        ("/api/v1/compras/7f3a/pagos", True),
        ("/api/v1/apartados", False),  # al 10 % (T-053, duda 394)
        ("/api/v1/apartados/9c1", False),
        ("/api/v1/webhooks/pasarela/simulada", True),
        ("/api/v1/compras?x=1", True),
        ("/api/v1/yo/compras", False),
        ("/api/v1/funciones", False),
        ("/api/v1/salud/vivo", False),
        ("/api/v1/admin/webhooks", False),
        ("", False),
    ],
)
def test_ruta_de_compra(ruta: str, es_compra: bool) -> None:
    assert telemetria.es_ruta_de_compra(ruta) is es_compra


def _decision(muestreo: telemetria.MuestreoKuntur, trace_id: int, nombre: str, **attrs: Any) -> Any:
    return muestreo.should_sample(None, trace_id, nombre, None, attrs or None).decision


SI = 1  # el 10 % de abajo del espacio de ids (TraceIdRatioBased mira los 64 bits bajos)
NO = 2**63


def test_una_compra_se_muestrea_siempre_y_el_resto_al_diez_por_ciento() -> None:
    m = telemetria.MuestreoKuntur()
    compra = {"http.target": "/api/v1/compras/abc/pagos"}
    assert _decision(m, NO, "POST", **compra) == Decision.RECORD_AND_SAMPLE
    # Un apartado aun no es una compra: va al 10 % como el resto (T-053, duda 394).
    assert _decision(m, NO, "POST", **{"url.path": "/api/v1/apartados"}) == Decision.DROP
    assert _decision(m, SI, "POST", **{"url.path": "/api/v1/apartados"}) == (
        Decision.RECORD_AND_SAMPLE
    )
    assert _decision(m, NO, "POST", **{"http.url": "http://x/api/v1/webhooks/p"}) == (
        Decision.RECORD_AND_SAMPLE
    )
    otra = {"http.target": "/api/v1/funciones"}
    assert _decision(m, NO, "GET", **otra) == Decision.DROP
    assert _decision(m, SI, "GET", **otra) == Decision.RECORD_AND_SAMPLE


def test_en_el_worker_solo_fila_tick_nace_como_raiz() -> None:
    m = telemetria.MuestreoKuntur(otras_raices=0.0)
    assert _decision(m, SI, "SELECT") == Decision.DROP
    assert _decision(m, SI, "fila.tick") == Decision.RECORD_AND_SAMPLE
    assert _decision(m, NO, "fila.tick") == Decision.DROP


def test_un_tramo_hijo_hereda_la_decision_del_padre() -> None:
    m = telemetria.MuestreoKuntur(otras_raices=0.0)
    for banderas, esperada in ((TraceFlags.SAMPLED, Decision.RECORD_AND_SAMPLE),
                               (TraceFlags.DEFAULT, Decision.DROP)):  # fmt: skip
        padre = SpanContext(NO, 5, is_remote=True, trace_flags=TraceFlags(banderas))
        contexto = trace.set_span_in_context(trace.NonRecordingSpan(padre))
        assert m.should_sample(contexto, NO, "SELECT", None, None).decision == esperada


def test_el_muestreo_no_pierde_los_atributos_del_span() -> None:
    """El SDK toma los atributos de inicio del resultado del muestreo: si el muestreador no los
    devuelve, ningun span sale con atributos (se perdio la ruta y el SQL en la primera version)."""
    proveedor = TracerProvider(sampler=telemetria.MuestreoKuntur())
    destino = InMemorySpanExporter()
    proveedor.add_span_processor(SimpleSpanProcessor(destino))
    tracer = proveedor.get_tracer("t")
    with (
        tracer.start_as_current_span("compra", attributes={"http.target": "/api/v1/compras"}),
        tracer.start_as_current_span("hijo", attributes={"db.system": "postgresql"}),
    ):
        pass
    atributos = {x.name: dict(x.attributes or {}) for x in destino.get_finished_spans()}
    assert atributos == {
        "compra": {"http.target": "/api/v1/compras"},
        "hijo": {"db.system": "postgresql"},
    }


# --- atributos sin datos personales (E10 §7.3) -------------------------------------------------


@pytest.fixture
def exportado() -> Iterator[tuple[TracerProvider, InMemorySpanExporter]]:
    destino = InMemorySpanExporter()
    proveedor = TracerProvider()
    proveedor.add_span_processor(SimpleSpanProcessor(telemetria.ExportadorSeguro(destino)))
    yield proveedor, destino
    destino.clear()


def test_el_exportador_deja_pasar_solo_atributos_permitidos(
    exportado: tuple[TracerProvider, InMemorySpanExporter],
) -> None:
    proveedor, destino = exportado
    with proveedor.get_tracer("t").start_as_current_span(
        "POST /api/v1/compras/{compra_id}/pagos"
    ) as s:
        s.set_attribute("http.method", "POST")
        s.set_attribute("http.route", "/api/v1/compras/{compra_id}/pagos")
        s.set_attribute("http.status_code", 200)
        s.set_attribute("http.url", "https://x/api/v1/yo?correo=ana@correo.pe&token=abc#frag")
        s.set_attribute("http.user_agent", "Mozilla/5.0")
        s.set_attribute("http.client_ip", "190.1.2.3")
        s.set_attribute("net.sock.peer.addr", "190.1.2.3")
        s.set_attribute("http.request.header.cookie", "kc_sesion=secreta")
        s.set_attribute("db.statement", "SELECT * FROM cuenta WHERE correo = 'ana@correo.pe'")
        s.set_attribute("nombre", "Ana Quispe")
        s.set_attribute("compra_id", "7f3a0000-0000-4000-8000-000000000000")
        s.record_exception(RuntimeError("documento 12345678 de ana@correo.pe"))
    (span,) = destino.get_finished_spans()
    atributos = dict(span.attributes or {})
    assert atributos["http.url"] == "https://x/api/v1/yo"  # sin consulta ni fragmento
    assert atributos["http.route"] == "/api/v1/compras/{compra_id}/pagos"
    assert str(atributos["compra_id"]).startswith(
        "7f3a"
    )  # un identificador sin significado se permite
    for prohibido in ("http.user_agent", "http.client_ip", "net.sock.peer.addr",
                      "http.request.header.cookie", "nombre"):  # fmt: skip
        assert prohibido not in atributos
    # La red de seguridad de los registros tambien corre sobre lo que si se exporta.
    assert "ana@correo.pe" not in str(atributos)
    assert registros.RETIRADO in str(atributos["db.statement"])
    # El evento de excepcion conserva el tipo, no el mensaje ni la pila.
    (evento,) = span.events
    assert dict(evento.attributes or {}) == {"exception.type": "RuntimeError"}


def test_un_tramo_a_mano_no_lleva_correos_ni_nombres(
    exportado: tuple[TracerProvider, InMemorySpanExporter], monkeypatch: pytest.MonkeyPatch
) -> None:
    proveedor, destino = exportado
    monkeypatch.setattr(trace, "get_tracer", lambda *_a, **_k: proveedor.get_tracer("t"))
    with telemetria.tramo(
        "compra.pagar", medio="tarjeta", correo="ana@correo.pe", nombre="Ana", cuerpo={"a": 1},
        compra_id="c-1",
    ):  # fmt: skip
        pass
    (span,) = destino.get_finished_spans()
    assert dict(span.attributes or {}) == {"medio": "tarjeta", "compra_id": "c-1"}


def test_el_worker_continua_la_traza_del_evento(
    exportado: tuple[TracerProvider, InMemorySpanExporter], monkeypatch: pytest.MonkeyPatch
) -> None:
    proveedor, destino = exportado
    monkeypatch.setattr(trace, "get_tracer", lambda *_a, **_k: proveedor.get_tracer("t"))
    traza = "0af7651916cd43dd8448eb211c80319c"
    with telemetria.continuar_traza(traza, "outbox.despachar", "compra.completada", tipo="x"):
        pass
    (span,) = destino.get_finished_spans()
    assert format(span.context.trace_id, "032x") == traza
    assert span.context.trace_flags.sampled  # un evento de compra se guarda siempre (E11 §6.1)


def test_sin_traza_valida_el_tramo_abre_una_propia(
    exportado: tuple[TracerProvider, InMemorySpanExporter], monkeypatch: pytest.MonkeyPatch
) -> None:
    proveedor, destino = exportado
    monkeypatch.setattr(trace, "get_tracer", lambda *_a, **_k: proveedor.get_tracer("t"))
    for invalida in (None, "", "no-es-hexadecimal", "0" * 32):
        with telemetria.continuar_traza(invalida, "outbox.despachar", "compra.completada"):
            pass
    assert len(destino.get_finished_spans()) == 4


def test_los_eventos_que_no_son_de_compra_siguen_el_diez_por_ciento() -> None:
    assert telemetria.traza_muestreada(SI, "cuenta.eliminada")
    assert not telemetria.traza_muestreada(NO, "cuenta.eliminada")
    assert telemetria.traza_muestreada(NO, "compra.cobrada")
    assert telemetria.traza_muestreada(NO, "reembolso.completado")
    # Como /apartados*, que lo publica: al 10 % (duda 394).
    assert not telemetria.traza_muestreada(NO, "apartado.creado")
    assert telemetria.traza_muestreada(SI, "apartado.creado")


# --- registros por OTLP: el filtro corre antes de exportar (E10 §7.3) ---------------------------


class Emisor:
    def __init__(self) -> None:
        self.registros: list[Any] = []

    def emit(self, registro: Any) -> None:
        self.registros.append(registro)


@pytest.fixture
def exportados() -> Iterator[Emisor]:
    registros.configurar(proceso="prueba", entorno="prueba")
    emisor = Emisor()
    # INFO para probar el filtro con cualquier registro; por omision solo sale WARNING o mas.
    manejador = registros.exportar_por_otlp(emisor, nivel=logging.INFO)
    yield emisor
    logging.getLogger().removeHandler(manejador)


def test_por_omision_solo_se_exporta_warning_o_mas() -> None:
    """Duda 388 (T-053): un registro por peticion por OTLP casi duplicaba la CPU de la peticion."""
    registros.configurar(proceso="prueba", entorno="prueba")
    emisor = Emisor()
    manejador = registros.exportar_por_otlp(emisor)
    try:
        log = structlog.get_logger("kuntur.prueba")
        log.info("peticion", estado=200)
        log.warning("cache_sesion_no_disponible")
        assert [r.body for r in emisor.registros] == ["cache_sesion_no_disponible"]
    finally:
        logging.getLogger().removeHandler(manejador)


def test_lo_que_se_exporta_ya_paso_por_el_filtro_de_privacidad(exportados: Emisor) -> None:
    log = structlog.get_logger("kuntur.prueba")
    log.info(
        "pago_recibido",
        correo="ana@correo.pe",
        nombre="Ana Quispe",
        cookie="kc_sesion=abc",
        cuerpo={"dni": "12345678"},
        cuenta_id="c-1",
        estado=200,
        detalle="titular ana@correo.pe con 12345678",
        traza_id="0af7651916cd43dd8448eb211c80319c",
    )
    (registro,) = [r for r in exportados.registros if r.body == "pago_recibido"]
    todo = f"{registro.body} {registro.attributes}"
    for secreto in ("ana@correo.pe", "Ana Quispe", "kc_sesion", "12345678"):
        assert secreto not in todo
    assert registro.attributes["cuenta_id"] == "c-1"  # lo permitido sigue ahi
    assert registro.attributes["trace_id"] == "0af7651916cd43dd8448eb211c80319c"
    assert registro.trace_id == int("0af7651916cd43dd8448eb211c80319c", 16)
    assert "correo" not in registro.attributes
    assert "nombre" not in registro.attributes


def test_un_registro_de_un_error_con_datos_tambien_sale_limpio(exportados: Emisor) -> None:
    try:
        raise ValueError("el documento 87654321 de luis@correo.pe no existe")
    except ValueError:
        logging.getLogger("kuntur.prueba").exception("fallo")
    (registro,) = [r for r in exportados.registros if r.body == "fallo"]
    todo = f"{registro.body} {registro.attributes}"
    assert "luis@correo.pe" not in todo
    assert "87654321" not in todo


def test_los_registros_del_propio_otel_no_se_reexportan(exportados: Emisor) -> None:
    logging.getLogger("opentelemetry.exporter").warning("no pude exportar")
    assert not [r for r in exportados.registros if r.body == "no pude exportar"]


# --- metricas (E11 §6.2) -------------------------------------------------------------------

# Los 28 nombres de la tabla de E11 §6.2, copiados de ahi y no de metricas.py.
NOMBRES_E11 = {
    "kc_http_peticiones_total", "kc_http_duracion_seg", "kc_apartar_total", "kc_apartados_activos",
    "kc_compras_total", "kc_compra_duracion_seg", "kc_pagos_total", "kc_pasarela_duracion_seg",
    "kc_cortacircuitos_estado", "kc_reembolsos_total", "kc_conciliacion_diferencias_total",
    "kc_compras_atascadas", "kc_fila_en_espera", "kc_fila_activos", "kc_fila_admitidos_total",
    "kc_vivo_conexiones", "kc_vivo_mensajes_total", "kc_vivo_resincronizaciones_total",
    "kc_outbox_pendientes", "kc_outbox_retraso_seg", "kc_validaciones_total",
    "kc_validacion_duracion_seg", "kc_avisos_firma_invalida_total", "kc_bloqueos_total",
    "kc_accesos_denegados_total", "kc_bd_conexiones_en_uso", "kc_trabajo_duracion_seg",
    "kc_trabajo_errores_total",
}  # fmt: skip
ETIQUETAS_E11 = {
    "kc_http_peticiones_total": {"ruta", "metodo", "estado"},
    "kc_http_duracion_seg": {"ruta", "metodo"},
    "kc_apartar_total": {"resultado"},
    "kc_compras_total": {"estado", "canal", "origen"},
    "kc_compra_duracion_seg": {"tramo"},
    "kc_pagos_total": {"resultado", "medio", "resuelto_por"},
    "kc_pasarela_duracion_seg": {"operacion"},
    "kc_cortacircuitos_estado": {"nombre"},
    "kc_reembolsos_total": {"estado", "motivo"},
    "kc_conciliacion_diferencias_total": {"tipo"},
    "kc_compras_atascadas": {"estado"},
    "kc_fila_en_espera": {"ambito"},
    "kc_fila_activos": {"ambito"},
    "kc_fila_admitidos_total": {"ambito"},
    "kc_vivo_conexiones": {"proceso"},
    "kc_vivo_mensajes_total": {"tipo"},
    "kc_vivo_resincronizaciones_total": {"tipo"},
    "kc_validaciones_total": {"modo", "resultado", "conflicto"},
    "kc_avisos_firma_invalida_total": {"tipo"},
    "kc_bloqueos_total": {"tipo"},
    "kc_accesos_denegados_total": {"tipo"},
    "kc_bd_conexiones_en_uso": {"proceso"},
    "kc_trabajo_duracion_seg": {"trabajo"},
    "kc_trabajo_errores_total": {"trabajo"},
}


@pytest.fixture
def lector() -> Iterator[InMemoryMetricReader]:
    lector = InMemoryMetricReader()
    proveedor = MeterProvider(metric_readers=[lector])
    metricas.usar(metricas.Metricas(proveedor.get_meter("prueba")))
    yield lector
    metricas.usar(None)
    proveedor.shutdown()


def _series(lector: InMemoryMetricReader) -> dict[str, list[dict[str, str]]]:
    datos = lector.get_metrics_data()
    salida: dict[str, list[dict[str, str]]] = {}
    for recurso in datos.resource_metrics if datos else []:
        for alcance in recurso.scope_metrics:
            for metrica in alcance.metrics:
                salida[metrica.name] = [
                    {k: str(v) for k, v in (p.attributes or {}).items()}
                    for p in metrica.data.data_points
                ]
    return salida


def _usar_los_28() -> None:
    m = metricas.m()
    m.sembrar_ceros("worker")
    for h, e in ((m.http_duracion, {"ruta": "/x", "metodo": "GET"}),
                 (m.compra_duracion, {"tramo": "pagar"}),
                 (m.pasarela_duracion, {"operacion": "crear_cargo"}),
                 (m.validacion_duracion, {}),
                 (m.trabajo_duracion, {"trabajo": "despachar_outbox"})):  # fmt: skip
        h.record(0.01, e)
    m.fijar("kc_apartados_activos", [(1, {})])
    m.fijar("kc_cortacircuitos_estado", [(0, {"nombre": "pasarela"})])
    m.fijar("kc_compras_atascadas", [(0, {"estado": "cobrada"})])
    m.fijar("kc_fila_en_espera", [(0, {"ambito": "general"})])
    m.fijar("kc_fila_activos", [(0, {"ambito": "general"})])
    m.fijar("kc_outbox_pendientes", [(0, {})])
    m.fijar("kc_outbox_retraso_seg", [(0.0, {})])
    m.fuente("kc_vivo_conexiones", lambda: [(2, {"proceso": "api"})])
    m.fuente("kc_bd_conexiones_en_uso", lambda: [(1, {"proceso": "api"})])


def test_estan_las_28_metricas_de_E11_con_sus_etiquetas_exactas(
    lector: InMemoryMetricReader,
) -> None:
    _usar_los_28()
    series = _series(lector)
    assert set(series) == NOMBRES_E11
    for nombre, esperadas in ETIQUETAS_E11.items():
        for etiquetas in series[nombre]:
            assert set(etiquetas) == esperadas, nombre
    for nombre in ("kc_apartados_activos", "kc_outbox_pendientes", "kc_outbox_retraso_seg",
                   "kc_validacion_duracion_seg"):  # fmt: skip
        assert series[nombre] == [{}]  # "Etiquetas: —"


def test_ninguna_etiqueta_lleva_identificadores(lector: InMemoryMetricReader) -> None:
    _usar_los_28()
    for nombre, lista in _series(lector).items():
        for etiquetas in lista:
            assert not set(etiquetas) & metricas.ETIQUETAS_PROHIBIDAS, nombre


def test_un_medidor_desconocido_se_rechaza(lector: InMemoryMetricReader) -> None:
    with pytest.raises(ValueError, match="E11"):
        metricas.m().fijar("kc_compras_pendientes", [(1, {})])


def test_la_fuente_que_falla_no_tumba_la_exportacion(lector: InMemoryMetricReader) -> None:
    def rota() -> list[tuple[float, dict[str, str]]]:
        raise RuntimeError("redis caido")

    metricas.m().fuente("kc_vivo_conexiones", rota)
    metricas.m().fijar("kc_outbox_pendientes", [(3, {})])
    assert _series(lector)["kc_outbox_pendientes"] == [{}]  # las demas siguen saliendo


def test_la_duracion_propia_de_la_compra_no_cuenta_la_pasarela(
    lector: InMemoryMetricReader,
) -> None:
    import time

    with metricas.medir_compra("pagar"), metricas.medir_pasarela("crear_cargo"):
        time.sleep(0.15)
    datos = lector.get_metrics_data()
    assert datos is not None
    puntos = {
        m.name: m.data.data_points[0]
        for r in datos.resource_metrics
        for a in r.scope_metrics
        for m in a.metrics
    }
    pasarela, compra = puntos["kc_pasarela_duracion_seg"], puntos["kc_compra_duracion_seg"]
    assert isinstance(pasarela, HistogramDataPoint) and isinstance(compra, HistogramDataPoint)
    assert pasarela.sum >= 0.15
    assert compra.sum < 0.1  # E11 §6.4: "sin la pasarela"


# --- la peticion deja sus metricas, con la plantilla de la ruta -------------------------------


@pytest.fixture
async def cliente(lector: InMemoryMetricReader) -> AsyncIterator[httpx.AsyncClient]:
    app = crear_app()

    @app.get("/api/v1/cosas/{cosa_id}")
    async def cosa(cosa_id: str) -> None:
        raise ErrorDeNegocio("NO_ENCONTRADO")

    @app.get("/api/v1/prohibido")
    async def prohibido() -> None:
        raise ErrorDeNegocio("SIN_PERMISO")

    transporte = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        yield c


async def test_la_ruta_es_la_plantilla_y_no_la_ruta_real(
    cliente: httpx.AsyncClient, lector: InMemoryMetricReader
) -> None:
    for identificador in ("a1b2", "c3d4", "e5f6"):
        assert (
            await cliente.get(f"/api/v1/cosas/{identificador}?correo=ana@correo.pe")
        ).status_code == 404
    series = _series(lector)
    peticiones = [e for e in series["kc_http_peticiones_total"] if e["estado"] == "404"]
    assert peticiones == [{"ruta": "/api/v1/cosas/{cosa_id}", "metodo": "GET", "estado": "404"}]
    assert "a1b2" not in str(series) and "ana@correo.pe" not in str(series)
    assert {"ruta": "/api/v1/cosas/{cosa_id}", "metodo": "GET"} in series["kc_http_duracion_seg"]


async def test_un_403_se_cuenta_como_acceso_denegado(
    cliente: httpx.AsyncClient, lector: InMemoryMetricReader
) -> None:
    assert (await cliente.get("/api/v1/prohibido")).status_code == 403
    assert {"tipo": "sin_permiso"} in _series(lector)["kc_accesos_denegados_total"]


def test_en_demo_las_compras_tambien_se_muestrean_al_diez_por_ciento() -> None:
    """T-055: ``compras_siempre=False`` (``KC_ENTORNO=demo``) iguala todo al 10 % (E11 §6.1)."""
    from opentelemetry.sdk.trace.sampling import Decision

    from kuntur.plataforma import telemetria

    atributos = {"url.path": "/api/v1/compras"}
    for siempre, esperado in ((True, 1.0), (False, 0.1)):
        muestreo = telemetria.MuestreoKuntur(compras_siempre=siempre)
        n = 4000
        aceptadas = sum(
            muestreo.should_sample(
                None, (i * 0x9E3779B97F4A7C15) % (1 << 64), "POST", attributes=atributos
            ).decision
            == Decision.RECORD_AND_SAMPLE
            for i in range(n)
        )
        assert abs(aceptadas / n - esperado) < 0.03
