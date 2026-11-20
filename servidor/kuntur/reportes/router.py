"""Reportes CSV (RF-FIN-03), panel de gerencia (RF-GER-12) y consulta de la auditoria (RF-FIN-04,
RF-ADM-03), E07 §14.

``reportes`` (N7) es "solo HTTP, lectura" (E03 §5). La auditoria se consulta aqui y no en su
modulo porque ``auditoria`` (N1) esta por debajo de ``cuentas`` y no puede declarar el permiso.
"""

import base64
import binascii
from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from kuntur.auditoria import fachada as auditoria
from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima, rango_de_dias
from kuntur.reportes import panel as panel_gerencia
from kuntur.reportes import servicio

router = APIRouter(tags=["reportes"])

Exportador = Annotated[Usuario, Depends(requiere("reporte.exportar"))]
Auditor = Annotated[Usuario, Depends(requiere("auditoria.ver"))]
Gerente = Annotated[Usuario, Depends(requiere("panel.ver"))]


def _rango(desde: date | None, hasta: date | None) -> tuple[datetime | None, datetime | None]:
    try:
        return rango_de_dias(desde, hasta)
    except ValueError:
        raise ErrorDeNegocio(
            "VALIDACION",
            "El rango de fechas esta al reves.",
            errores=[{"campo": "desde", "mensaje": "Posterior a hasta"}],
        ) from None


@router.get(
    "/admin/reportes/{tipo}.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
async def reporte_csv(
    tipo: str,
    _: Exportador,
    sesion: SesionBD,
    desde: date | None = None,
    hasta: date | None = None,
    sede_id: UUID | None = None,
) -> Response:
    if tipo not in servicio.TIPOS:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese reporte.")
    inicio, fin = _rango(desde, hasta)
    contenido = await servicio.reporte(sesion, tipo, inicio, fin, sede_id)
    return Response(
        content=contenido,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{tipo}.csv"'},
    )


# --- panel de gerencia (T-050) --------------------------------------------------------------


@router.get("/admin/panel")
async def panel(
    _: Gerente,
    sesion: SesionBD,
    desde: date | None = None,
    hasta: date | None = None,
    sede_id: UUID | None = None,
) -> dict[str, Any]:
    """RF-GER-12. ``desde``/``hasta``: dias de Lima incluidos; filtran la fecha de venta o la de
    la funcion segun la parte (``reportes/panel.py``)."""
    inicio, fin = _rango(desde, hasta)
    return await panel_gerencia.panel(sesion, inicio, fin, sede_id)


# --- auditoria -------------------------------------------------------------------------------


def _leer_cursor(cursor: str | None) -> int | None:
    if cursor is None:
        return None
    try:
        seq = int(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode())
    except (binascii.Error, UnicodeDecodeError, ValueError):
        seq = 0
    if seq <= 0:
        raise ErrorDeNegocio(
            "VALIDACION", "Cursor invalido.", errores=[{"campo": "cursor", "mensaje": "Invalido"}]
        )
    return seq


def _escribir_cursor(seq: int) -> str:
    return base64.urlsafe_b64encode(str(seq).encode()).rstrip(b"=").decode()


def _vista(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "seq": r["seq"],
        "ocurrido_en": en_lima(r["ocurrido_en"]),
        "actor_id": None if r["actor_id"] is None else str(r["actor_id"]),
        "actor_rol": r["actor_rol"],
        "accion": r["accion"],
        "entidad": r["entidad"],
        "entidad_id": r["entidad_id"],
        "datos": r["datos"],
        "hash": r["hash"].hex(),
    }


@router.get("/admin/auditoria")
async def consultar_auditoria(
    _: Auditor,
    sesion: SesionBD,
    entidad: Annotated[str | None, Query(max_length=100)] = None,
    accion: Annotated[str | None, Query(max_length=100)] = None,
    actor_id: UUID | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    """Del registro mas reciente al mas antiguo; ``desde``/``hasta`` son dias de Lima incluidos."""
    inicio, fin = _rango(desde, hasta)
    filas = await auditoria.consultar(
        sesion,
        entidad=entidad,
        accion=accion,
        actor_id=actor_id,
        desde=inicio,
        hasta=fin,
        antes_de_seq=_leer_cursor(cursor),
        limite=limite + 1,
    )
    siguiente = None
    if len(filas) > limite:
        filas = filas[:limite]
        siguiente = _escribir_cursor(filas[-1]["seq"])
    return {"items": [_vista(r) for r in filas], "cursor_siguiente": siguiente}


@router.get("/admin/auditoria/verificacion")
async def verificar_auditoria(_: Auditor, sesion: SesionBD) -> dict[str, Any]:
    """INV-17. Recorre la cadena entera y la compara con las anclas (E09 §12)."""
    v = await auditoria.verificar(sesion)
    if not v.integra:
        return {"integra": False, "primer_seq_alterado": v.primer_seq_alterado}
    return {
        "integra": True,
        "registros": v.registros,
        "ultimo_hash": None if v.ultimo_hash is None else v.ultimo_hash.hex(),
    }
