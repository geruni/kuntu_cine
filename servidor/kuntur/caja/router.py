"""``/taquilla/turnos`` (E07 §11; RF-TAQ-04, RN-46). La venta en taquilla esta en ``compras``."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from kuntur.caja import servicio
from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(prefix="/taquilla/turnos", tags=["caja"])

Operador = Annotated[Usuario, Depends(requiere("caja.operar"))]


class PedidoTurno(EsquemaEntrada):
    fondo_inicial: str = Field(max_length=20)


class PedidoCierre(EsquemaEntrada):
    efectivo_contado: str = Field(max_length=20)
    motivo_diferencia: str | None = Field(default=None, max_length=servicio.MOTIVO_MAX)


@router.post("", status_code=201)
async def abrir(
    pedido: PedidoTurno, usuario: Operador, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.abrir(
        sesion, usuario, pedido.fondo_inicial, request.app.state.reloj.ahora()
    )


@router.get("/actual")
async def actual(usuario: Operador, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.actual(sesion, usuario)


@router.post("/actual/cierre")
async def cerrar(
    pedido: PedidoCierre, usuario: Operador, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.cerrar(
        sesion,
        usuario,
        pedido.efectivo_contado,
        pedido.motivo_diferencia,
        request.app.state.reloj.ahora(),
    )
