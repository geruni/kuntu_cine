"""Ingreso: lo unico que otros modulos (y ``principal``) importan de aqui."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas.fachada import Usuario, exigir_permiso
from kuntur.ingreso import repositorio
from kuntur.ingreso.servicio import Entorno, llaves
from kuntur.plataforma.errores import ErrorDeNegocio

__all__ = ["Entorno", "autorizar_canal_aforo", "crear_aforos", "olvidar_llaves"]


async def crear_aforos(sesion: AsyncSession, funciones: list[Any], ahora: datetime) -> None:
    """Aforo en cero para cada funcion nueva. ``funciones``: ``FuncionCreada`` del catalogo."""
    await repositorio.insertar_aforos(
        sesion,
        [f.funcion_id for f in funciones],
        [f.sede_id for f in funciones],
        [f.capacidad for f in funciones],
    )


async def autorizar_canal_aforo(identidad: Any, sede_id: str) -> None:
    """``aforo:<sede_id>``: ``aforo.ver`` de esa sede (E08 §3.1); si no, ``SIN_PERMISO``."""
    usuario = identidad.datos
    if not isinstance(usuario, Usuario):
        raise ErrorDeNegocio("SIN_PERMISO")
    try:
        sede = UUID(sede_id)
    except ValueError:
        raise ErrorDeNegocio("SIN_PERMISO") from None
    exigir_permiso(usuario, "aforo.ver", sede)


def olvidar_llaves() -> None:
    """Para el reinicio de pruebas: la proxima validacion vuelve a leer las llaves."""
    llaves.olvidar()
