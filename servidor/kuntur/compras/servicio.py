"""Apartados por la API (E07 §6; E09 §4.1). La compra y el pago estan en ``flujo``.

Aqui se junta lo que ``inventario`` no puede ver por estar mas abajo (E03 §4): la venta del canal
(``catalogo``), el pase de la fila (``fila``) y, despues del ``COMMIT``, el aviso en vivo y la
extension del cupo de la fila.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.antifraude import fachada as antifraude
from kuntur.caja import fachada as caja
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import dominio, flujo, repositorio
from kuntur.cuentas.fachada import Usuario, exigir_permiso
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio


@dataclass
class Posterior:
    """Lo que se hace despues del ``COMMIT`` (E03 §7.6): avisos en vivo y cupo de la fila."""

    canal: str | None = None
    cambios: list[dict[str, Any]] = field(default_factory=list)
    cupo: tuple[str, UUID, datetime] | None = None  # (ambito, cuenta, hasta)
    compra: dict[str, Any] | None = None  # compra.actualizada


async def _funcion(sesion: AsyncSession, funcion_id: UUID) -> Any:
    funcion = await catalogo.obtener_funcion(sesion, funcion_id)
    if funcion is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    return funcion


async def _limites(
    sesion: AsyncSession, funcion: Any, cuenta_id: UUID | None
) -> inventario.LimitesPreventa | None:
    """E09 §3 reglas 1 y 2 en una preventa viva. Con cuenta, cuenta sus entradas vivas y sus
    asientos apartados (activos o en una compra sin emitir) en las funciones de la misma pelicula
    con preventa (CB-39).

    Compras concurrentes de la misma cuenta: un candado de transaccion por (cuenta, pelicula) hace
    que la segunda cuente lo que aparto la primera. Se toma antes que cualquier otro bloqueo (el
    orden de E03 §8 empieza despues) y solo lo toma ``apartar``, asi que no forma ciclos."""
    lim = await fila.limites_de_preventa(sesion, funcion.preventa_id)
    if lim is None:
        return None
    if cuenta_id is None:
        return inventario.LimitesPreventa(lim.max_asientos_por_compra)
    await repositorio.candado_cuenta_pelicula(sesion, cuenta_id, lim.pelicula_id)
    funciones = await catalogo.funciones_con_preventa_de_pelicula(sesion, lim.pelicula_id)
    ya = await entradas.vivas_de_cuenta(
        sesion, cuenta_id, funciones
    ) + await inventario.asientos_apartados_de_cuenta(sesion, cuenta_id, funciones)
    return inventario.LimitesPreventa(lim.max_asientos_por_compra, lim.max_asientos_por_cuenta, ya)


async def apartar(
    sesion: AsyncSession,
    redis: Any,
    usuario: Usuario,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    ahora: datetime,
) -> tuple[dict[str, Any], Posterior]:
    funcion = await _funcion(sesion, funcion_id)
    if not usuario.es_cliente:
        return await _apartar_en_taquilla(sesion, usuario, funcion, asiento_ids, ahora)
    # E09 §4.1: primero la venta del canal, despues el pase.
    if not catalogo.dominio.venta_web_abierta(funcion.estado, funcion.inicia_en, ahora):
        raise ErrorDeNegocio("VENTA_CERRADA")
    ambito = await fila.ambito_de(sesion, funcion.preventa_id)
    await fila.exigir_pase(redis, ambito, usuario.cuenta_id, ahora)
    await antifraude.verificar_limite("apartar", usuario.cuenta_id)
    resultado = await inventario.apartar(
        sesion,
        funcion,
        asiento_ids,
        inventario.Titular("web", cuenta_id=usuario.cuenta_id),
        ambito,
        ahora,
        await _limites(sesion, funcion, usuario.cuenta_id),
    )
    gracia = await parametros.valor(sesion, "pago_gracia_seg")
    posterior = Posterior(
        canal=f"funcion:{funcion.id}",
        cambios=[c.a_json() for c in resultado.cambios],
        cupo=(ambito, usuario.cuenta_id, resultado.vence_en + timedelta(seconds=gracia)),
    )
    return resultado.apartado, posterior


async def _apartar_en_taquilla(
    sesion: AsyncSession,
    usuario: Usuario,
    funcion: Any,
    asiento_ids: Sequence[UUID],
    ahora: datetime,
) -> tuple[dict[str, Any], Posterior]:
    """``taquilla.vender`` de la sede de la funcion (leida de la base), ventana de RN-06 y turno de
    caja abierto (E09 §4.1). Sin pase ni cupo de la fila: el cajero no hace cola. Las reglas de
    asientos son las mismas que en la web (``inventario.apartar``)."""
    exigir_permiso(usuario, "taquilla.vender", funcion.sede_id)
    hasta = await parametros.valor(sesion, "taquilla_venta_hasta_min")
    if not catalogo.dominio.venta_taquilla_abierta(funcion.estado, funcion.inicia_en, ahora, hasta):
        raise ErrorDeNegocio("VENTA_CERRADA")
    turno = await caja.exigir_turno(sesion, usuario)
    resultado = await inventario.apartar(
        sesion,
        funcion,
        asiento_ids,
        inventario.Titular("taquilla", turno_caja_id=turno.id),
        await fila.ambito_de(sesion, funcion.preventa_id),
        ahora,
        await _limites(sesion, funcion, None),
    )
    posterior = Posterior(
        canal=f"funcion:{funcion.id}", cambios=[c.a_json() for c in resultado.cambios]
    )
    return resultado.apartado, posterior


async def _propio(sesion: AsyncSession, usuario: Usuario, apartado_id: UUID) -> Any:
    """Un apartado ajeno no existe para quien lo pide (V01 §5). El de taquilla es del cajero
    cuyo turno lo creo, con ``taquilla.vender`` de la sede de la funcion."""
    ap = await inventario.apartado_de(sesion, apartado_id)
    if usuario.es_cliente:
        if ap is None or ap.cuenta_id is None or ap.cuenta_id != usuario.cuenta_id:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese apartado.")
        return ap
    funcion = None if ap is None else await _funcion(sesion, ap.funcion_id)
    exigir_permiso(
        usuario, "taquilla.vender", usuario.sede_id if funcion is None else funcion.sede_id
    )
    turno = (
        None
        if ap is None or ap.turno_caja_id is None
        else await caja.turno(sesion, ap.turno_caja_id)
    )
    if turno is None or turno.cajero_id != usuario.cuenta_id:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese apartado.")
    return ap


async def obtener(sesion: AsyncSession, usuario: Usuario, apartado_id: UUID) -> dict[str, Any]:
    return await inventario.vista_apartado(sesion, await _propio(sesion, usuario, apartado_id))


async def cancelar(
    sesion: AsyncSession, usuario: Usuario, apartado_id: UUID, ahora: datetime
) -> Posterior:
    """``DELETE /apartados/{id}``: libera de inmediato. Si habia compra ``iniciada`` sin pago en
    proceso, pasa a ``expirada``; con un pago en proceso (o ya cobrada) responde
    ``ESTADO_INVALIDO`` (E07 §6, E05 §2.3)."""
    ap = await _propio(sesion, usuario, apartado_id)
    # Orden de bloqueo: compra → apartado (liberar_apartado bloquea el apartado).
    compra = await repositorio.de_apartado(sesion, ap.id, bloquear=True)
    if compra is not None:
        intentos = await pagos.intentos_de_compra(sesion, compra.id)
        if compra.estado == "cobrada" or any(i.estado == "en_proceso" for i in intentos):
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Hay un pago en proceso.")
    cambios = await inventario.liberar_apartado(sesion, ap.id, "cancelado", ahora)
    if cambios is None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "El apartado ya no esta activo.")
    posterior = Posterior(canal=f"funcion:{ap.funcion_id}", cambios=[c.a_json() for c in cambios])
    if compra is not None and await repositorio.pasar(
        sesion,
        compra.id,
        "iniciada",
        "expirada",
        ahora,
        motivo_fin=dominio.MOTIVO_APARTADO_CANCELADO,
    ):
        await outbox.publicar(
            sesion,
            "compra.expirada",
            compra.id,
            {
                "compra_id": str(compra.id),
                "cuenta_id": None if compra.cuenta_id is None else str(compra.cuenta_id),
                "motivo": dominio.MOTIVO_APARTADO_CANCELADO,
            },
            ahora=ahora,
        )
        posterior.compra = flujo.actualizada(
            compra.id, "expirada", None, dominio.MOTIVO_APARTADO_CANCELADO
        )
    return posterior


# --- fuentes de antifraude (E03 §7.3; T-043) ------------------------------------------------

# Una compra recibe sus intentos mientras esta 'iniciada' (minutos), pero la conciliacion puede
# resolver un intento horas despues: se miran las compras de un dia antes de la ventana.
MARGEN_RECHAZOS = timedelta(days=1)


async def rechazos_de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, desde: datetime
) -> list[antifraude.Rechazo]:
    """R2 y R5: intentos rechazados de las compras de la cuenta resueltos despues de ``desde``."""
    ids = await repositorio.con_rechazos_de_cuenta(sesion, cuenta_id, desde - MARGEN_RECHAZOS)
    return [
        antifraude.Rechazo(huella, resuelto_en)
        for huella, resuelto_en in await pagos.rechazados_de_compras(sesion, ids, desde)
    ]


async def completadas_desde(sesion: AsyncSession, cuenta_id: UUID, desde: datetime) -> int:
    """R3."""
    return await repositorio.completadas_desde(sesion, cuenta_id, desde)
