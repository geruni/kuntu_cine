"""Estado del simulador en Redis (base 1, E11 §2.1), con el prefijo ``sim:``.

Son claves internas de un sistema externo de mentira, no nombres de Kuntur (por eso no estan en
E02 §13; ver la duda 26 en avance/implementadora.md).
"""

import json
from typing import Any

from redis.asyncio import Redis

PREFIJO = "sim:"
TOKEN = "sim:token:"  # noqa: S105  (prefijo de clave, no una contrasena)
CARGO = "sim:cargo:"
CARGOS = "sim:cargos"
IDEM_CARGO = "sim:idem:cargo:"
REEMBOLSO = "sim:reembolso:"
REEMBOLSOS = "sim:reembolsos"
IDEM_REEMBOLSO = "sim:idem:reembolso:"
DOCUMENTO = "sim:doc:"
DOCUMENTOS = "sim:docs"
FALLAS = "sim:fallas"
AVISOS = "sim:avisos"
ENVIO = "sim:envio:"
AVISO_DE = "sim:aviso_de:"
PENDIENTES = "sim:pendientes"


def _json(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


class Almacen:
    def __init__(self, redis: "Redis") -> None:
        self.redis = redis

    async def reiniciar(self) -> None:
        # Solo lo propio: si la URL apuntara por error a la base del servidor, no la vacia.
        claves = [c async for c in self.redis.scan_iter(match=f"{PREFIJO}*", count=500)]
        for i in range(0, len(claves), 500):
            await self.redis.delete(*claves[i : i + 500])

    # --- objetos JSON ---------------------------------------------------------------------

    async def leer(self, clave: str) -> dict[str, Any] | None:
        crudo = await self.redis.get(clave)
        return None if crudo is None else dict(json.loads(crudo))

    async def guardar(
        self, clave: str, valor: dict[str, Any], *, vida_s: int | None = None
    ) -> None:
        await self.redis.set(clave, _json(valor), ex=vida_s)

    async def guardar_si_no_existe(self, clave: str, valor: dict[str, Any]) -> bool:
        return bool(await self.redis.set(clave, _json(valor), nx=True))

    async def tomar(self, clave: str) -> dict[str, Any] | None:
        """Lee y borra en un paso (un token sirve para un solo cargo)."""
        crudo = await self.redis.getdel(clave)
        return None if crudo is None else dict(json.loads(crudo))

    # --- listas ordenadas por tiempo ------------------------------------------------------

    async def indexar(self, indice: str, miembro: str, ms: int) -> None:
        await self.redis.zadd(indice, {miembro: ms})

    async def entre(self, indice: str, desde_ms: float, hasta_ms: float) -> list[str]:
        return [str(m) for m in await self.redis.zrangebyscore(indice, desde_ms, hasta_ms)]

    async def objetos(self, prefijo: str, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        crudos = await self.redis.mget([f"{prefijo}{i}" for i in ids])
        return [dict(json.loads(c)) for c in crudos if c is not None]

    async def todos(self, indice: str, prefijo: str) -> list[dict[str, Any]]:
        return await self.objetos(prefijo, await self.entre(indice, float("-inf"), float("inf")))

    async def vencidos(self, indice: str, ahora_ms: int) -> list[str]:
        """Reclama los miembros vencidos: solo quien logra quitarlo del indice lo procesa."""
        reclamados = []
        for miembro in await self.entre(indice, float("-inf"), ahora_ms):
            if await self.redis.zrem(indice, miembro):
                reclamados.append(miembro)
        return reclamados

    # --- texto simple ---------------------------------------------------------------------

    async def texto(self, clave: str) -> str | None:
        valor = await self.redis.get(clave)
        return None if valor is None else str(valor)

    async def poner_texto(self, clave: str, valor: str) -> None:
        await self.redis.set(clave, valor)

    async def borrar(self, clave: str) -> None:
        await self.redis.delete(clave)

    # --- fallas ---------------------------------------------------------------------------

    async def fallas(self) -> dict[str, dict[str, Any]]:
        crudo = await self.redis.hgetall(FALLAS)
        return {str(k): dict(json.loads(v)) for k, v in crudo.items()}

    async def poner_falla(self, alcance: str, falla: dict[str, Any] | None) -> None:
        if falla is None:
            await self.redis.hdel(FALLAS, alcance)
        else:
            await self.redis.hset(FALLAS, alcance, _json(falla))
