"""``/yo/entradas``, ``/entradas/{id}`` y ``/entradas/llaves-publicas`` (E07 §7)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from kuntur.cuentas.fachada import PUBLICA, Cliente, ConSesion, exigir_permiso
from kuntur.entradas import servicio
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(tags=["entradas"])

CACHE_LLAVES_SEG = 300  # E07 §7


def _cifrador(request: Request) -> Any:
    return request.app.state.cifrador_entradas


# Antes de /entradas/{entrada_id}: si no, "llaves-publicas" se tomaria como un id.
@router.get("/entradas/llaves-publicas", openapi_extra=PUBLICA)
async def llaves_publicas(
    request: Request, respuesta: Response, sesion: SesionBD
) -> dict[str, Any]:
    respuesta.headers["Cache-Control"] = f"public, max-age={CACHE_LLAVES_SEG}"  # E07 §1
    return await servicio.llaves_publicas(
        sesion, _cifrador(request), request.app.state.reloj.ahora()
    )


@router.get("/yo/entradas")
async def mis_entradas(
    usuario: Cliente,
    request: Request,
    sesion: SesionBD,
    estado: Annotated[servicio.EstadoEntrada | None, Query()] = None,
) -> dict[str, Any]:
    return await servicio.de_cuenta(
        sesion, _cifrador(request), usuario.cuenta_id, estado, request.app.state.reloj.ahora()
    )


@router.get("/entradas/{entrada_id}")
async def entrada(
    entrada_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """Dueno, o ``taquilla.vender`` de la sede de la funcion (RF-TAQ-03). La sede se lee de la
    base. Para un cliente, una entrada ajena no existe (V01 §5)."""
    hallada = await servicio.una(
        sesion, _cifrador(request), entrada_id, request.app.state.reloj.ahora()
    )
    if usuario.es_cliente:
        if hallada is None or hallada[0].cuenta_id != usuario.cuenta_id:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa entrada.")
        return hallada[2]
    if hallada is None:
        # Sin sede que mirar: se exige al menos el permiso, para no revelar que no existe.
        exigir_permiso(usuario, "taquilla.vender", usuario.sede_id)
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa entrada.")
    exigir_permiso(usuario, "taquilla.vender", hallada[1].sede_id)
    return hallada[2]
