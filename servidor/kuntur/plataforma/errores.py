"""Errores de negocio y su formato HTTP (E03 §7.7, E07 §2, E02 §11).

Los servicios lanzan ``ErrorDeNegocio(codigo, detalle, **datos)``; los manejadores de este modulo lo
convierten a ``application/problem+json``. La lista de codigos es cerrada: un codigo que no esta en
``CODIGOS`` es un error de programacion y se detecta al construir la excepcion.
"""

from collections.abc import Mapping
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from kuntur.plataforma import metricas, telemetria

TIPO_BASE = "https://kuntur.example/errores/"
MEDIO_PROBLEMA = "application/problem+json"

# codigo -> (estado HTTP, titulo). E02 §11.
CODIGOS: Mapping[str, tuple[int, str]] = {
    "VALIDACION": (422, "Datos de entrada invalidos"),
    "NO_AUTENTICADO": (401, "Debe iniciar sesion"),
    "MFA_REQUERIDO": (403, "Falta verificar el segundo factor"),
    "SIN_PERMISO": (403, "No tiene permiso para esta accion"),
    "NO_ENCONTRADO": (404, "El recurso no existe"),
    "ESTADO_INVALIDO": (409, "La accion no esta permitida en el estado actual"),
    "LIMITE_DE_PETICIONES": (429, "Demasiadas peticiones"),
    "CUENTA_BLOQUEADA": (423, "La cuenta esta bloqueada temporalmente"),
    "CODIGO_INVALIDO": (401, "El codigo es incorrecto o vencio"),
    "PASE_REQUERIDO": (403, "Necesita un pase vigente de la fila"),
    "FILA_AGOTADA": (409, "La fila cerro porque se agotaron las entradas"),
    "VENTA_CERRADA": (409, "La venta no esta abierta para este canal"),
    "ASIENTO_NO_DISPONIBLE": (409, "Uno o mas asientos ya no estan disponibles"),
    "ASIENTO_AISLADO": (422, "La seleccion deja un asiento aislado"),
    "LIMITE_ASIENTOS": (422, "Supera el maximo de asientos permitido"),
    "ASIENTO_RESTRINGIDO": (422, "El asiento tiene restricciones de uso"),
    "APARTADO_ACTIVO_EXISTENTE": (409, "Ya tiene un apartado activo en esta funcion"),
    "APARTADO_VENCIDO": (410, "El apartado ya no esta activo"),
    "PRECIO_INVALIDO": (422, "Un precio no es valido"),
    "DOCUMENTO_REQUERIDO": (422, "Falta el documento requerido"),
    "PAGO_RECHAZADO": (402, "El pago fue rechazado"),
    "PAGOS_BLOQUEADOS": (423, "Los pagos de la cuenta estan bloqueados temporalmente"),
    "MONTO_EXCEDE_LIMITE": (422, "El monto supera el limite del medio de pago"),
    "PASARELA_NO_DISPONIBLE": (503, "La pasarela de pagos no esta disponible"),
    "IDEMPOTENCIA_EN_CURSO": (409, "Ya hay una peticion con esa clave en proceso"),
    "IDEMPOTENCIA_CONFLICTO": (422, "La clave de idempotencia se reutilizo con otro contenido"),
    "FIRMA_INVALIDA": (401, "La firma no es valida"),
    "FUERA_DE_PLAZO": (409, "El plazo vencio"),
    "NO_REVENDIBLE": (409, "La entrada no se puede revender"),
    "OFERTA_NO_DISPONIBLE": (409, "La oferta no esta disponible"),
    "FUNCION_SE_CRUZA": (409, "La funcion se cruza con otra de la sala"),
    "SALA_SIN_3D": (422, "La sala no tiene equipo 3D"),
    "REQUIERE_APROBACION": (202, "La accion quedo pendiente de aprobacion"),
    "AUTOAPROBACION_PROHIBIDA": (403, "No puede aprobar su propia solicitud"),
    "CUPO_CORTESIA_EXCEDIDO": (409, "Supera el cupo de cortesias de la funcion"),
    "TURNO_CAJA_REQUERIDO": (409, "Debe abrir un turno de caja"),
    "CUENTA_CON_ENTRADAS_VIGENTES": (409, "La cuenta tiene entradas vigentes"),
    "ERROR_INTERNO": (500, "Ocurrio un error inesperado"),
}

# Codigo para una excepcion HTTP de Starlette sin ErrorDeNegocio (rutas inexistentes, etc.).
_CODIGO_POR_ESTADO: Mapping[int, str] = {
    401: "NO_AUTENTICADO",
    403: "SIN_PERMISO",
    404: "NO_ENCONTRADO",
    # E02 §11 no tiene un codigo para "metodo no permitido"; se trata como recurso inexistente.
    405: "NO_ENCONTRADO",
    422: "VALIDACION",
    429: "LIMITE_DE_PETICIONES",
}

_registro = structlog.get_logger("kuntur.errores")


class ErrorDeProveedor(Exception):
    """Falla de un sistema externo, ya traducida por su adaptador (E03 §6 regla 1).

    Nunca lleva el mensaje de la libreria: podria contener un correo o un token.
    """

    def __init__(self, reintentable: bool) -> None:
        super().__init__("reintentable" if reintentable else "definitiva")
        self.reintentable = reintentable


class ErrorDeNegocio(Exception):
    def __init__(
        self,
        codigo: str,
        detalle: str | None = None,
        *,
        cabeceras: Mapping[str, str] | None = None,
        **datos: Any,
    ) -> None:
        if codigo not in CODIGOS:
            raise ValueError(f"codigo de error fuera de E02 §11: {codigo}")
        self.codigo = codigo
        self.estado, self.titulo = CODIGOS[codigo]
        self.detalle = detalle
        self.datos = datos
        self.cabeceras = dict(cabeceras or {})
        super().__init__(codigo)


class ServicioNoDisponible(Exception):
    """Un servicio interno no responde y la ruta debe fallar cerrada: ``503`` con ``Retry-After``.

    Lo usa la fila cuando Redis no responde (E09 §6.6, CB-37). E02 §11 no tiene un codigo para
    este caso (duda 60 de la verificadora, duda 193): el cuerpo lleva ``ERROR_INTERNO``, el codigo
    generico que ya existe, y no se inventa otro. Lo que el cliente debe mirar es el ``503`` y
    ``Retry-After``.
    """

    ESTADO = 503
    CODIGO = "ERROR_INTERNO"

    def __init__(self, reintentar_seg: int, detalle: str) -> None:
        super().__init__(detalle)
        self.reintentar_seg = reintentar_seg
        self.detalle = detalle


def cuerpo_problema(
    codigo: str, detalle: str | None = None, datos: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    estado, titulo = CODIGOS[codigo]
    cuerpo: dict[str, Any] = {
        "type": TIPO_BASE + codigo,
        "title": titulo,
        "status": estado,
        "codigo": codigo,
        "traza_id": telemetria.traza_actual(),
    }
    if detalle is not None:
        cuerpo["detalle"] = detalle
    if datos:
        cuerpo["datos"] = dict(datos)
    return cuerpo


def respuesta_problema(
    codigo: str,
    detalle: str | None = None,
    datos: Mapping[str, Any] | None = None,
    cabeceras: Mapping[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        cuerpo_problema(codigo, detalle, datos),
        status_code=CODIGOS[codigo][0],
        media_type=MEDIO_PROBLEMA,
        headers=dict(cabeceras or {}),
    )


def _campo(ubicacion: tuple[int | str, ...]) -> str:
    """``("body", "items", 0, "tipo_entrada")`` → ``"items[0].tipo_entrada"`` (E07 §2)."""
    partes = list(ubicacion)
    if partes and partes[0] in ("body", "query", "path", "header", "cookie"):
        partes = partes[1:]
    texto = ""
    for parte in partes:
        if isinstance(parte, int):
            texto += f"[{parte}]"
        else:
            texto += f".{parte}" if texto else str(parte)
    return texto


# CS-37 (E10 §11): los 401 y 403 se cuentan por codigo (no_autenticado, sin_permiso...).
_ESTADOS_DE_ACCESO_DENEGADO = frozenset({401, 403})


async def _manejar_negocio(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ErrorDeNegocio)  # noqa: S101  (garantizado por el registro)
    _registro.info("error_de_negocio", codigo=exc.codigo, estado=exc.estado)
    if exc.estado in _ESTADOS_DE_ACCESO_DENEGADO:
        metricas.m().accesos_denegados.add(1, {"tipo": exc.codigo.lower()})
    return respuesta_problema(exc.codigo, exc.detalle, exc.datos, exc.cabeceras)


async def _manejar_no_disponible(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServicioNoDisponible)  # noqa: S101
    _registro.warning("servicio_no_disponible", estado=exc.ESTADO)
    cuerpo = cuerpo_problema(exc.CODIGO, exc.detalle)
    cuerpo["status"] = exc.ESTADO
    return JSONResponse(
        cuerpo,
        status_code=exc.ESTADO,
        media_type=MEDIO_PROBLEMA,
        headers={"Retry-After": str(exc.reintentar_seg)},
    )


async def _manejar_validacion(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # Solo campo y mensaje: el valor recibido ("input") podria ser un dato personal (E07 §2).
    errores = [
        {"campo": _campo(tuple(e.get("loc", ()))), "mensaje": str(e.get("msg", ""))}
        for e in exc.errors()
    ]
    return respuesta_problema("VALIDACION", "Revise los datos enviados.", {"errores": errores})


async def _manejar_http(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    codigo = _CODIGO_POR_ESTADO.get(exc.status_code, "ERROR_INTERNO")
    if exc.status_code in _ESTADOS_DE_ACCESO_DENEGADO:
        metricas.m().accesos_denegados.add(1, {"tipo": codigo.lower()})
    return respuesta_problema(codigo, cabeceras=exc.headers)


async def _manejar_inesperado(_: Request, exc: Exception) -> JSONResponse:
    _registro.exception("error_inesperado", tipo=type(exc).__name__)
    return respuesta_problema("ERROR_INTERNO")


def instalar(app: FastAPI) -> None:
    app.add_exception_handler(ErrorDeNegocio, _manejar_negocio)
    app.add_exception_handler(ServicioNoDisponible, _manejar_no_disponible)
    app.add_exception_handler(RequestValidationError, _manejar_validacion)
    app.add_exception_handler(StarletteHTTPException, _manejar_http)
    app.add_exception_handler(Exception, _manejar_inesperado)
