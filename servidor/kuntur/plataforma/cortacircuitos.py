"""Cortacircuitos con estado compartido en Redis (E09 §5.4).

- **Cerrado -> abierto:** ``umbral`` fallas consecutivas (5).
- **Abierto:** durante ``apertura_seg`` (30 s) rechaza al instante con ``PASARELA_NO_DISPONIBLE`` y
  ``Retry-After``.
- **Semiabierto:** deja pasar **una** llamada de prueba; exito -> cerrado; falla -> abierto otros
  30 s. Si la llamada de prueba nunca informa (el proceso murio), su turno vence a los
  ``turno_prueba_seg`` y otra llamada puede probar.
- **Si Redis no responde:** se considera cerrado (falla abierta) y no se registra nada.

Cada transicion es un guion Lua: con varias replicas ``api`` y el ``worker``, leer y escribir por
separado dejaria pasar dos llamadas de prueba a la vez. La hora es la del ``Reloj`` de negocio
(E03 §7.4), para poder probar la apertura moviendo el reloj.

Solo el llamador sabe que es "falla": un rechazo de negocio (``fondos_insuficientes``) es un exito
para el cortacircuitos.
"""

import math
from typing import Any, Literal

import structlog

from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj

Estado = Literal["cerrado", "abierto", "semiabierto"]
_registro = structlog.get_logger("kuntur.cortacircuitos")

# KEYS[1] = hash; ARGV = ahora_ms, turno_prueba_ms. Devuelve {permitido, espera_ms}.
_PERMITIR = """
local estado = redis.call('HGET', KEYS[1], 'estado') or 'cerrado'
local ahora = tonumber(ARGV[1])
if estado == 'cerrado' then return {1, 0} end
if estado == 'abierto' then
  local hasta = tonumber(redis.call('HGET', KEYS[1], 'abierto_hasta') or '0')
  if ahora < hasta then return {0, hasta - ahora} end
  redis.call('HSET', KEYS[1], 'estado', 'semiabierto', 'prueba_hasta', ahora + tonumber(ARGV[2]))
  return {1, 0}
end
local prueba_hasta = tonumber(redis.call('HGET', KEYS[1], 'prueba_hasta') or '0')
if ahora >= prueba_hasta then
  redis.call('HSET', KEYS[1], 'prueba_hasta', ahora + tonumber(ARGV[2]))
  return {1, 0}
end
return {0, prueba_hasta - ahora}
"""

# Un exito cierra desde cerrado o semiabierto. Estando abierto se ignora: es una llamada que empezo
# antes de abrirse y no prueba que la pasarela se haya recuperado.
_EXITO = """
local estado = redis.call('HGET', KEYS[1], 'estado') or 'cerrado'
if estado == 'abierto' then return estado end
redis.call('HSET', KEYS[1], 'estado', 'cerrado', 'fallas', 0)
redis.call('HDEL', KEYS[1], 'abierto_hasta', 'prueba_hasta')
return 'cerrado'
"""

# ARGV = ahora_ms, umbral, apertura_ms
_FALLA = """
local estado = redis.call('HGET', KEYS[1], 'estado') or 'cerrado'
local ahora = tonumber(ARGV[1])
if estado == 'abierto' then return estado end
if estado == 'semiabierto' then
  redis.call('HSET', KEYS[1], 'estado', 'abierto', 'abierto_hasta', ahora + tonumber(ARGV[3]))
  redis.call('HDEL', KEYS[1], 'prueba_hasta')
  return 'abierto'
end
local fallas = redis.call('HINCRBY', KEYS[1], 'fallas', 1)
if fallas >= tonumber(ARGV[2]) then
  redis.call('HSET', KEYS[1], 'estado', 'abierto', 'abierto_hasta', ahora + tonumber(ARGV[3]))
  return 'abierto'
end
return 'cerrado'
"""


def _clave(nombre: str) -> str:
    return f"kc:cortacircuitos:{nombre}"  # E02 §13


class Cortacircuitos:
    def __init__(
        self,
        nombre: str,
        redis: Any,
        reloj: Reloj,
        *,
        umbral: int = 5,
        apertura_seg: int = 30,
        turno_prueba_seg: int = 30,
    ) -> None:
        self.nombre = nombre
        self._clave = _clave(nombre)
        self._redis = redis
        self._reloj = reloj
        self._umbral = umbral
        self._apertura_ms = apertura_seg * 1000
        self._turno_ms = turno_prueba_seg * 1000

    def _ahora_ms(self) -> int:
        return int(self._reloj.ahora().timestamp() * 1000)

    async def _eval(self, guion: str, *argumentos: int) -> Any:
        return await self._redis.eval(guion, 1, self._clave, *argumentos)

    async def permitir(self) -> None:
        """Lanza ``PASARELA_NO_DISPONIBLE`` (con ``Retry-After``) si no puede pasar la llamada."""
        try:
            permitido, espera_ms = await self._eval(_PERMITIR, self._ahora_ms(), self._turno_ms)
        except Exception:
            _registro.warning("cortacircuitos_sin_redis", nombre=self.nombre)
            return
        if int(permitido):
            return
        segundos = max(1, math.ceil(int(espera_ms) / 1000))
        raise ErrorDeNegocio(
            "PASARELA_NO_DISPONIBLE",
            "El sistema de pagos no responde. Vuelve a intentar en unos segundos.",
            cabeceras={"Retry-After": str(segundos)},
        )

    async def exito(self) -> None:
        try:
            await self._eval(_EXITO)
        except Exception:
            _registro.warning("cortacircuitos_sin_redis", nombre=self.nombre)

    async def falla(self) -> None:
        try:
            nuevo = await self._eval(_FALLA, self._ahora_ms(), self._umbral, self._apertura_ms)
        except Exception:
            _registro.warning("cortacircuitos_sin_redis", nombre=self.nombre)
            return
        texto = nuevo.decode() if isinstance(nuevo, bytes) else str(nuevo)
        if texto == "abierto":
            _registro.warning("cortacircuitos_abierto", nombre=self.nombre)

    async def estado(self) -> Estado:
        """Estado guardado (``abierto`` sigue asi hasta que una llamada lo pase a semiabierto)."""
        try:
            valor = await self._redis.hget(self._clave, "estado")
        except Exception:
            return "cerrado"
        texto = valor.decode() if isinstance(valor, bytes) else (valor or "cerrado")
        if texto not in ("cerrado", "abierto", "semiabierto"):
            return "cerrado"
        return texto  # type: ignore[return-value]
