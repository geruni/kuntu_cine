"""Pases de la fila (E09 §6.1, §6.6), lo minimo para vender (T-018).

La sala de espera, los turnos, el ritmo y las preventas llegan con T-036 y T-037. Aqui: el ambito
de una funcion, verificar y extender el pase, y otorgarlo directo (``POST /api/prueba/pases``).
El estado vive en Redis (E02 §13): ``kc:fila:<ambito>:activos`` es cuenta → vencimiento en ms.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog

from kuntur.plataforma.errores import ErrorDeNegocio

GENERAL = "general"
_registro = structlog.get_logger("kuntur.fila")


def clave_activos(ambito: str) -> str:
    return f"kc:fila:{ambito}:activos"


def ambito_de(preventa_id: UUID | None) -> str:
    """E09 §6.1. Sin la tabla de preventas (T-037), una funcion con preventa usa su ambito
    ``preventa-<id>`` y las demas el ``general``."""
    return GENERAL if preventa_id is None else f"preventa-{preventa_id}"


def _ms(momento: datetime) -> int:
    return int(momento.timestamp() * 1000)


async def tiene_pase(redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime) -> bool:
    """``ZSCORE activos cuenta > ahora_ms`` (E09 §6.6).

    Sin Redis: en ``general`` se deja pasar (PostgreSQL sigue impidiendo la doble venta); en una
    preventa se falla cerrado (RNF-ESP-05).
    """
    try:
        vence = await redis.zscore(clave_activos(ambito), str(cuenta_id))
    except Exception:
        _registro.warning("fila_sin_redis", ambito_general=ambito == GENERAL)
        if ambito == GENERAL:
            return True
        raise
    return vence is not None and float(vence) > _ms(ahora)


async def exigir_pase(redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime) -> None:
    if not await tiene_pase(redis, ambito, cuenta_id, ahora):
        raise ErrorDeNegocio("PASE_REQUERIDO")


async def extender_cupo(redis: Any, ambito: str, cuenta_id: UUID, hasta: datetime) -> None:
    """Al apartar: el pase dura al menos hasta ``vence_en + pago_gracia_seg`` (solo sube)."""
    try:
        await redis.zadd(clave_activos(ambito), {str(cuenta_id): _ms(hasta)}, gt=True)
    except Exception:
        _registro.warning("fila_cupo_no_extendido")


async def liberar_cupo(redis: Any, ambito: str, cuenta_id: UUID) -> None:
    """Compra en estado final: ``ZREM activos cuenta`` (E09 §6.6, S-40). Provisional hasta T-036,
    que agrega el resto de la fila. Mejor esfuerzo: sin Redis, el pase vence solo."""
    try:
        await redis.zrem(clave_activos(ambito), str(cuenta_id))
    except Exception:
        _registro.warning("fila_cupo_no_liberado")


async def otorgar_pases(
    redis: Any, ambito: str, cuenta_ids: Sequence[UUID], hasta: datetime
) -> None:
    """Pase directo (V03 §2 ``POST /pases``): reemplaza el vencimiento de cada cuenta."""
    if cuenta_ids:
        await redis.zadd(clave_activos(ambito), {str(c): _ms(hasta) for c in cuenta_ids})
