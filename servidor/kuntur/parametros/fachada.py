"""Parametros de negocio (E02 §10, RF-GER-16): lo unico que otros modulos importan de aqui.

Lectura con cache corta por proceso (``CACHE_SEG``, reloj real: E03 §7.4). Un cambio se ve en el
mismo proceso al instante y en los demas a lo sumo ``CACHE_SEG`` despues, sin reiniciar nada
(CA-RF-GER-16-1).
"""

import time
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.parametros import repositorio
from kuntur.parametros.dominio import VALORES_E02, Parametro, motivo_invalido
from kuntur.plataforma.errores import ErrorDeNegocio

__all__ = [
    "CACHE_SEG",
    "VALORES_E02",
    "Parametro",
    "establecer",
    "listar",
    "olvidar_cache",
    "restablecer",
    "valor",
]

CACHE_SEG = 5.0

_cache: dict[str, int] = {}
_cache_vence = 0.0


async def _recargar(sesion: AsyncSession) -> dict[str, int]:
    global _cache, _cache_vence
    _cache = {p.clave: p.valor for p in await repositorio.todos(sesion)}
    _cache_vence = time.monotonic() + CACHE_SEG
    return _cache


def olvidar_cache() -> None:
    global _cache_vence
    _cache_vence = 0.0


async def valor(sesion: AsyncSession, clave: str) -> int:
    """Valor vigente de ``clave``. Una clave desconocida es un error de programacion."""
    valores = _cache if time.monotonic() < _cache_vence else await _recargar(sesion)
    if clave not in valores:
        raise KeyError(f"parametro fuera de E02 §10: {clave}")
    return valores[clave]


async def listar(sesion: AsyncSession) -> list[Parametro]:
    return await repositorio.todos(sesion)


async def establecer(
    sesion: AsyncSession, clave: str, nuevo: object, actor: Actor, *, ahora: datetime
) -> Parametro:
    """Cambia un parametro y lo audita (``parametro.modificado``) en la misma transaccion."""
    actual = await repositorio.bloquear(sesion, clave)
    if actual is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese parametro.")
    motivo = motivo_invalido(nuevo, actual.minimo, actual.maximo)
    if motivo is not None:
        raise ErrorDeNegocio(
            "VALIDACION", "Valor fuera de rango.", errores=[{"campo": "valor", "mensaje": motivo}]
        )
    assert isinstance(nuevo, int)  # noqa: S101  (motivo_invalido ya lo garantiza)
    await repositorio.actualizar(sesion, clave, nuevo, actor.id, ahora)
    await registrar(
        sesion,
        actor,
        "parametro.modificado",
        "parametro",
        clave,
        {"clave": clave, "antes": actual.valor, "despues": nuevo},
        ahora=ahora,
    )
    olvidar_cache()
    return Parametro(clave, nuevo, actual.minimo, actual.maximo, actual.descripcion)


async def restablecer(sesion: AsyncSession, *, ahora: datetime) -> None:
    """Vuelve a los valores de E02 §10 sin auditar. Solo para ``POST /api/prueba/reinicio``."""
    for clave, inicial in VALORES_E02.items():
        await repositorio.actualizar(sesion, clave, inicial, None, ahora)
    olvidar_cache()
