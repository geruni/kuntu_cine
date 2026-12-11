"""Trazas, metricas y registros por OTLP, y ``X-Traza-Id`` (E07 §1, E11 §6.1).

Cada peticion tiene un ``trace_id``; ese es el ``traza_id`` que viaja en la cabecera, en el cuerpo
de error (E07 §2) y en cada registro. Con ``KC_OTEL_ENDPOINT`` vacio no se exporta nada y no se
instala ninguna instrumentacion automatica: el proceso arranca como antes de T-052 (sigue habiendo
``traza_id``, porque el proveedor existe).

Con destino:

- **Trazas.** FastAPI, SQLAlchemy, Redis y ``httpx`` se instrumentan solos; los tramos de negocio
  (``compra.pagar``, ``compra.emitir``, ``pasarela.crear_cargo``, ``fila.tick``,
  ``outbox.despachar``) se abren a mano. Muestreo: 100 % de ``/compras*`` y ``/webhooks/*``;
  10 % del resto, ``/apartados*`` incluido (``MuestreoKuntur``, T-053). El ``worker`` continua
  la traza de la peticion que publico un evento (``continuar_traza``).
- **Atributos sin datos personales (E10 §7.3).** Todo span sale por ``ExportadorSeguro``: lista
  de atributos permitidos, URL sin consulta, texto pasado por la misma red de seguridad que los
  registros y eventos de excepcion sin mensaje. Asi lo que ponga una instrumentacion de terceros
  (agente de usuario, IP, texto de una consulta) no sale.
- **Metricas** (``metricas.py``) cada 10 s y **registros** (``registros.ManejadorOtlp``): los
  registros se filtran antes de exportarse, con el mismo procesador que la salida estandar.

El middleware es ASGI puro (no ``BaseHTTPMiddleware``) para no romper las respuestas en flujo (SSE)
y para que incluso un error no previsto salga con ``X-Traza-Id`` y en formato de E07 §2.
"""

import json
import re
import secrets
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.sampling import (
    Decision,
    Sampler,
    SamplingResult,
    TraceIdRatioBased,
)
from opentelemetry.trace import SpanContext, SpanKind, TraceFlags
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kuntur.plataforma import metricas, registros

CABECERA_TRAZA = b"x-traza-id"
EXPORTACION_METRICAS_MS = 10_000  # E11 §6.1: "exportadas por OTLP cada 10 s"
PROPORCION_RESTO = 0.1  # E11 §6.1: el resto de las peticiones, al 10 %

# Atributos que un tramo hecho a mano puede llevar, ademas de los campos comunes de los registros.
registros.permitir("span", ["operacion", "medio", "origen", "canal", "ambito", "intentos"])

_traza: ContextVar[str | None] = ContextVar("kc_traza_id", default=None)
_registro = structlog.get_logger("kuntur.http")
_configurado = False
# False en `demo` (T-055): la cuota gratuita de Grafana Cloud no alcanza para el 100 % de las
# compras; todo se muestrea al 10 % (desviacion de E11 §6.1, decision de la persona a cargo).
_compras_siempre = True
_instrumentado_global = False


def traza_actual() -> str:
    """``traza_id`` de la peticion en curso; fuera de una peticion, uno nuevo."""
    return _traza.get() or secrets.token_hex(16)


# --- muestreo (E11 §6.1) -------------------------------------------------------------------

# Toda peticion a /compras* y /webhooks/*: lo unico que cuenta como "una compra" (E11 §6.1).
# /apartados* va al 10 % (T-053, duda 394): un apartado aun no es una compra, y al 100 % sus
# ≈ 12 tramos subian la CPU de un apartado perdedor de 4,8 a 8,6 ms (4.3 con p99 de 3,2 s). V01 §4
# mide "con observabilidad apagada o con muestreo al 10 %".
_RUTA_DE_COMPRA = re.compile(r"^(?:/api/v\d+)?/(?:compras|webhooks/)")
_ATRIBUTOS_DE_RUTA = ("url.path", "http.target", "http.route", "http.url")


def es_ruta_de_compra(ruta: str) -> bool:
    return _RUTA_DE_COMPRA.match(ruta.split("?", 1)[0]) is not None


def _ruta_del_span(atributos: Mapping[str, Any] | None) -> str:
    for clave in _ATRIBUTOS_DE_RUTA:
        valor = (atributos or {}).get(clave)
        if isinstance(valor, str) and valor:
            # http.url trae el esquema y el host: solo importa el camino.
            return re.sub(r"^[a-z]+://[^/]+", "", valor)
    return ""


# Tramos de negocio que nacen sin peticion (trabajos del worker): se muestrean al 10 %.
_RAICES_DEL_WORKER = frozenset({"fila.tick"})


class MuestreoKuntur(Sampler):
    """Hereda la decision del padre; sin padre, 100 % para una compra y 10 % para lo demas.

    ``proporcion_otras_raices`` es 0 en el ``worker``: sus consultas periodicas (cada trabajo
    consulta la base cada pocos segundos) no son una traza que alguien quiera guardar. Solo los
    tramos de ``_RAICES_DEL_WORKER`` y los que continuan una traza ajena llegan a muestrearse.
    """

    def __init__(
        self,
        proporcion: float = PROPORCION_RESTO,
        otras_raices: float | None = None,
        compras_siempre: bool = True,
    ):
        self._compras_siempre = compras_siempre
        self._ratio = TraceIdRatioBased(proporcion)
        self._otras = TraceIdRatioBased(proporcion if otras_raices is None else otras_raices)

    def should_sample(  # type: ignore[no-untyped-def]  # firma del SDK
        self, parent_context, trace_id, name, kind=None, attributes=None, links=None,
        trace_state=None,
    ) -> SamplingResult:  # fmt: skip
        padre = trace.get_current_span(parent_context).get_span_context()
        if padre.is_valid:
            muestreada = padre.trace_flags.sampled
            return SamplingResult(
                Decision.RECORD_AND_SAMPLE if muestreada else Decision.DROP,
                attributes,  # el SDK toma los atributos del span del resultado del muestreo
                padre.trace_state,
            )
        if self._compras_siempre and es_ruta_de_compra(_ruta_del_span(attributes)):
            return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes)
        delegado = self._ratio if name in _RAICES_DEL_WORKER else self._otras
        return delegado.should_sample(parent_context, trace_id, name, kind, attributes, links)

    def get_description(self) -> str:
        return "MuestreoKuntur"


def traza_muestreada(trace_id: int, tipo_de_evento: str) -> bool:
    """Si el ``worker`` debe guardar la continuacion de la traza que publico ``tipo_de_evento``.

    La bandeja de salida guarda solo el ``traza_id`` (E06 §11), no la decision de muestreo. Los
    eventos que nacen de una compra (``/compras*``, ``/webhooks/*``) se guardan siempre; los demas,
    ``apartado.*`` incluidos (duda 394), con el mismo 10 % por ``trace_id`` que uso la API, de modo
    que coincide.
    """
    if _compras_siempre and tipo_de_evento.split(".", 1)[0] in _EVENTOS_DE_COMPRA:
        return True
    decision = TraceIdRatioBased(PROPORCION_RESTO).should_sample(None, trace_id, "x").decision
    return decision == Decision.RECORD_AND_SAMPLE


_EVENTOS_DE_COMPRA = frozenset(
    {"compra", "reembolso", "entrada", "comprobante", "conciliacion", "oferta"}
)


# --- atributos sin datos personales (E10 §7.3) ---------------------------------------------

_ATRIBUTOS_PERMITIDOS = frozenset(
    {
        "http.method", "http.request.method", "http.route", "http.status_code",
        "http.response.status_code", "http.scheme", "http.flavor", "http.url", "url.full",
        "http.target", "url.path", "url.scheme", "net.peer.name", "net.peer.port",
        "server.address", "server.port", "network.protocol.version",
        "db.system", "db.system.name", "db.name", "db.namespace", "db.operation",
        "db.operation.name", "db.statement", "db.query.text", "db.redis.database_index",
        "db.collection.name", "db.user", "error.type", "otel.status_code",
        "otel.status_description",
    }
)  # fmt: skip
_CON_URL = frozenset({"http.url", "url.full"})
_LARGO_MAX = 500


def _limpiar_atributo(clave: str, valor: Any) -> Any:
    from kuntur.plataforma import registros

    if isinstance(valor, str):
        if clave in _CON_URL:
            valor = valor.split("?", 1)[0].split("#", 1)[0]
        return registros.limpiar_texto(valor)[:_LARGO_MAX]
    return valor


def atributos_permitidos(atributos: Mapping[str, Any] | None) -> dict[str, Any]:
    from kuntur.plataforma import registros

    # Lo de las instrumentaciones, por lista; lo de los tramos a mano, por la de los registros.
    return {
        k: _limpiar_atributo(k, v)
        for k, v in (atributos or {}).items()
        if k in _ATRIBUTOS_PERMITIDOS or registros.campo_permitido("span", k)
    }


def _span_seguro(span: ReadableSpan) -> ReadableSpan:
    # Los eventos de excepcion traen el mensaje y la pila, que pueden llevar datos: solo el tipo.
    eventos = [
        type(e)(
            e.name,
            {k: v for k, v in (e.attributes or {}).items() if k == "exception.type"}
            if e.name == "exception"
            else {},
            e.timestamp,
        )
        for e in span.events
    ]
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=atributos_permitidos(span.attributes),
        events=eventos,
        links=[],  # los enlaces de terceros no se usan aqui y llevarian atributos sin filtrar
        kind=span.kind,
        status=span.status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class ExportadorSeguro(SpanExporter):
    """Envuelve a otro exportador: todo span pasa por la lista de atributos permitidos."""

    def __init__(self, destino: SpanExporter) -> None:
        self._destino = destino

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._destino.export([_span_seguro(s) for s in spans])

    def shutdown(self) -> None:
        self._destino.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return self._destino.force_flush(timeout_millis)


# --- proveedores -------------------------------------------------------------------------


def _recurso(servicio: str) -> Resource:
    import socket

    # Una replica no debe pisar los medidores de la otra: el nombre del contenedor las distingue.
    return Resource.create({"service.name": servicio, "service.instance.id": socket.gethostname()})


def configurar(
    endpoint: str, servicio: str, proceso: str = "api", *, compras_siempre: bool = True
) -> None:
    """Instala los proveedores una vez por proceso. Sin ``endpoint`` no se exporta nada."""
    global _configurado, _compras_siempre
    if _configurado:
        return
    _compras_siempre = compras_siempre
    recurso = _recurso(servicio)
    muestreo = MuestreoKuntur(
        otras_raices=0.0 if proceso == "worker" else None, compras_siempre=compras_siempre
    )
    proveedor = TracerProvider(resource=recurso, sampler=muestreo)
    if endpoint:
        # Importacion diferida: sin destino no hace falta cargar los exportadores.
        from opentelemetry import metrics
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        base = endpoint.rstrip("/")
        proveedor.add_span_processor(
            BatchSpanProcessor(ExportadorSeguro(OTLPSpanExporter(endpoint=f"{base}/v1/traces")))
        )
        lector = PeriodicExportingMetricReader(
            OTLPMetricExporter(endpoint=f"{base}/v1/metrics"),
            export_interval_millis=EXPORTACION_METRICAS_MS,
        )
        metrics.set_meter_provider(MeterProvider(resource=recurso, metric_readers=[lector]))
        _instalar_registros_otlp(base, recurso)
        _instrumentar_librerias()
    trace.set_tracer_provider(proveedor)
    # Los instrumentos de metricas.m() se crean sobre el medidor global: si se pidieron antes de
    # instalar el proveedor son "proxy" y se enlazan solos al instalarlo.
    metricas.m().sembrar_ceros(proceso)
    _configurado = True


def _instalar_registros_otlp(base: str, recurso: Resource) -> None:
    from opentelemetry._logs import set_logger_provider
    from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
    from opentelemetry.sdk._logs import LoggerProvider
    from opentelemetry.sdk._logs.export import BatchLogRecordProcessor

    proveedor = LoggerProvider(resource=recurso)
    proveedor.add_log_record_processor(
        BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{base}/v1/logs"))
    )
    set_logger_provider(proveedor)
    from kuntur.plataforma import registros

    registros.exportar_por_otlp()


def _instrumentar_librerias() -> None:
    """Redis y ``httpx`` son globales (una vez); FastAPI y SQLAlchemy, por app y por motor."""
    global _instrumentado_global
    if _instrumentado_global:
        return
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.instrumentation.redis import RedisInstrumentor

    # sanitize_query: el comando de Redis llega como "GET ?" y no con la llave y el valor.
    RedisInstrumentor().instrument(sanitize_query=True)
    HTTPXClientInstrumentor().instrument()
    _instrumentado_global = True


def instrumentar_app(app: Any) -> None:
    """Instrumentacion automatica de FastAPI (E11 §6.1). Llamar con todos los middleware ya
    agregados: el ultimo agregado es el mas externo y esta debe envolver a la traza propia."""
    if not _configurado or not _instrumentado_global:
        return
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.metrics import NoOpMeterProvider

    # Sus metricas (http.server.*) duplicarian las de kc_http_* con otros nombres y etiquetas.
    FastAPIInstrumentor.instrument_app(
        app,
        meter_provider=NoOpMeterProvider(),
        excluded_urls="/api/v1/salud/.*",
        exclude_spans=["receive", "send"],
    )


def instrumentar_motor(motor: Any, proveedor: TracerProvider | None = None) -> None:
    """Instrumentacion automatica de SQLAlchemy sobre el motor del proceso (``proveedor``: solo
    para pruebas, que usan uno propio con exportador en memoria)."""
    if not _configurado or not _instrumentado_global:
        return
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    # La instrumentacion declara "sqlalchemy < 2.1.0" y se niega a instrumentar con la 2.1.8 que
    # usa el proyecto (no se cambia la version de un paquete existente). Solo engancha los eventos
    # `before/after_cursor_execute`, que 2.1 conserva; una prueba de integracion lo comprueba.
    SQLAlchemyInstrumentor().instrument(
        engine=motor.sync_engine, tracer_provider=proveedor, skip_dep_check=True
    )


# --- tramos de negocio -------------------------------------------------------------------


@contextmanager
def tramo(nombre: str, /, **atributos: Any) -> Iterator[trace.Span]:
    """Un tramo manual (``compra.pagar``...). Los atributos pasan por el filtro de registros."""
    with trace.get_tracer("kuntur").start_as_current_span(
        nombre, attributes=atributos_seguros(**atributos)
    ) as span:
        yield span


@contextmanager
def continuar_traza(
    traza_id: str | None, nombre: str, tipo_de_evento: str, /, **atributos: Any
) -> Iterator[trace.Span]:
    """Abre ``nombre`` dentro de la traza ``traza_id`` (la de la peticion que publico el evento).

    La bandeja guarda el ``traza_id`` y no el ``span_id``, asi que el tramo queda en la misma traza
    como raiz huerfana (Tempo lo muestra junto a los de la peticion). Sin un ``traza_id`` valido,
    abre un tramo propio.
    """
    try:
        numero = int(traza_id, 16) if traza_id and re.fullmatch(r"[0-9a-f]{32}", traza_id) else 0
    except ValueError:
        numero = 0
    tracer = trace.get_tracer("kuntur")
    attrs = atributos_seguros(**atributos)
    if not numero:
        with tracer.start_as_current_span(nombre, attributes=attrs) as span:
            yield span
        return
    bandera = TraceFlags.SAMPLED if traza_muestreada(numero, tipo_de_evento) else TraceFlags.DEFAULT
    padre = SpanContext(
        trace_id=numero,
        span_id=secrets.randbits(63) + 1,
        is_remote=True,
        trace_flags=TraceFlags(bandera),
    )
    contexto = trace.set_span_in_context(trace.NonRecordingSpan(padre))
    with tracer.start_as_current_span(nombre, context=contexto, attributes=attrs) as span:
        yield span


def _id_de_span(span: trace.Span) -> str:
    contexto = span.get_span_context()
    # Sin proveedor configurado el span es "no-op" y su trace_id vale 0.
    return format(contexto.trace_id, "032x") if contexto.trace_id else secrets.token_hex(16)


def _ruta(scope: Scope) -> str:
    """Plantilla de la ruta (``/funciones/{id}``): ni la ruta concreta ni la consulta."""
    ruta = scope.get("route")
    plantilla = getattr(ruta, "path_format", None) or getattr(ruta, "path", None)
    if not plantilla:
        return "(sin_ruta)"
    # FastAPI guarda la plantilla sin el prefijo del include_router (/api/v1): se toma de la ruta
    # concreta tantos segmentos iniciales como sobren.
    concreta = str(scope.get("path", "")).rstrip("/").split("/")
    propia = str(plantilla).rstrip("/").split("/")
    sobran = len(concreta) - len(propia)
    prefijo = "/".join(concreta[: sobran + 1]) if sobran > 0 else ""
    return prefijo + str(plantilla)


def _cuerpo_error_interno(traza: str) -> bytes:
    # Mismo formato que errores.cuerpo_problema; se arma aqui para no importar errores (ciclo).
    return json.dumps(
        {
            "type": "https://kuntur.example/errores/ERROR_INTERNO",
            "title": "Ocurrio un error inesperado",
            "status": 500,
            "codigo": "ERROR_INTERNO",
            "traza_id": traza,
        }
    ).encode()


class MiddlewareTraza:
    """Pone ``X-Traza-Id``, el ``traza_id`` de los registros y las metricas ``kc_http_*``.

    Si la instrumentacion de FastAPI ya abrio el span de la peticion (es el middleware mas externo),
    se usa ese: un solo span por peticion. Sin ella (pruebas, o sin destino de exportacion), abre
    el suyo.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.tracer = trace.get_tracer("kuntur")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        actual = trace.get_current_span()
        if actual.get_span_context().is_valid:
            await self._atender(actual, scope, receive, send)
            return
        with self.tracer.start_as_current_span(
            f"HTTP {scope.get('method', '')}", kind=SpanKind.SERVER
        ) as span:
            await self._atender(span, scope, receive, send)

    async def _atender(self, span: trace.Span, scope: Scope, receive: Receive, send: Send) -> None:
        inicio = time.perf_counter()
        metodo = str(scope.get("method", ""))
        traza = _id_de_span(span)
        ficha = _traza.set(traza)
        structlog.contextvars.bind_contextvars(traza_id=traza)
        estado = 500
        iniciada = False

        async def enviar(mensaje: Message) -> None:
            nonlocal estado, iniciada
            if mensaje["type"] == "http.response.start":
                iniciada = True
                estado = int(mensaje["status"])
                # Aqui y no al final: la instrumentacion de FastAPI cierra el span con el ultimo
                # trozo del cuerpo, antes de que vuelva este middleware.
                if span.is_recording():
                    span.set_attribute("http.request.method", metodo)
                    span.set_attribute("http.route", _ruta(scope))
                    span.set_attribute("http.response.status_code", estado)
                cabeceras: list[tuple[bytes, bytes]] = list(mensaje.get("headers", []))
                nombres = {nombre.lower() for nombre, _ in cabeceras}
                cabeceras.append((CABECERA_TRAZA, traza.encode()))
                # E07 §1: solo las rutas marcadas [cache] envian otra politica.
                if b"cache-control" not in nombres:
                    cabeceras.append((b"cache-control", b"no-store"))
                mensaje = {**mensaje, "headers": cabeceras}
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        except Exception as exc:
            _registro.exception("error_inesperado", tipo=type(exc).__name__)
            if not iniciada:
                await enviar(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [(b"content-type", b"application/problem+json")],
                    }
                )
                await send({"type": "http.response.body", "body": _cuerpo_error_interno(traza)})
        finally:
            ruta = _ruta(scope)
            duracion = time.perf_counter() - inicio
            instrumentos = metricas.m()
            instrumentos.http_peticiones.add(
                1, {"ruta": ruta, "metodo": metodo, "estado": str(estado)}
            )
            instrumentos.http_duracion.record(duracion, {"ruta": ruta, "metodo": metodo})
            _registro.info(
                "peticion",
                metodo=metodo,
                ruta=ruta,
                estado=estado,
                duracion_ms=round(duracion * 1000, 1),
            )
            structlog.contextvars.unbind_contextvars("traza_id")
            _traza.reset(ficha)


def atributos_seguros(**atributos: Any) -> dict[str, Any]:
    """Atributos para un span hecho a mano: pasan por el mismo filtro que los registros."""
    from kuntur.plataforma import registros

    return registros.filtrar_campos("span", atributos)
