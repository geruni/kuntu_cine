"""Rutas de la fila (E07 §5). Las de preventas (``/admin/preventas``) llegan con T-037."""

from typing import Any

from fastapi import APIRouter, Request, Response

from kuntur.cuentas.fachada import PUBLICA, Cliente
from kuntur.fila import servicio
from kuntur.plataforma.bd import SesionBD

router = APIRouter(tags=["fila"])

CACHE_ESTADO_SEG = 1  # E07 §5 [cache 1 s]


def _contexto(request: Request) -> tuple[Any, Any]:
    estado = request.app.state
    return estado.redis, estado.reloj.ahora()


@router.post("/filas/{ambito}/turnos")
async def pedir_turno(
    ambito: str, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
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
