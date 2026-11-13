"""``/admin/aprobaciones`` (E07 §13; RF-GER-08, RF-GER-09)."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from kuntur.aprobaciones import servicio
from kuntur.aprobaciones.esquemas import PedidoAprobacion, PedidoRechazo
from kuntur.auditoria.fachada import Actor
from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD

router = APIRouter(prefix="/admin/aprobaciones", tags=["aprobaciones"])

Aprobador = Annotated[Usuario, Depends(requiere("aprobacion.resolver"))]
Estado = Literal["pendiente", "aprobada", "rechazada", "cancelada"]


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


@router.get("")
async def listar(_: Aprobador, sesion: SesionBD, estado: Estado | None = None) -> dict[str, Any]:
    return await servicio.listar(sesion, estado)


@router.post("/{solicitud_id}/aprobacion")
async def aprobar(
    solicitud_id: UUID,
    pedido: PedidoAprobacion,
    usuario: Aprobador,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.resolver(
        sesion,
        solicitud_id,
        aprobada=True,
        actor=_actor(usuario),
        comentario=pedido.comentario,
        ahora=request.app.state.reloj.ahora(),
    )


@router.post("/{solicitud_id}/rechazo")
async def rechazar(
    solicitud_id: UUID,
    pedido: PedidoRechazo,
    usuario: Aprobador,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.resolver(
        sesion,
        solicitud_id,
        aprobada=False,
        actor=_actor(usuario),
        comentario=pedido.comentario,
        ahora=request.app.state.reloj.ahora(),
    )
