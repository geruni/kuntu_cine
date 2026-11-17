"""Mapa de una funcion, sugerencias y acceso a su canal en vivo (E07 §4, §4.2; E08 §3.1).

Quien puede verlo: un cliente con pase vigente para el ambito de la funcion, o el personal con
``taquilla.vender`` de la sede de la funcion (la sede se lee de la base, E10 §3). Sin pase, tambien
el cliente con una opcion de cancelacion pendiente de una funcion de la misma pelicula: el cambio
de funcion se elige "sin exigir pase" (E09 §8) y sin mapa no puede elegir asientos (duda 251).
Solo el mapa (no las sugerencias ni el canal) lo ve tambien quien bloquea asientos o emite
cortesias en la sede de la funcion: sin el mapa no tiene los ``asiento_ids`` (duda 299).
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.cuentas.fachada import Usuario, alcance_de, exigir_permiso
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj
from kuntur.plataforma.vivo import Autorizador, IdentidadVivo

# Permisos del personal que, ademas de taquilla.vender, leen el mapa (duda 299).
PERMISOS_MAPA_GESTION = ("asiento.bloquear", "cortesia.emitir")


async def _exigir_acceso(
    sesion: AsyncSession, redis: Any, usuario: Usuario, funcion: Any, ahora: datetime
) -> None:
    if usuario.es_cliente:
        ambito = await fila.ambito_de(sesion, funcion.preventa_id)
        await _pase_o_cambio(sesion, redis, ambito, usuario, funcion, ahora)
    else:
        exigir_permiso(usuario, "taquilla.vender", funcion.sede_id)


async def _pase_o_cambio(
    sesion: AsyncSession, redis: Any, ambito: str, usuario: Usuario, funcion: Any, ahora: datetime
) -> None:
    try:
        await fila.exigir_pase(redis, ambito, usuario.cuenta_id, ahora)
    except ErrorDeNegocio:
        if not await compras.puede_cambiarse_a(
            sesion, usuario.cuenta_id, funcion.pelicula_id, ahora
        ):
            raise


async def mapa(
    sesion: AsyncSession, redis: Any, usuario: Usuario, funcion_id: UUID, ahora: datetime
) -> dict[str, Any]:
    funcion = await catalogo.obtener_funcion(sesion, funcion_id)
    if funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    administra = next(
        (p for p in PERMISOS_MAPA_GESTION if not usuario.es_cliente and alcance_de(usuario, p)),
        None,
    )
    if administra is not None:
        exigir_permiso(usuario, administra, funcion.sede_id)
    else:
        await _exigir_acceso(sesion, redis, usuario, funcion, ahora)
    cuenta = usuario.cuenta_id if usuario.es_cliente else None
    return await inventario.mapa(sesion, funcion, cuenta, ahora)


async def sugerencias(
    sesion: AsyncSession,
    redis: Any,
    usuario: Usuario,
    funcion_id: UUID,
    cantidad: int,
    preferencia: Literal["centro", "pasillo"],
    presupuesto_centimos: int | None,
    ahora: datetime,
) -> dict[str, Any]:
    """E07 §4: "igual que el mapa" en el acceso."""
    funcion = await catalogo.obtener_funcion(sesion, funcion_id)
    if funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    await _exigir_acceso(sesion, redis, usuario, funcion, ahora)
    return await inventario.sugerir(
        sesion, funcion, cantidad, preferencia, presupuesto_centimos, ahora
    )


def autorizador_funcion(bd: BaseDatos, redis: Any, reloj: Reloj) -> Autorizador:
    """``funcion:<id>`` (E08 §3.1): ``PASE_REQUERIDO`` o ``SIN_PERMISO``."""

    async def autorizar(identidad: IdentidadVivo, funcion_id: str) -> None:
        usuario = identidad.datos
        if not isinstance(usuario, Usuario):
            raise ErrorDeNegocio("SIN_PERMISO")
        async with bd.transaccion() as sesion:
            funcion = await catalogo.obtener_funcion(sesion, UUID(funcion_id))
            if funcion is None:
                raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
            ambito = await fila.ambito_de(sesion, funcion.preventa_id)
            if usuario.es_cliente:
                await _pase_o_cambio(sesion, redis, ambito, usuario, funcion, reloj.ahora())
        if not usuario.es_cliente:
            exigir_permiso(usuario, "taquilla.vender", funcion.sede_id)

    return autorizar
