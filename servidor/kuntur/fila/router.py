"""Rutas de la fila y de las preventas (E07 §5)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AwareDatetime, Field

from kuntur.antifraude import fachada as antifraude
from kuntur.cuentas.fachada import PUBLICA, Cliente, Usuario, requiere
from kuntur.fila import preventas, servicio
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(tags=["fila"])

CACHE_ESTADO_SEG = 1  # E07 §5 [cache 1 s]


def _contexto(request: Request) -> tuple[Any, Any]:
    estado = request.app.state
    return estado.redis, estado.reloj.ahora()


@router.post("/filas/{ambito}/turnos")
async def pedir_turno(
    ambito: str, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    # E09 §13: 6 por cuenta por minuto (antes de tocar la fila).
    await antifraude.verificar_limite("turno", usuario.cuenta_id)
    redis, ahora = _contexto(request)
    return await servicio.unirse(sesion, redis, ambito, usuario.cuenta_id, ahora)


@router.get("/filas/{ambito}/turnos/mio")
async def mi_turno(
    ambito: str, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    return await servicio.mio(sesion, redis, ambito, usuario.cuenta_id, ahora)


@router.delete("/filas/{ambito}/turnos/mio", status_code=204)
async def dejar_turno(
    ambito: str, usuario: Cliente, request: Request, sesion: SesionBD
) -> Response:
    redis, _ = _contexto(request)
    await servicio.salir(sesion, redis, ambito, usuario.cuenta_id)
    return Response(status_code=204)


@router.get("/filas/{ambito}/estado", openapi_extra=PUBLICA)
async def estado_fila(
    ambito: str, request: Request, respuesta: Response, sesion: SesionBD
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    resultado = await servicio.estado(sesion, redis, ambito, ahora)
    respuesta.headers["Cache-Control"] = f"public, max-age={CACHE_ESTADO_SEG}"  # E07 §1
    return resultado


# --- preventas (E07 §5, RF-GER-10) ----------------------------------------------------------

AdminPreventas = Annotated[Usuario, Depends(requiere("preventa.administrar"))]

# Rangos de E06 §6 (los CHECK de la tabla).
Ritmo = Annotated[int, Field(ge=1, le=5000)]
MaxCompra = Annotated[int, Field(ge=1, le=10)]
MaxCuenta = Annotated[int, Field(ge=1, le=2_147_483_647)]  # E06 §6: >= 1 (tope: integer)
Nombre = Annotated[str, Field(min_length=1, max_length=120)]


class PedidoPreventa(EsquemaEntrada):
    pelicula_id: UUID
    nombre: Nombre
    inicia_en: AwareDatetime
    ritmo_admision_por_min: Ritmo
    max_asientos_por_compra: MaxCompra
    max_asientos_por_cuenta: MaxCuenta
    funcion_ids: list[UUID] = Field(min_length=1, max_length=1000)


class CambioPreventa(EsquemaEntrada):
    pelicula_id: UUID | None = None
    nombre: Nombre | None = None
    inicia_en: AwareDatetime | None = None
    ritmo_admision_por_min: Ritmo | None = None
    max_asientos_por_compra: MaxCompra | None = None
    max_asientos_por_cuenta: MaxCuenta | None = None
    funcion_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=1000)


class PedidoRitmo(EsquemaEntrada):
    ritmo_admision_por_min: Ritmo


@router.get("/admin/preventas")
async def listar_preventas(_: AdminPreventas, sesion: SesionBD) -> dict[str, Any]:
    return {"items": await preventas.listar(sesion)}


@router.post("/admin/preventas", status_code=201)
async def crear_preventa(
    pedido: PedidoPreventa, usuario: AdminPreventas, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    nueva = preventas.PreventaNueva(
        pelicula_id=pedido.pelicula_id,
        nombre=pedido.nombre,
        inicia_en=pedido.inicia_en,
        ritmo_admision_por_min=pedido.ritmo_admision_por_min,
        max_asientos_por_compra=pedido.max_asientos_por_compra,
        max_asientos_por_cuenta=pedido.max_asientos_por_cuenta,
        funcion_ids=tuple(pedido.funcion_ids),
    )
    return await preventas.crear(sesion, redis, usuario, nueva, ahora)


@router.patch("/admin/preventas/{preventa_id}")
async def modificar_preventa(
    preventa_id: UUID,
    pedido: CambioPreventa,
    usuario: AdminPreventas,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    cambios = {c: getattr(pedido, c) for c in pedido.model_fields_set}
    nulos = [c for c, v in cambios.items() if v is None]
    if nulos:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Campos que no admiten null.",
            errores=[{"campo": c, "mensaje": "No puede ser null"} for c in nulos],
        )
    redis, ahora = _contexto(request)
    return await preventas.modificar(sesion, redis, usuario, preventa_id, cambios, ahora)


@router.put("/admin/preventas/{preventa_id}/ritmo")
async def cambiar_ritmo(
    preventa_id: UUID,
    pedido: PedidoRitmo,
    usuario: AdminPreventas,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    return await preventas.cambiar_ritmo(
        sesion, redis, usuario, preventa_id, pedido.ritmo_admision_por_min, ahora
    )


@router.post("/admin/preventas/{preventa_id}/cierre")
async def cerrar_preventa(
    preventa_id: UUID, usuario: AdminPreventas, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    return await preventas.cerrar(sesion, redis, usuario, preventa_id, ahora)
