"""Administracion del catalogo (E07 §12, T-011). Cancelar y reprogramar (RF-OPE-02, T-041); los
bloqueos llegan con su tarea (RF-OPE-03)."""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from kuntur.catalogo import servicio
from kuntur.catalogo.dominio import ZONA
from kuntur.catalogo.esquemas import (
    CambioFuncion,
    CambioPelicula,
    CambioSala,
    CambioSede,
    PedidoAsientos,
    PedidoCancelacion,
    PedidoFuncion,
    PedidoPelicula,
    PedidoReprogramacion,
    PedidoSala,
    PedidoSede,
)
from kuntur.cuentas.fachada import ConSesion, Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(prefix="/admin", tags=["catalogo"])

AdminSedes = Annotated[Usuario, Depends(requiere("sede.administrar"))]
AdminPeliculas = Annotated[Usuario, Depends(requiere("pelicula.administrar"))]
AdminCatalogo = Annotated[Usuario, Depends(requiere("catalogo.administrar"))]
# La sede se mira en el servicio, con la de la funcion leida de la base (E10 §3 regla 2).
CancelaFunciones = Annotated[Usuario, Depends(requiere("funcion.cancelar"))]


def _ahora(request: Request) -> Any:
    return request.app.state.reloj.ahora()


def _cambios(pedido: Any) -> dict[str, Any]:
    """Los campos enviados; ``null`` no borra nada en estos recursos."""
    cambios = {c: getattr(pedido, c) for c in pedido.model_fields_set}
    nulos = [c for c, v in cambios.items() if v is None]
    if nulos:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Campos que no admiten null.",
            errores=[{"campo": c, "mensaje": "No puede ser null"} for c in nulos],
        )
    return cambios


# --- sedes -------------------------------------------------------------------------------


@router.get("/sedes")
async def listar_sedes(_: AdminSedes, sesion: SesionBD) -> dict[str, Any]:
    return {"items": await servicio.listar_sedes(sesion)}


@router.post("/sedes", status_code=201)
async def crear_sede(
    pedido: PedidoSede, usuario: AdminSedes, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    datos = pedido.model_dump(exclude={"activa"})
    return await servicio.crear_sede(sesion, usuario, datos, _ahora(request))


@router.patch("/sedes/{sede_id}")
async def modificar_sede(
    sede_id: UUID, pedido: CambioSede, usuario: AdminSedes, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.modificar_sede(
        sesion, usuario, sede_id, _cambios(pedido), _ahora(request)
    )


# --- peliculas ---------------------------------------------------------------------------


@router.get("/peliculas")
async def listar_peliculas(_: AdminPeliculas, sesion: SesionBD) -> dict[str, Any]:
    return {"items": await servicio.listar_peliculas(sesion)}


@router.post("/peliculas", status_code=201)
async def crear_pelicula(
    pedido: PedidoPelicula, _: AdminPeliculas, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.crear_pelicula(sesion, pedido.model_dump())


@router.patch("/peliculas/{pelicula_id}")
async def modificar_pelicula(
    pelicula_id: UUID, pedido: CambioPelicula, _: AdminPeliculas, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.modificar_pelicula(sesion, pelicula_id, _cambios(pedido))


# --- salas -------------------------------------------------------------------------------


@router.get("/salas")
async def listar_salas(
    usuario: AdminCatalogo, sesion: SesionBD, sede_id: UUID | None = None
) -> dict[str, Any]:
    return {"items": await servicio.listar_salas(sesion, usuario, sede_id)}


@router.post("/salas", status_code=201)
async def crear_sala(
    pedido: PedidoSala, usuario: AdminCatalogo, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.crear_sala(sesion, usuario, pedido.sede_id, pedido.numero, pedido.tipo)


@router.patch("/salas/{sala_id}")
async def modificar_sala(
    sala_id: UUID, pedido: CambioSala, usuario: AdminCatalogo, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.modificar_sala(sesion, usuario, sala_id, _cambios(pedido))


@router.put("/salas/{sala_id}/asientos")
async def reemplazar_asientos(
    sala_id: UUID, pedido: PedidoAsientos, usuario: AdminCatalogo, sesion: SesionBD
) -> dict[str, Any]:
    asientos = [a.model_dump() for a in pedido.asientos]
    return await servicio.reemplazar_asientos(sesion, usuario, sala_id, asientos)


# --- funciones ---------------------------------------------------------------------------


@router.get("/funciones")
async def listar_funciones(
    # catalogo.administrar (sede) o, solo para leer, preventa.administrar: gerencia arma una
    # preventa con funciones `programada`, que la cartelera publica no muestra (duda 298). El
    # permiso lo revisa el servicio, con la sede de la peticion o la del usuario.
    usuario: ConSesion,
    request: Request,
    sesion: SesionBD,
    sede_id: UUID | None = None,
    fecha: date | None = None,
) -> dict[str, Any]:
    ahora = _ahora(request)
    dia = fecha or ahora.astimezone(ZONA).date()
    return {"items": await servicio.listar_funciones(sesion, usuario, sede_id, dia, ahora)}


@router.post("/funciones", status_code=201)
async def crear_funcion(
    pedido: PedidoFuncion, usuario: AdminCatalogo, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.crear_funcion(sesion, usuario, pedido.model_dump(), _ahora(request))


@router.patch("/funciones/{funcion_id}")
async def modificar_funcion(
    funcion_id: UUID,
    pedido: CambioFuncion,
    usuario: AdminCatalogo,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.modificar_funcion(
        sesion, usuario, funcion_id, _cambios(pedido), _ahora(request)
    )


@router.post("/funciones/{funcion_id}/cancelacion", status_code=202)
async def cancelar_funcion(
    funcion_id: UUID,
    pedido: PedidoCancelacion,
    usuario: CancelaFunciones,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``202 {funcion_id, estado, compras_afectadas}``: avisos y opciones van en segundo plano."""
    return await servicio.cancelar_funcion(
        sesion, usuario, funcion_id, pedido.motivo, _ahora(request)
    )


@router.post("/funciones/{funcion_id}/reprogramacion", status_code=201)
async def reprogramar_funcion(
    funcion_id: UUID,
    pedido: PedidoReprogramacion,
    usuario: CancelaFunciones,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``201`` con la funcion nueva (S-20)."""
    return await servicio.reprogramar_funcion(
        sesion, usuario, funcion_id, pedido.model_dump(), _ahora(request)
    )
