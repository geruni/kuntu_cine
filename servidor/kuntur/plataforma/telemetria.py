"""Trazas por peticion: ``X-Traza-Id`` (E07 §1) y OpenTelemetry.

Cada peticion abre un *span* raiz; su ``trace_id`` es el ``traza_id`` que viaja en la cabecera,
en el cuerpo de error (E07 §2) y en cada registro. El exportador OTLP solo se activa si
``KC_OTEL_ENDPOINT`` tiene valor. Los atributos de los spans siguen las reglas de los registros
(E10 §7.3): aqui solo se ponen metodo, plantilla de ruta y estado.

El middleware es ASGI puro (no ``BaseHTTPMiddleware``) para no romper las respuestas en flujo (SSE)
y para que incluso un error no previsto salga con ``X-Traza-Id`` y en formato de E07 §2.
"""

import json
import secrets
import time
from contextvars import ContextVar
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CABECERA_TRAZA = b"x-traza-id"

_traza: ContextVar[str | None] = ContextVar("kc_traza_id", default=None)
_registro = structlog.get_logger("kuntur.http")
_configurado = False


def traza_actual() -> str:
    """``traza_id`` de la peticion en curso; fuera de una peticion, uno nuevo."""
    return _traza.get() or secrets.token_hex(16)


def configurar(endpoint: str, servicio: str) -> None:
    """Instala el proveedor de trazas una vez por proceso."""
    global _configurado
    if _configurado:
        return
    proveedor = TracerProvider(resource=Resource.create({"service.name": servicio}))
    if endpoint:
        # Importacion diferida: sin destino no hace falta cargar el exportador.
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        exportador = OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces")
        proveedor.add_span_processor(BatchSpanProcessor(exportador))
    trace.set_tracer_provider(proveedor)
    _configurado = True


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
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.tracer = trace.get_tracer("kuntur")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        inicio = time.perf_counter()
        metodo = str(scope.get("method", ""))
        with self.tracer.start_as_current_span(
            f"HTTP {metodo}", kind=trace.SpanKind.SERVER
        ) as span:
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
                span.set_attribute("http.request.method", metodo)
                span.set_attribute("http.route", ruta)
                span.set_attribute("http.response.status_code", estado)
                _registro.info(
                    "peticion",
                    metodo=metodo,
                    ruta=ruta,
                    estado=estado,
                    duracion_ms=round((time.perf_counter() - inicio) * 1000, 1),
                )
                structlog.contextvars.unbind_contextvars("traza_id")
                _traza.reset(ficha)


def atributos_seguros(**atributos: Any) -> dict[str, Any]:
    """Atributos para un span hecho a mano: pasan por el mismo filtro que los registros."""
    from kuntur.plataforma import registros

    return registros.filtrar_campos("span", atributos)
