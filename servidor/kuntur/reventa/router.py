"""``/reventas``, ``/yo/reventas`` y ``/funciones/{id}/reventas`` (E07 §9; RF-CLI-15)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from kuntur.cuentas.fachada import Cliente
from kuntur.fila import fachada as fila
from kuntur.plataforma import bd
from kuntur.plataforma.bd import SesionBD
from kuntur.reventa import servicio
from kuntur.reventa.esquemas import PedidoCompraReventa, PedidoPublicar

router = APIRouter(tags=["reventa"])


def _ahora(request: Request) -> Any:
    return request.app.state.reloj.ahora()


@router.post("/reventas", status_code=201)
async def publicar(
    pedido: PedidoPublicar, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.publicar(
        sesion, usuario, pedido.entrada_id, pedido.precio, _ahora(request)
    )


@router.delete("/reventas/{oferta_id}")
async def retirar(
    oferta_id: UUID, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.retirar(sesion, usuario, oferta_id, _ahora(request))


@router.get("/yo/reventas")
async def mias(usuario: Cliente, request: Request, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.mias(sesion, usuario, _ahora(request))


@router.get("/funciones/{funcion_id}/reventas")
async def de_funcion(
    funcion_id: UUID, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    del usuario  # solo exige ser cliente (E07 §9)
    return await servicio.de_funcion(sesion, funcion_id, _ahora(request))


@router.post("/reventas/{oferta_id}/compras", status_code=201)
async def comprar(
    oferta_id: UUID,
    pedido: PedidoCompraReventa,
    usuario: Cliente,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    app = request.app
    reserva = await servicio.comprar(
        sesion,
        app.state.redis,
        app.state.compras,
        usuario,
        oferta_id,
        servicio.PedidoComprobante(
            tipo=pedido.comprobante.tipo,
            dni=pedido.comprobante.dni,
            ruc=pedido.comprobante.ruc,
            razon_social=pedido.comprobante.razon_social,
        ),
        _ahora(request),
    )

    async def extender() -> None:
        # Solo si la reserva se confirma (E03 §7.6), como al apartar.
        await fila.extender_cupo(
            app.state.redis, reserva.ambito, reserva.cuenta_id, reserva.pase_hasta
        )

    bd.al_confirmar(sesion, extender)
    return reserva.compra
