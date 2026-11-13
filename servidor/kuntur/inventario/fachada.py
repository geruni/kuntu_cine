"""Inventario: lo unico que otros modulos (y ``principal``) importan de aqui.

Por ahora solo el alta de ``asiento_funcion`` al crear funciones (E06 §3, T-011); apartados,
regla del asiento aislado y sugerencias llegan con sus tareas (T-018 y siguientes).
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.inventario import repositorio


async def crear_asientos_de_funciones(
    sesion: AsyncSession, funciones: list[Any], ahora: datetime
) -> None:
    """Una fila ``libre`` por asiento activo de la sala. ``funciones``: ``FuncionCreada``."""
    pares = [(f.funcion_id, a) for f in funciones for a in f.asiento_ids]
    await repositorio.insertar_libres(sesion, [p[0] for p in pares], [p[1] for p in pares], ahora)
