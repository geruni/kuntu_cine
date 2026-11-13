"""Rutas de la cartelera (E07 §4): publicas, salvo el mapa y las sugerencias (cliente con pase o
taquilla)."""

from datetime import date, time
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field

from kuntur.cartelera import mapa as mapa_funcion
from kuntur.cartelera import servicio
from kuntur.catalogo.fachada import dominio as catalogo
from kuntur.cuentas.fachada import PUBLICA, ConSesion
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.dinero import desde_texto
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(tags=["cartelera"])

Formato = Literal["2D", "3D"]
Idioma = Literal["doblada", "subtitulada"]


def _cache(respuesta: Response, segundos: int) -> None:
    respuesta.headers["Cache-Control"] = f"public, max-age={segundos}"  # E07 §1


def _contexto(request: Request) -> tuple[Any, Any]:
    estado = request.app.state
    return estado.redis, estado.reloj.ahora()


@router.get("/sedes", openapi_extra=PUBLICA)
async def sedes(request: Request, respuesta: Response, sesion: SesionBD) -> dict[str, Any]:
    redis, _ = _contexto(request)
    _cache(respuesta, 300)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis, "sedes", {}, 300, lambda: servicio.sedes(sesion)
    )
    return resultado


@router.get("/cartelera", openapi_extra=PUBLICA)
async def cartelera(
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    sede_id: UUID,
    fecha: date | None = None,
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    dia = fecha or ahora.astimezone(catalogo.ZONA).date()
    _cache(respuesta, 30)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis,
        "cartelera",
        {"sede": sede_id, "fecha": dia},
        30,
        lambda: servicio.cartelera(sesion, sede_id, dia, ahora),
    )
    return resultado


@router.get("/peliculas", openapi_extra=PUBLICA)
async def peliculas(
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> dict[str, Any]:
    redis, _ = _contexto(request)
    _cache(respuesta, 30)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis, "peliculas", {"q": q}, 30, lambda: servicio.peliculas(sesion, q)
    )
    return resultado


@router.get("/peliculas/{pelicula_id}", openapi_extra=PUBLICA)
async def ficha(
    pelicula_id: UUID,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    sede_id: UUID | None = None,
    fecha: date | None = None,
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    _cache(respuesta, 30)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis,
        "ficha",
        {"pelicula": pelicula_id, "sede": sede_id, "fecha": fecha},
        30,
        lambda: servicio.ficha(sesion, pelicula_id, sede_id, fecha, ahora),
    )
    return resultado


@router.get("/funciones", openapi_extra=PUBLICA)
async def funciones(
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    q: Annotated[str | None, Query(max_length=100)] = None,
    pelicula_id: UUID | None = None,
    sede_id: UUID | None = None,
    fecha: date | None = None,
    hora_desde: time | None = None,
    hora_hasta: time | None = None,
    formato: Formato | None = None,
    idioma: Idioma | None = None,
    limite: Annotated[int, Query(ge=1, le=servicio.LIMITE_MAXIMO)] = servicio.LIMITE_POR_OMISION,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    filtros = {
        "q": q,
        "pelicula_id": pelicula_id,
        "sede_id": sede_id,
        "fecha": fecha,
        "hora_desde": hora_desde,
        "hora_hasta": hora_hasta,
        "formato": formato,
        "idioma": idioma,
        "limite": limite,
        "cursor": cursor,
    }
    _cache(respuesta, 30)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis, "funciones", filtros, 30, lambda: servicio.funciones(sesion, dict(filtros), ahora)
    )
    return resultado


@router.get("/funciones/{funcion_id}", openapi_extra=PUBLICA)
async def detalle(
    funcion_id: UUID, request: Request, respuesta: Response, sesion: SesionBD
) -> dict[str, Any]:
    redis, ahora = _contexto(request)
    _cache(respuesta, 10)
    resultado: dict[str, Any] = await servicio.en_cache(
        redis,
        "funcion",
        {"id": funcion_id},
        10,
        lambda: servicio.detalle(sesion, funcion_id, ahora),
    )
    return resultado


@router.get("/funciones/{funcion_id}/mapa")
async def mapa(
    funcion_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """Sin cache: cada lectura es el estado de este instante (E07 §4.2)."""
    redis, ahora = _contexto(request)
    return await mapa_funcion.mapa(sesion, redis, usuario, funcion_id, ahora)


class PedidoSugerencia(EsquemaEntrada):
    # El tope real es max_asientos_por_compra (LIMITE_ASIENTOS, como al apartar); aqui solo se
    # corta lo absurdo.
    cantidad: int = Field(le=100)
    preferencia: Literal["centro", "pasillo"]
    presupuesto: str | None = None  # monto de E07 §1, "18.50"


@router.post("/funciones/{funcion_id}/sugerencias")
async def sugerencias(
    funcion_id: UUID,
    pedido: PedidoSugerencia,
    usuario: ConSesion,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """No aparta: el cliente acepta con ``POST /apartados`` (E09 §14)."""
    redis, ahora = _contexto(request)
    presupuesto = (
        None if pedido.presupuesto is None else desde_texto(pedido.presupuesto, "presupuesto")
    )
    return await mapa_funcion.sugerencias(
        sesion,
        redis,
        usuario,
        funcion_id,
        pedido.cantidad,
        pedido.preferencia,
        presupuesto,
        ahora,
    )
