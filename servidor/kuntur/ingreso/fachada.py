"""Ingreso: lo unico que otros modulos (y ``principal``) importan de aqui.

Por ahora solo el alta de ``aforo_funcion`` al crear funciones (E06 §3, T-011).
"""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.ingreso import repositorio


async def crear_aforos(sesion: AsyncSession, funciones: list[Any], ahora: datetime) -> None:
    """Aforo en cero para cada funcion nueva. ``funciones``: ``FuncionCreada`` del catalogo."""
    await repositorio.insertar_aforos(
        sesion,
        [f.funcion_id for f in funciones],
        [f.sede_id for f in funciones],
        [f.capacidad for f in funciones],
    )
