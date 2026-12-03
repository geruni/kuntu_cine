"""Registros JSON sin datos personales (E10 §7.3, RNF-SEG-08).

Dos barreras, en este orden:

1. **Lista de campos permitidos.** Un campo llega al registro solo si esta en ``CAMPOS_COMUNES``,
   termina en ``_id``/``_ids`` (identificadores sin significado) o se permitio para ese evento con
   ``permitir(evento, ...)``. Lo demas se descarta sin mirar su valor.
2. **Red de seguridad.** En todo texto que queda se reemplaza lo que parezca un correo, un numero de
   8 a 16 digitos seguidos o un texto base64 de mas de 40 caracteres. Asi, aun si alguien permite un
   campo por error o un mensaje de excepcion trae un dato, este no sale.
"""

import json
import logging
import re
import sys
from collections.abc import Iterable, Mapping, MutableMapping
from typing import Any

import structlog

RETIRADO = "[retirado]"

CAMPOS_COMUNES: frozenset[str] = frozenset(
    {
        # Los que pone structlog
        "event",
        "level",
        "timestamp",
        "logger",
        "exception",
        # Los que E10 §7.3 permite expresamente
        "traza_id",
        "cuenta_id",
        "rol",
        "ruta",
        "metodo",
        "estado",
        "duracion_ms",
        "codigo",
        "tipo",
        # Contexto del proceso
        "proceso",
        "entorno",
        "trabajo",
    }
)

# Campos que jamas se registran aunque alguien los permita (E10 §7.3).
CAMPOS_PROHIBIDOS: frozenset[str] = frozenset(
    {
        "correo",
        "email",
        "nombre",
        "nombres",
        "apellidos",
        "documento",
        "dni",
        "ruc",
        "telefono",
        "cookie",
        "authorization",
        "token",
        "token_qr",
        "codigo_acceso",
        "contrasena",
        "cuerpo",
        "body",
    }
)

_permitidos_por_evento: dict[str, frozenset[str]] = {}
_formateador: logging.Formatter | None = None

_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_DIGITOS = re.compile(r"(?<!\d)\d{8,16}(?!\d)")
_BASE64 = re.compile(r"[A-Za-z0-9+/_-]{41,}={0,2}")
# Valores que son identificadores por forma: un UUID o un traza_id (32 hex) puede contener 8 digitos
# seguidos por azar y no es un dato personal.
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")


def permitir(evento: str, campos: Iterable[str]) -> None:
    """Agrega campos permitidos para un evento concreto. Los prohibidos nunca se aceptan."""
    nuevos = frozenset(campos)
    prohibidos = nuevos & CAMPOS_PROHIBIDOS
    if prohibidos:
        raise ValueError(f"campos que no se registran nunca: {sorted(prohibidos)}")
    _permitidos_por_evento[evento] = _permitidos_por_evento.get(evento, frozenset()) | nuevos


def _parece_base64(fragmento: str) -> bool:
    # Rutas de archivo y nombres largos no mezclan digitos, mayusculas y minusculas como un token.
    return (
        any(c.isdigit() for c in fragmento)
        and any(c.isupper() for c in fragmento)
        and any(c.islower() for c in fragmento)
    )


def limpiar_texto(texto: str) -> str:
    if _UUID.match(texto) or _HEX32.match(texto):
        return texto
    texto = _CORREO.sub(RETIRADO, texto)
    texto = _DIGITOS.sub(RETIRADO, texto)
    return _BASE64.sub(lambda m: RETIRADO if _parece_base64(m.group()) else m.group(), texto)


def _limpiar_valor(valor: Any) -> Any:
    if isinstance(valor, str):
        return limpiar_texto(valor)
    if isinstance(valor, bool | int | float) or valor is None:
        # Un numero suelto de 8+ digitos (un DNI guardado como int) tambien se retira.
        if isinstance(valor, int) and not isinstance(valor, bool) and len(str(abs(valor))) >= 8:
            return RETIRADO
        return valor
    if isinstance(valor, Mapping):
        return {str(k): _limpiar_valor(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple | set | frozenset):
        return [_limpiar_valor(v) for v in valor]
    # Objetos arbitrarios: su repr puede contener cualquier cosa.
    return limpiar_texto(str(valor))


def _permitido(evento: str, campo: str) -> bool:
    if campo in CAMPOS_PROHIBIDOS:
        return False
    return (
        campo in CAMPOS_COMUNES
        or campo.endswith(("_id", "_ids"))
        or campo in _permitidos_por_evento.get(evento, frozenset())
    )


def campo_permitido(evento: str, campo: str) -> bool:
    """Si ``campo`` pasa la lista de campos permitidos (los spans la comparten)."""
    return _permitido(evento, campo)


def filtrar_campos(evento: str, campos: Mapping[str, Any]) -> dict[str, Any]:
    """Aplica las dos barreras a un conjunto de campos (registros y atributos de spans)."""
    return {
        campo: _limpiar_valor(valor) for campo, valor in campos.items() if _permitido(evento, campo)
    }


def procesador_privacidad(
    _registrador: Any, _metodo: str, evento: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Procesador final de structlog (va justo antes del renderizador JSON)."""
    nombre = str(evento.get("event", ""))
    return filtrar_campos(nombre, evento)


def configurar(nivel: str = "INFO", **contexto: str) -> None:
    """Configura structlog y redirige ``logging`` estandar (uvicorn, sqlalchemy) al mismo filtro."""
    fijos = dict(contexto)

    def agregar_fijos(
        _r: Any, _m: str, evento: MutableMapping[str, Any]
    ) -> MutableMapping[str, Any]:
        for clave, valor in fijos.items():
            evento.setdefault(clave, valor)
        return evento

    previos: list[structlog.types.Processor] = [
        agregar_fijos,
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
    ]
    finales: list[structlog.types.Processor] = [
        procesador_privacidad,
        structlog.processors.JSONRenderer(),
    ]
    structlog.configure(
        processors=[*previos, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    formateador = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=previos,
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *finales],
    )
    global _formateador
    _formateador = formateador
    manejador = logging.StreamHandler(sys.stdout)
    manejador.setFormatter(formateador)
    raiz = logging.getLogger()
    raiz.handlers[:] = [manejador]
    raiz.setLevel(nivel)
    # El registro de acceso de uvicorn duplica "peticion" y trae la consulta de la URL.
    logging.getLogger("uvicorn.access").disabled = True


# --- exportacion por OTLP (E11 §6.1: de la traza a sus registros en Grafana) ---------------

_SEVERIDAD = {
    logging.DEBUG: 5, logging.INFO: 9, logging.WARNING: 13, logging.ERROR: 17, logging.CRITICAL: 21,
}  # fmt: skip


class ManejadorOtlp(logging.Handler):
    """Envia a Loki (por el colector OTLP) lo **ya filtrado**.

    Usa el mismo formateador que la salida estandar, asi que el cuerpo es la linea JSON que dejo el
    procesador de privacidad: lista de campos permitidos y red de seguridad (E10 §7.3) corren
    **antes** de exportar, nunca despues. Los campos se copian como atributos del registro (Loki los
    guarda como metadatos) y ``trace_id`` sale de la traza activa o, en el ``worker``, del
    ``traza_id`` del evento que se procesa.
    """

    def __init__(self, emisor: Any | None = None) -> None:
        super().__init__()
        self._emisor = emisor

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith("opentelemetry"):
            return  # un fallo del propio exportador no debe generar mas registros que exportar
        try:
            from opentelemetry import trace
            from opentelemetry._logs import LogRecord, SeverityNumber, get_logger

            datos = json.loads(self.format(record))
            contexto = trace.get_current_span().get_span_context()
            trace_id, span_id, banderas = contexto.trace_id, contexto.span_id, contexto.trace_flags
            if not contexto.is_valid and _HEX32.match(str(datos.get("traza_id", ""))):
                trace_id, span_id = int(datos["traza_id"], 16), 0
            atributos = {
                str(k): v if isinstance(v, str | bool | int | float) else json.dumps(v)
                for k, v in datos.items()
                if k not in ("event", "level", "timestamp") and v is not None
            }
            if trace_id:
                atributos["trace_id"] = format(trace_id, "032x")
            emisor = self._emisor or get_logger("kuntur")
            emisor.emit(
                LogRecord(
                    timestamp=int(record.created * 1e9),
                    trace_id=trace_id or None,
                    span_id=span_id or None,
                    trace_flags=banderas if trace_id else None,
                    severity_text=record.levelname,
                    severity_number=SeverityNumber(_SEVERIDAD.get(record.levelno, 9)),
                    body=str(datos.get("event", "")),
                    attributes=atributos,
                )
            )
        except Exception:  # un registro nunca debe tumbar a quien lo escribe
            self.handleError(record)


NIVEL_OTLP = logging.WARNING


def exportar_por_otlp(emisor: Any | None = None, nivel: int = NIVEL_OTLP) -> ManejadorOtlp:
    """Agrega el manejador OTLP al registro raiz, con el formateador de ``configurar``.

    Por OTLP solo sale ``nivel`` o mas (``WARNING``); la salida estandar sigue completa. T-053
    midio que exportar un registro por peticion (``peticion``, ``error_de_negocio``) casi duplica
    la CPU de una peticion corta (duda 388): lo de rutina ya esta en las metricas y las trazas.
    """
    manejador = ManejadorOtlp(emisor)
    manejador.setLevel(nivel)
    if _formateador is not None:
        manejador.setFormatter(_formateador)
    logging.getLogger().addHandler(manejador)
    return manejador
