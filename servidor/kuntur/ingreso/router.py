"""``/ingreso/*`` y ``/sedes/{id}/aforo|lectores`` (E07 §8). Sincronizaciones y latidos: T-033."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, Field

from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.ingreso import servicio
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(tags=["ingreso"])

Portero = Annotated[Usuario, Depends(requiere("ingreso.validar"))]
VeAforo = Annotated[Usuario, Depends(requiere("aforo.ver"))]
VeLectores = Annotated[Usuario, Depends(requiere("lectores.ver"))]

# E02 §14: <ms, 13 digitos>-<contador, 6 digitos>-<dispositivo_id>.
PATRON_HLC = r"^\d{13}-\d{6}-[0-9A-Fa-f-]{36}$"
# Un QR puede traer cualquier texto: lo que no es un token se rechaza como QR_ILEGIBLE, no como
# VALIDACION; el limite solo acota el tamano de la peticion.
MAX_TOKEN = 4096


class PedidoDispositivo(EsquemaEntrada):
    id: UUID
    nombre: str = Field(min_length=1, max_length=80)


class PedidoValidacion(EsquemaEntrada):
    id: UUID
    dispositivo_id: UUID
    tipo: Literal["ingreso", "salida", "reingreso"]
    token_qr: str = Field(max_length=MAX_TOKEN)
    funciones_activas: list[UUID] = Field(max_length=50)
    ocurrida_en: AwareDatetime
    hlc: str = Field(pattern=PATRON_HLC)


def _entorno(request: Request) -> servicio.Entorno:
    entorno: servicio.Entorno = request.app.state.ingreso
    return entorno


@router.post("/ingreso/dispositivos", status_code=201)
async def registrar_dispositivo(
    pedido: PedidoDispositivo, usuario: Portero, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.registrar_dispositivo(
        sesion, usuario, pedido.id, pedido.nombre.strip() or pedido.nombre,
        request.app.state.reloj.ahora(),
    )  # fmt: skip


@router.get("/ingreso/funciones")
async def funciones(
    sede_id: Annotated[UUID, Query()], usuario: Portero, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.funciones_del_dia(
        sesion, usuario, sede_id, request.app.state.reloj.ahora()
    )


@router.get("/ingreso/manifiesto")
async def manifiesto(
    funcion_id: Annotated[list[UUID], Query(max_length=servicio.MAX_FUNCIONES_MANIFIESTO)],
    usuario: Portero,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.manifiesto(sesion, usuario, funcion_id, request.app.state.reloj.ahora())


@router.post("/ingreso/validaciones")
async def validar(pedido: PedidoValidacion, usuario: Portero, request: Request) -> dict[str, Any]:
    return await servicio.validar(
        _entorno(request),
        usuario,
        servicio.PedidoValidacion(
            id=pedido.id,
            dispositivo_id=pedido.dispositivo_id,
            tipo=pedido.tipo,
            token_qr=pedido.token_qr,
            funciones_activas=tuple(pedido.funciones_activas),
            ocurrida_en=pedido.ocurrida_en,
            hlc=pedido.hlc,
        ),
    )


@router.get("/sedes/{sede_id}/aforo")
async def aforo(
    sede_id: UUID, usuario: VeAforo, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.aforo_de_sede(sesion, usuario, sede_id, request.app.state.reloj.ahora())


@router.get("/sedes/{sede_id}/lectores")
async def lectores(
    sede_id: UUID, usuario: VeLectores, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.lectores_de_sede(
        sesion, usuario, sede_id, request.app.state.reloj.ahora()
    )
