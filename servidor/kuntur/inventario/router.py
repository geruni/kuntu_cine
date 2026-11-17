"""``POST/DELETE /admin/funciones/{id}/bloqueos`` (E07 §12; RF-OPE-03).

La ruta vive bajo ``/admin/funciones`` pero el estado es de ``asiento_funcion``: es de inventario
(E03 §5, ``bloquear/desbloquear``). La sede sale de la funcion leida de la base (E10 §3 regla 2) y
el cambio se avisa en ``funcion:<id>`` despues del ``COMMIT`` (E03 §7.6).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas.fachada import Usuario, exigir_sede, requiere
from kuntur.inventario import servicio
from kuntur.plataforma import bd
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada

PERMISO = "asiento.bloquear"
router = APIRouter(prefix="/admin/funciones", tags=["inventario"])
Operaciones = Annotated[Usuario, Depends(requiere(PERMISO))]


class PedidoBloqueo(EsquemaEntrada):
    asiento_ids: list[UUID] = Field(min_length=1, max_length=500)
    motivo: str = Field(min_length=3, max_length=200)

    @field_validator("motivo")
    @classmethod
    def _motivo(cls, v: str) -> str:
        v = v.strip()
        # El motivo de la cortesia masiva es del sistema: con el, ese bloqueo no se podria soltar
        # desde aqui (``desbloquear`` lo trataria como de una cortesia).
        if len(v) < 3 or v == servicio.MOTIVO_CORTESIA_PENDIENTE:
            raise ValueError("Escribe el motivo del bloqueo.")
        return v


class PedidoDesbloqueo(EsquemaEntrada):
    asiento_ids: list[UUID] = Field(min_length=1, max_length=500)


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


async def _funcion(sesion: AsyncSession, usuario: Usuario, funcion_id: UUID) -> Any:
    funcion = await catalogo.obtener_funcion(sesion, funcion_id)
    if funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    exigir_sede(usuario, PERMISO, funcion.sede_id)
    return funcion


def _avisar(request: Request, sesion: AsyncSession, funcion_id: UUID, cambios: list[Any]) -> None:
    vivo = request.app.state.vivo
    datos = {"cambios": [c.a_json() for c in cambios]}

    async def avisar() -> None:
        await vivo.publicar(f"funcion:{funcion_id}", "asientos.cambiados", datos)

    bd.al_confirmar(sesion, avisar)


def _respuesta(funcion_id: UUID, cambios: list[Any]) -> dict[str, Any]:
    return {"funcion_id": str(funcion_id), "asientos": [c.a_json() for c in cambios]}


@router.post("/{funcion_id}/bloqueos")
async def bloquear(
    funcion_id: UUID,
    pedido: PedidoBloqueo,
    usuario: Operaciones,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``200 {funcion_id, asientos: [{asiento_id, estado, version}]}``; ``ASIENTO_NO_DISPONIBLE``
    si alguno no esta ``libre`` (todo o nada)."""
    ahora = request.app.state.reloj.ahora()
    funcion = await _funcion(sesion, usuario, funcion_id)
    cambios = await servicio.bloquear(sesion, funcion.id, pedido.asiento_ids, pedido.motivo, ahora)
    await registrar(
        sesion,
        _actor(usuario),
        "asiento.bloqueado",
        "funcion",
        str(funcion.id),
        {"asiento_ids": sorted(str(c.asiento_id) for c in cambios), "motivo": pedido.motivo},
        ahora=ahora,
    )
    _avisar(request, sesion, funcion.id, cambios)
    return _respuesta(funcion.id, cambios)


@router.delete("/{funcion_id}/bloqueos")
async def desbloquear(
    funcion_id: UUID,
    pedido: PedidoDesbloqueo,
    usuario: Operaciones,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``bloqueado → libre``. ``ESTADO_INVALIDO`` si alguno no esta bloqueado por operaciones (los
    de una cortesia pendiente se sueltan al resolverla)."""
    ahora = request.app.state.reloj.ahora()
    funcion = await _funcion(sesion, usuario, funcion_id)
    cambios = await servicio.desbloquear(
        sesion, funcion.id, pedido.asiento_ids, ahora, de_cortesia=False
    )
    if cambios is None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Uno o mas asientos no estan bloqueados.")
    await registrar(
        sesion,
        _actor(usuario),
        "asiento.desbloqueado",
        "funcion",
        str(funcion.id),
        {"asiento_ids": sorted(str(c.asiento_id) for c in cambios)},
        ahora=ahora,
    )
    _avisar(request, sesion, funcion.id, cambios)
    return _respuesta(funcion.id, cambios)
