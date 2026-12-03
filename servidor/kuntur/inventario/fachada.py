"""Inventario: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

Alta de ``asiento_funcion`` (T-011), apartar, liberar, expirar y el mapa (T-018). Sugerencias
(T-019); ``marcar_vendidos`` y lo que necesita la compra (T-023); los bloqueos (``bloquear``,
``desbloquear`` y su ruta) con T-042.
"""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.inventario import dominio, repositorio
from kuntur.inventario.servicio import (
    LOTE_EXPIRAR,
    MOTIVO_CORTESIA_PENDIENTE,
    AsientoCongelado,
    Cambio,
    LimitesPreventa,
    Resultado,
    Titular,
    activos_de_funcion,
    apartado_de,
    apartados_activos_de_turno,
    apartar,
    asientos_apartados_de_cuenta,
    asientos_congelados,
    bloquear,
    bloquear_asientos_de_apartado,
    bloquear_vendidos,
    desbloquear,
    disponibilidad,
    liberar_apartado,
    liberar_vendidos,
    mapa,
    marcar_vendidos,
    reasignar_entrada,
    sugerir,
    vencidos,
    vista_apartado,
)

__all__ = [
    "LOTE_EXPIRAR",
    "MOTIVO_CORTESIA_PENDIENTE",
    "AsientoCongelado",
    "Cambio",
    "LimitesPreventa",
    "Resultado",
    "Titular",
    "activos_de_funcion",
    "apartado_de",
    "apartados_activos_de_turno",
    "apartar",
    "asientos_apartados_de_cuenta",
    "asientos_congelados",
    "bloquear",
    "bloquear_asientos_de_apartado",
    "bloquear_vendidos",
    "bloquear_vendidos_sin_espera",
    "contar_apartados_activos",
    "crear_asientos_de_funciones",
    "desbloquear",
    "disponibilidad",
    "dominio",
    "liberar_apartado",
    "liberar_vendidos",
    "liberar_vendidos_de",
    "mapa",
    "marcar_vendidos",
    "ocupaciones",
    "reasignar_entrada",
    "sugerir",
    "vencidos",
    "vendidos",
    "vista_apartado",
]


async def crear_asientos_de_funciones(
    sesion: AsyncSession, funciones: list[Any], ahora: datetime
) -> None:
    """Una fila ``libre`` por asiento activo de la sala. ``funciones``: ``FuncionCreada``."""
    pares = [(f.funcion_id, a) for f in funciones for a in f.asiento_ids]
    await repositorio.insertar_libres(sesion, [p[0] for p in pares], [p[1] for p in pares], ahora)


async def contar_apartados_activos(sesion: AsyncSession, ahora: datetime) -> int:
    """``kc_apartados_activos`` (E11 §6.2)."""
    return await repositorio.contar_activos(sesion, ahora)


async def ocupaciones(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> dict[UUID, Decimal]:
    """``ocupacion_actual`` de E09 §2.1 por funcion: (apartados + vendidos) / (total − bloqueados);
    1 si no queda aforo. Una funcion sin asientos no aparece."""
    resultado: dict[UUID, Decimal] = {}
    for f in await repositorio.conteos(sesion, list(funcion_ids)):
        disponible = int(f.total) - int(f.bloqueados)
        resultado[f.funcion_id] = (
            Decimal(1) if disponible <= 0 else Decimal(int(f.ocupados)) / Decimal(disponible)
        )
    return resultado


async def bloquear_vendidos_sin_espera(
    sesion: AsyncSession, asientos: Sequence[tuple[UUID, UUID, UUID]]
) -> set[UUID]:
    """Bloquea (``FOR UPDATE SKIP LOCKED``, orden ``asiento_id``) los asientos vendidos de las
    ternas (funcion, asiento, entrada) y devuelve las entradas cuyos asientos quedaron
    bloqueados. Las demas las tiene otra transaccion: se dejan para despues (duda 159)."""
    return {f.entrada_id for f in await repositorio.bloquear_vendidos_sin_espera(sesion, asientos)}


async def liberar_vendidos_de(
    sesion: AsyncSession, asientos: Sequence[tuple[UUID, UUID, UUID]], ahora: datetime
) -> int:
    """``vendido → libre`` (``entrada_id`` nulo, ``version + 1``) de asientos ya bloqueados con
    ``bloquear_vendidos_sin_espera``. No publica ``asientos.cambiados``: quien llama decide."""
    return await repositorio.liberar_vendidos_de(sesion, asientos, ahora)


async def vendidos(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> dict[UUID, int]:
    """Asientos ``vendido`` por funcion (contados en SQL). Una funcion sin ninguno no aparece."""
    return {f.funcion_id: int(f.vendidos) for f in await repositorio.vendidos(sesion, funcion_ids)}
