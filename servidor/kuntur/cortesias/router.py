"""``/admin/cortesias`` (E07 §14; RF-GER-09, RN-20).

La aprobacion de las masivas va por ``/admin/aprobaciones`` (E07 §13) con el resolutor que
registra ``principal`` (E03 §7.3).
"""

from datetime import date, datetime, time, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from kuntur.cortesias import dominio, servicio
from kuntur.cortesias.esquemas import PedidoCortesia
from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.reloj import ZONA_LIMA

router = APIRouter(prefix="/admin/cortesias", tags=["cortesias"])
Emisor = Annotated[Usuario, Depends(requiere(dominio.PERMISO))]


def _inicio_dia(d: date | None, dias: int = 0) -> datetime | None:
    """Las fechas de la consulta son dias de Lima (E07 §1); se comparan en UTC."""
    if d is None:
        return None
    return datetime.combine(d + timedelta(days=dias), time.min, tzinfo=ZONA_LIMA)


@router.post(
    "",
    status_code=201,
    responses={202: {"description": "REQUIERE_APROBACION: la operacion supera el umbral"}},
)
async def emitir(
    pedido: PedidoCortesia, usuario: Emisor, request: Request, sesion: SesionBD
) -> JSONResponse:
    """``201 cortesia`` (``emitida``, con ``entradas``) o ``202 {codigo: "REQUIERE_APROBACION",
    solicitud_aprobacion_id, cortesia_id}``."""
    estado, cuerpo = await servicio.emitir(
        sesion,
        usuario,
        pedido.motivo,
        [dominio.Item(i.funcion_id, tuple(i.asiento_ids)) for i in pedido.items],
        pedido.destinatario_correo,
        request.app.state.reloj.ahora(),
    )
    return JSONResponse(cuerpo, status_code=estado)


@router.get("")
async def listar(
    usuario: Emisor,
    request: Request,
    sesion: SesionBD,
    funcion_id: UUID | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> dict[str, Any]:
    """``{items: [cortesia]}``; cada cortesia ``emitida`` trae sus ``entradas`` con ``token_qr``."""
    return await servicio.listar(
        sesion,
        usuario,
        funcion_id,
        _inicio_dia(desde),
        _inicio_dia(hasta, 1),  # ``hasta`` incluye ese dia
        request.app.state.reloj.ahora(),
    )
