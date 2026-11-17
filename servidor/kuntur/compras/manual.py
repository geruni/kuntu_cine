"""Reembolso manual de finanzas (RF-FIN-02; E07 §14; E09 §5.8; CA-RF-FIN-02-1).

``POST /admin/reembolsos-manuales`` **[idem]** ``{compra_id, entrada_ids?, monto?, motivo_texto}``.
Lo que E07 no fija se resolvio asi (duda 94 de la verificadora; dudas 305 y 306):

- Con ``entrada_ids`` y sin ``monto``, se devuelve la suma de sus precios; esas entradas quedan
  ``anulada`` (motivo ``reembolso``) y sus asientos ``libre`` (RN-30), como al cancelar.
- Con ``monto`` y sin ``entrada_ids``, es un reembolso parcial que no anula entradas.
- Con los dos, se anulan las entradas y se devuelve ``monto``. Sin ninguno → ``VALIDACION``.
- Solo una compra ``completada``; solo entradas ``vigente`` de esa compra.
- La clave del cliente se guarda en el propio reembolso (``manual:<Idempotency-Key>``, E03
  §7.5). Misma clave y mismo cuerpo → el mismo reembolso, sin repetir nada; misma clave y otro
  cuerpo → ``IDEMPOTENCIA_CONFLICTO``.
- La auditoria ``reembolso.creado`` lleva al actor de finanzas (no al sistema).

Orden de bloqueo: ``compra`` → ``asiento_funcion`` (por ``asiento_id``) → ``entrada`` →
``intento_pago``. No se llama a la pasarela: el reembolso queda ``pendiente`` y lo envia
``procesar_reembolsos`` con su ``id`` como clave (un reintento usa la misma).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import fachada as auditoria
from kuntur.compras import repositorio
from kuntur.compras.flujo import Avisos
from kuntur.cuentas.fachada import Usuario
from kuntur.entradas import fachada as entradas
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.dinero import desde_texto
from kuntur.plataforma.errores import ErrorDeNegocio

MOTIVO = "manual_reclamo"  # E06 §7
MOTIVO_MIN = 10  # E07 §14
MOTIVO_MAX = 500


@dataclass(frozen=True)
class PedidoManual:
    compra_id: UUID
    entrada_ids: list[UUID] | None
    monto: str | None
    motivo_texto: str | None


def _invalido(campo: str, mensaje: str, detalle: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", detalle, errores=[{"campo": campo, "mensaje": mensaje}])


def _motivo(texto: str | None) -> str:
    motivo = (texto or "").strip()
    if len(motivo) < MOTIVO_MIN:
        raise _invalido(
            "motivo_texto",
            f"Al menos {MOTIVO_MIN} caracteres",
            "Escribe el motivo del reembolso (al menos 10 caracteres).",
        )
    return motivo


def _monto(texto: str | None) -> int | None:
    if texto is None:
        return None
    centimos = desde_texto(texto, "monto")
    if centimos <= 0:
        raise _invalido("monto", "Debe ser mayor que cero", "El monto debe ser mayor que cero.")
    return centimos


async def _repetido(
    sesion: AsyncSession,
    previo: pagos.Reembolso,
    pedido: PedidoManual,
    motivo: str,
    monto: int | None,
) -> dict[str, Any]:
    """Misma clave: el mismo reembolso si el cuerpo es el mismo; si no, conflicto."""
    mismas = await pagos.entradas_de_reembolso(sesion, previo.id)
    igual = (
        previo.compra_id == pedido.compra_id
        and previo.motivo_texto == motivo
        and mismas == set(pedido.entrada_ids or [])
        and (monto is None or monto == previo.monto_centimos)
    )
    if not igual:
        raise ErrorDeNegocio("IDEMPOTENCIA_CONFLICTO")
    return pagos.vista_reembolso_finanzas(previo)


async def reembolsar(
    sesion: AsyncSession, usuario: Usuario, pedido: PedidoManual, clave: UUID, ahora: datetime
) -> tuple[dict[str, Any], Avisos]:
    motivo = _motivo(pedido.motivo_texto)
    monto = _monto(pedido.monto)
    pedidas = list(dict.fromkeys(pedido.entrada_ids or []))
    if not pedidas and monto is None:
        raise _invalido(
            "entrada_ids",
            "Indica las entradas o el monto",
            "Indica las entradas que se devuelven o el monto.",
        )
    clave_natural = f"manual:{clave}"
    compra = await repositorio.obtener(sesion, pedido.compra_id, bloquear=True)
    # Despues de bloquear la compra: un reintento simultaneo ve el reembolso del primero.
    previo = await pagos.reembolso_por_clave(sesion, clave_natural)
    if previo is not None:
        return await _repetido(sesion, previo, pedido, motivo, monto), Avisos()
    if compra is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa compra.")
    if compra.estado != "completada":
        raise ErrorDeNegocio("ESTADO_INVALIDO", f"La compra esta {compra.estado}.")
    aprobado = next(
        (i for i in await pagos.intentos_de_compra(sesion, compra.id) if i.estado == "aprobado"),
        None,
    )
    if aprobado is None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La compra no tiene un pago aprobado.")

    avisos = Avisos()
    anuladas: list[UUID] = []
    if pedidas:
        propias = {e.id: e for e in await entradas.de_compra(sesion, compra.id)}
        ajenas = [str(e) for e in pedidas if e not in propias]
        if ajenas:
            raise ErrorDeNegocio(
                "VALIDACION",
                "Alguna entrada no es de esta compra.",
                errores=[{"campo": "entrada_ids", "mensaje": "No es de la compra"}],
            )
        no_vigentes = [e for e in pedidas if propias[e].estado != "vigente"]
        if no_vigentes:
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se devuelven entradas vigentes.")
        por_funcion: dict[UUID, list[UUID]] = {}
        for e in pedidas:
            por_funcion.setdefault(propias[e].funcion_id, []).append(e)
        for funcion_id in sorted(por_funcion):
            await inventario.bloquear_vendidos(sesion, funcion_id, por_funcion[funcion_id])
        anuladas = await entradas.anular(sesion, pedidas, "reembolso", ahora)
        if len(anuladas) != len(pedidas):
            # Alguna cambio entre la lectura y el bloqueo: todo o nada (ROLLBACK).
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Una entrada cambio de estado.")
        for funcion_id in sorted(por_funcion):
            cambios = await inventario.liberar_vendidos(
                sesion, funcion_id, por_funcion[funcion_id], ahora
            )
            avisos.asientos_de(funcion_id, cambios)
        if monto is None:
            monto = sum(propias[e].precio_centimos for e in pedidas)
    assert monto is not None  # noqa: S101 (sin entradas, monto es obligatorio)

    try:
        reembolso_id = await pagos.solicitar_reembolso(
            sesion,
            aprobado.id,
            monto,
            MOTIVO,
            anuladas,
            clave_natural,
            ahora,
            solicitado_por=usuario.cuenta_id,
            motivo_texto=motivo,
            actor=auditoria.Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id),
        )
    except pagos.ReembolsoExcedido:
        raise _invalido(
            "monto",
            "Mayor que el saldo reembolsable",
            "El monto supera lo que queda por devolver de la compra.",
        ) from None
    hecho = await pagos.reembolso(sesion, reembolso_id)
    assert hecho is not None  # noqa: S101
    return pagos.vista_reembolso_finanzas(hecho), avisos
