"""``/admin/alertas-antifraude`` (E07 §14; RF-ADM-04). Permiso ``antifraude.ver`` (E10 §4)."""

import base64
import binascii
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from kuntur.antifraude import servicio
from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(prefix="/admin/alertas-antifraude", tags=["antifraude"])

Revisor = Annotated[Usuario, Depends(requiere("antifraude.ver"))]
Estado = Literal["abierta", "revisada"]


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


@router.get("")
async def listar(
    _: Revisor,
    sesion: SesionBD,
    estado: Estado | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    """La mas nueva primero."""
    cuerpo, siguiente = await servicio.listar(sesion, estado, limite, _leer_cursor(cursor))
    cuerpo["cursor_siguiente"] = None if siguiente is None else _escribir_cursor(siguiente)
    return cuerpo


@router.post("/{alerta_id}/revision")
async def revisar(alerta_id: UUID, _: Revisor, sesion: SesionBD) -> dict[str, Any]:
    """``abierta → revisada``; idempotente. Sin cuerpo (E07 §14 no lo define)."""
    return await servicio.revisar(sesion, alerta_id)
