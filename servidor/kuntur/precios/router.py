"""``/admin/tipos-entrada`` y ``/admin/versiones-precios`` (E07 §13; RF-GER-01 a 08, 15)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.precios import servicio
from kuntur.precios.esquemas import (
    CambioTipoEntrada,
    PedidoBorrador,
    PedidoPublicacion,
    PedidoSimulacion,
    PedidoTipoEntrada,
    VersionEntrada,
)

router = APIRouter(prefix="/admin", tags=["precios"])

AdminPrecios = Annotated[Usuario, Depends(requiere("precio.administrar"))]


def _ahora(request: Request) -> Any:
    return request.app.state.reloj.ahora()


# --- tipos de entrada --------------------------------------------------------------------


@router.get("/tipos-entrada")
async def listar_tipos(_: AdminPrecios, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.listar_tipos(sesion)


@router.post("/tipos-entrada", status_code=201)
async def crear_tipo(
    pedido: PedidoTipoEntrada, usuario: AdminPrecios, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.crear_tipo(sesion, usuario, pedido.model_dump(), _ahora(request))


@router.put("/tipos-entrada/{codigo}")
async def modificar_tipo(
    codigo: str,
    pedido: CambioTipoEntrada,
    usuario: AdminPrecios,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.modificar_tipo(
        sesion, usuario, codigo, pedido.model_dump(), _ahora(request)
    )


# --- versiones ---------------------------------------------------------------------------


@router.get("/versiones-precios")
async def listar_versiones(_: AdminPrecios, request: Request, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.listar_versiones(sesion, _ahora(request))


@router.post("/versiones-precios", status_code=201)
async def crear_borrador(
    pedido: PedidoBorrador, usuario: AdminPrecios, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.crear_borrador(
        sesion, usuario, pedido.basada_en_id, pedido.nota, _ahora(request)
    )


@router.get("/versiones-precios/{version_id}")
async def obtener_version(version_id: UUID, _: AdminPrecios, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.obtener_version(sesion, version_id)


@router.put("/versiones-precios/{version_id}")
async def guardar_version(
    version_id: UUID, pedido: VersionEntrada, _: AdminPrecios, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.guardar_version(sesion, version_id, pedido)


@router.post("/versiones-precios/{version_id}/simulacion")
async def simular(
    version_id: UUID,
    pedido: PedidoSimulacion,
    _: AdminPrecios,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.simular(sesion, version_id, pedido.semana_inicio, _ahora(request))


@router.post(
    "/versiones-precios/{version_id}/publicacion",
    responses={202: {"description": "REQUIERE_APROBACION: queda pendiente de otro gerente"}},
)
async def publicar(
    version_id: UUID,
    pedido: PedidoPublicacion,
    usuario: AdminPrecios,
    request: Request,
    sesion: SesionBD,
) -> JSONResponse:
    estado, cuerpo = await servicio.publicar(
        sesion, usuario, version_id, pedido.vigente_desde, pedido.vigente_hasta, _ahora(request)
    )
    return JSONResponse(cuerpo, status_code=estado)
