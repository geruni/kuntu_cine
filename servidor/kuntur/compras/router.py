"""``/apartados`` (E07 §6; RF-CLI-05)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, Response

from kuntur.compras import servicio
from kuntur.compras.esquemas import PedidoApartado
from kuntur.cuentas.fachada import ConSesion
from kuntur.fila import fachada as fila
from kuntur.plataforma import bd
from kuntur.plataforma.bd import SesionBD

router = APIRouter(tags=["compras"])


def _despues(request: Request, sesion: Any, posterior: servicio.Posterior) -> None:
    """Avisos en vivo y cupo de la fila, solo si la transaccion se confirma (E03 §7.6)."""
    app = request.app

    async def avisar() -> None:
        if posterior.canal and posterior.cambios:
            await app.state.vivo.publicar(
                posterior.canal, "asientos.cambiados", {"cambios": posterior.cambios}
            )
        if posterior.cupo is not None:
            ambito, cuenta_id, hasta = posterior.cupo
            await fila.extender_cupo(app.state.redis, ambito, cuenta_id, hasta)

    bd.al_confirmar(sesion, avisar)


@router.post("/apartados", status_code=201)
async def apartar(
    pedido: PedidoApartado, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    apartado, posterior = await servicio.apartar(
        sesion,
        request.app.state.redis,
        usuario,
        pedido.funcion_id,
        pedido.asiento_ids,
        request.app.state.reloj.ahora(),
    )
    _despues(request, sesion, posterior)
    return apartado


@router.get("/apartados/{apartado_id}")
async def obtener(apartado_id: UUID, usuario: ConSesion, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.obtener(sesion, usuario, apartado_id)


@router.delete("/apartados/{apartado_id}", status_code=204)
async def cancelar(
    apartado_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> Response:
    posterior = await servicio.cancelar(
        sesion, usuario, apartado_id, request.app.state.reloj.ahora()
    )
    _despues(request, sesion, posterior)
    return Response(status_code=204)
