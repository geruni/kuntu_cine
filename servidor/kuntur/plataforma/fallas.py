"""Puntos de falla (E03 §7.8, E09 §5.6).

``await fallas.punto("despues_de_cobrar")`` no hace nada salvo que ese punto este activo, en cuyo
caso aborta (lanza ``FallaInyectada``), mata el proceso (``os._exit(1)``) o demora. Solo existe en
``local`` y ``prueba``: en ``demo`` la instancia se crea deshabilitada y nunca mira Redis.

Dos fuentes, la segunda gana:

- ``KC_FALLAS="despues_de_cobrar:matar,durante_emision:abortar:una_vez"`` al arrancar el proceso.
- El HASH ``kc:prueba:fallas`` (campo = nombre, valor = ``accion[:arg][:una_vez]``), que la API de
  apoyo a pruebas cambia en caliente. Con ``una_vez``, el proceso que logra borrar el campo es el
  unico que dispara: asi "una vez" vale para todas las replicas, no una vez por proceso.
"""

import asyncio
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

import structlog

CLAVE_FALLAS = "kc:prueba:fallas"  # E02 §13

# E09 §5.6. Un nombre fuera de la lista es un error de programacion.
NOMBRES: frozenset[str] = frozenset(
    {
        "antes_de_cobrar",
        "despues_de_cobrar",
        "despues_de_registrar_cobro",
        "durante_emision",
        "despues_de_emitir",
        "aviso_antes_de_procesar",
        "antes_de_reembolsar",
        "despues_de_reembolsar",
        "outbox_antes_de_marcar",
    }
)

Accion = Literal["abortar", "matar", "demorar"]
_registro = structlog.get_logger("kuntur.fallas")


class FallaInyectada(Exception):
    pass


@dataclass(frozen=True)
class Falla:
    accion: Accion
    demora_ms: int = 0
    una_vez: bool = False


def interpretar_accion(texto: str) -> Falla:
    """``"matar"``, ``"demorar:250"``, ``"abortar:una_vez"``, ``"demorar:250:una_vez"``."""
    partes = texto.strip().split(":")
    una_vez = partes[-1] == "una_vez"
    if una_vez:
        partes = partes[:-1]
    match partes:
        case ["abortar"]:
            return Falla("abortar", una_vez=una_vez)
        case ["matar"]:
            return Falla("matar", una_vez=una_vez)
        case ["demorar", ms] if ms.isdigit():
            return Falla("demorar", demora_ms=int(ms), una_vez=una_vez)
    raise ValueError(f"accion de falla invalida: {texto!r}")


def interpretar_variable(texto: str) -> dict[str, Falla]:
    """Interpreta ``KC_FALLAS``."""
    resultado: dict[str, Falla] = {}
    for item in filter(None, (p.strip() for p in texto.split(","))):
        nombre, _, accion = item.partition(":")
        if nombre not in NOMBRES:
            raise ValueError(f"punto de falla desconocido: {nombre!r}")
        resultado[nombre] = interpretar_accion(accion)
    return resultado


class AlmacenFallas(Protocol):
    def hget(self, name: str, key: str, /) -> object: ...
    def hdel(self, name: str, *keys: str) -> object: ...


def _salir() -> None:
    os._exit(1)


class PuntosDeFalla:
    def __init__(
        self,
        *,
        habilitado: bool,
        variable: str = "",
        almacen: AlmacenFallas | None = None,
        salir: Callable[[], None] = _salir,
    ) -> None:
        self._habilitado = habilitado
        self._fijas = interpretar_variable(variable) if habilitado else {}
        self._almacen = almacen
        self._salir = salir
        self._ya_disparadas: set[str] = set()

    async def _desde_redis(self, nombre: str) -> tuple[Falla | None, bool]:
        """Devuelve la falla del HASH y si este proceso gano el derecho a dispararla."""
        if self._almacen is None:
            return None, False
        try:
            valor = await self._almacen.hget(CLAVE_FALLAS, nombre)  # type: ignore[misc]
            if valor is None:
                return None, False
            falla = interpretar_accion(valor.decode() if isinstance(valor, bytes) else str(valor))
            if falla.una_vez:
                borrados = await self._almacen.hdel(CLAVE_FALLAS, nombre)  # type: ignore[misc]
                return falla, bool(borrados)
            return falla, True
        except Exception:
            # Sin Redis no se inyecta nada: una falla de prueba no debe crear otra falla real.
            _registro.warning("fallas_sin_redis", punto=nombre)
            return None, False

    async def punto(self, nombre: str) -> None:
        if nombre not in NOMBRES:
            raise ValueError(f"punto de falla desconocido: {nombre!r}")
        if not self._habilitado:
            return
        falla, dispara = await self._desde_redis(nombre)
        if falla is None:
            falla = self._fijas.get(nombre)
            dispara = falla is not None and not (falla.una_vez and nombre in self._ya_disparadas)
            if falla is not None and falla.una_vez:
                self._ya_disparadas.add(nombre)
        if falla is None or not dispara:
            return
        _registro.warning("falla_inyectada", punto=nombre, tipo=falla.accion)
        if falla.accion == "demorar":
            await asyncio.sleep(falla.demora_ms / 1000)
        elif falla.accion == "abortar":
            raise FallaInyectada(nombre)
        else:
            self._salir()
