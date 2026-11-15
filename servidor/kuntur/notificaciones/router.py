"""``/yo/notificaciones`` (E07 §10; RF-CLI-14). Con sesion: clientes y personal (finanzas y gerencia
reciben avisos, E08 §2)."""

import base64
import binascii
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from kuntur.cuentas.fachada import ConSesion
from kuntur.notificaciones import repositorio, servicio
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(tags=["notificaciones"])


def _leer_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if cursor is None:
        return None
    try:
        texto = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        momento, _, ident = texto.partition("|")
        return datetime.fromisoformat(momento), UUID(ident)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise ErrorDeNegocio(
            "VALIDACION", "Cursor invalido.", errores=[{"campo": "cursor", "mensaje": "Invalido"}]
        ) from None


def _escribir_cursor(posicion: tuple[datetime, UUID]) -> str:
    texto = f"{posicion[0].isoformat()}|{posicion[1]}"
    return base64.urlsafe_b64encode(texto.encode()).rstrip(b"=").decode()


@router.get("/yo/notificaciones")
async def bandeja(
    usuario: ConSesion,
    sesion: SesionBD,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    cuerpo, siguiente = await servicio.vista_bandeja(
        sesion, usuario.cuenta_id, limite, _leer_cursor(cursor)
    )
    cuerpo["cursor_siguiente"] = None if siguiente is None else _escribir_cursor(siguiente)
    return cuerpo


@router.post("/yo/notificaciones/{notificacion_id}/lectura", status_code=204)
async def leer(
    notificacion_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> Response:
    """Idempotente; una notificacion ajena no existe (V01 §5)."""
    if not await repositorio.marcar_leida(
        sesion, usuario.cuenta_id, notificacion_id, request.app.state.reloj.ahora()
    ):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa notificacion.")
    return Response(status_code=204)
