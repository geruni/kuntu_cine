"""Contadores de E09 §13 en Redis (``kc:limite:<alcance>:<sujeto>``, E02 §13).

Cada operacion es un script Lua: leer, decidir y escribir no se intercalan entre replicas, asi que
varias peticiones a la vez de una cuenta no pasan juntas un limite. La hora la pone el proceso
(reloj **real**, E03 §7.4): los limites miden el ritmo del cliente.

- Cubeta de fichas (HASH ``f``, ``t``): el limite por cuenta en las rutas que modifican.
- Ventana deslizante (ZSET de instantes): "N cada T" (codigos, apartados, turnos) y el contador de
  accesos fallidos de R1 (``kc:limite:acceso_fallido:<indice>``). E02 §13 dice HASH para
  ``kc:limite:*``; la ventana exacta necesita un ZSET (duda 277).

**Falla abierta** (E09 §13): si Redis no responde, ``verificar`` deja pasar y lo registra sin
datos personales (solo el alcance). Queda el limite por origen del ``proxy``.
"""

import time
import uuid
from collections.abc import Callable
from typing import Any, Protocol

import structlog

from kuntur.antifraude.dominio import (
    Cubeta,
    Decision,
    EstadoCubeta,
    Ventana,
    decidir_cubeta,
    decidir_ventana,
    segundos_de_espera,
)

PREFIJO = "kc:limite:"

_registro = structlog.get_logger("kuntur.antifraude")

# KEYS[1]; ARGV: ahora_ms, ventana_ms, maximo, miembro → {1, 0} o {0, espera_ms}
_LUA_VENTANA = """
local ahora = tonumber(ARGV[1])
local ventana = tonumber(ARGV[2])
local maximo = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ahora - ventana)
local n = redis.call('ZCARD', KEYS[1])
if n >= maximo then
  local libera = redis.call('ZRANGE', KEYS[1], n - maximo, n - maximo, 'WITHSCORES')
  return {0, math.ceil(tonumber(libera[2]) + ventana - ahora)}
end
redis.call('ZADD', KEYS[1], ahora, ARGV[4])
redis.call('PEXPIRE', KEYS[1], ventana)
return {1, 0}
"""

# KEYS[1]; ARGV: ahora_ms, ritmo por segundo, rafaga → {1, 0} o {0, espera_ms}. Las fichas se
# guardan como texto: Redis truncaria a entero un numero de Lua.
_LUA_CUBETA = """
local ahora = tonumber(ARGV[1])
local ritmo = tonumber(ARGV[2])
local rafaga = tonumber(ARGV[3])
local d = redis.call('HMGET', KEYS[1], 'f', 't')
local f = tonumber(d[1])
local t = tonumber(d[2])
if f == nil or t == nil then
  f = rafaga
else
  f = math.min(rafaga, f + math.max(0, ahora - t) * ritmo / 1000)
end
local ok, espera = 0, 0
if f >= 1 then
  f = f - 1
  ok = 1
else
  espera = math.ceil((1 - f) * 1000 / ritmo)
end
redis.call('HSET', KEYS[1], 'f', tostring(f), 't', tostring(ahora))
redis.call('PEXPIRE', KEYS[1], math.ceil(rafaga * 1000 / ritmo) + 1000)
return {ok, espera}
"""

# KEYS[1]; ARGV: ahora_ms, ventana_ms, miembro → cuantos hay en la ventana contando este
_LUA_SUMAR = """
local ahora = tonumber(ARGV[1])
local ventana = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ahora - ventana)
redis.call('ZADD', KEYS[1], ahora, ARGV[3])
redis.call('PEXPIRE', KEYS[1], ventana)
return redis.call('ZCARD', KEYS[1])
"""


def clave(alcance: str, sujeto: str) -> str:
    return f"{PREFIJO}{alcance}:{sujeto}"


def _miembro(ahora_ms: float) -> str:
    # Unico: dos peticiones en el mismo milisegundo son dos usos.
    return f"{int(ahora_ms)}-{uuid.uuid4().hex}"


class Contador(Protocol):
    async def ventana(self, clave: str, ahora_ms: float, ventana: Ventana) -> Decision: ...

    async def cubeta(self, clave: str, ahora_ms: float, cubeta: Cubeta) -> Decision: ...

    async def sumar(self, clave: str, ahora_ms: float, segundos: int) -> int: ...

    async def borrar(self, clave: str) -> None: ...


class ContadorRedis:
    def __init__(self, redis: Any) -> None:
        self._redis = redis
        self._ventana = redis.register_script(_LUA_VENTANA)
        self._cubeta = redis.register_script(_LUA_CUBETA)
        self._sumar = redis.register_script(_LUA_SUMAR)

    async def ventana(self, clave: str, ahora_ms: float, ventana: Ventana) -> Decision:
        ok, espera = await self._ventana(
            keys=[clave],
            args=[int(ahora_ms), ventana.segundos * 1000, ventana.maximo, _miembro(ahora_ms)],
        )
        return _decision(int(ok), int(espera))

    async def cubeta(self, clave: str, ahora_ms: float, cubeta: Cubeta) -> Decision:
        ok, espera = await self._cubeta(
            keys=[clave], args=[int(ahora_ms), cubeta.ritmo, cubeta.rafaga]
        )
        return _decision(int(ok), int(espera))

    async def sumar(self, clave: str, ahora_ms: float, segundos: int) -> int:
        n = await self._sumar(
            keys=[clave], args=[int(ahora_ms), segundos * 1000, _miembro(ahora_ms)]
        )
        return int(n)

    async def borrar(self, clave: str) -> None:
        await self._redis.delete(clave)


def _decision(ok: int, espera_ms: int) -> Decision:
    return Decision(True) if ok else Decision(False, segundos_de_espera(espera_ms))


class ContadorMemoria:
    """El mismo contrato en memoria, con los algoritmos de ``dominio``: para las pruebas."""

    def __init__(self) -> None:
        self.usos: dict[str, list[float]] = {}
        self.cubetas: dict[str, EstadoCubeta] = {}

    async def ventana(self, clave: str, ahora_ms: float, ventana: Ventana) -> Decision:
        usos = [u for u in self.usos.get(clave, []) if u > ahora_ms - ventana.segundos * 1000]
        decision = decidir_ventana(usos, ahora_ms, ventana)
        if decision.permitida:
            usos.append(ahora_ms)
        self.usos[clave] = usos
        return decision

    async def cubeta(self, clave: str, ahora_ms: float, cubeta: Cubeta) -> Decision:
        decision, estado = decidir_cubeta(self.cubetas.get(clave), ahora_ms, cubeta)
        self.cubetas[clave] = estado
        return decision

    async def sumar(self, clave: str, ahora_ms: float, segundos: int) -> int:
        usos = [u for u in self.usos.get(clave, []) if u > ahora_ms - segundos * 1000]
        usos.append(ahora_ms)
        self.usos[clave] = usos
        return len(usos)

    async def borrar(self, clave: str) -> None:
        self.usos.pop(clave, None)
        self.cubetas.pop(clave, None)


def reloj_real_ms() -> float:
    return time.time() * 1000


class Limitador:
    """Aplica los limites con falla abierta. ``reloj_ms`` es inyectable para las pruebas."""

    def __init__(self, contador: Contador, reloj_ms: Callable[[], float] = reloj_real_ms) -> None:
        self.contador = contador
        self._reloj_ms = reloj_ms

    async def ventana(self, alcance: str, sujeto: str, ventana: Ventana) -> Decision:
        try:
            return await self.contador.ventana(clave(alcance, sujeto), self._reloj_ms(), ventana)
        except Exception as exc:
            _sin_redis(alcance, exc)
            return Decision(True)

    async def cubeta(self, alcance: str, sujeto: str, cubeta: Cubeta) -> Decision:
        try:
            return await self.contador.cubeta(clave(alcance, sujeto), self._reloj_ms(), cubeta)
        except Exception as exc:
            _sin_redis(alcance, exc)
            return Decision(True)

    async def sumar(self, alcance: str, sujeto: str, segundos: int) -> int | None:
        """``None`` si Redis no responde (no se sabe cuantos van)."""
        try:
            return await self.contador.sumar(clave(alcance, sujeto), self._reloj_ms(), segundos)
        except Exception as exc:
            _sin_redis(alcance, exc)
            return None

    async def borrar(self, alcance: str, sujeto: str) -> None:
        try:
            await self.contador.borrar(clave(alcance, sujeto))
        except Exception as exc:
            _sin_redis(alcance, exc)


def _sin_redis(alcance: str, exc: BaseException) -> None:
    # Sin sujeto ni mensaje: el sujeto puede derivar de un correo y el mensaje traer la URL.
    _registro.warning("limite_sin_redis", alcance=alcance, error=type(exc).__name__)
