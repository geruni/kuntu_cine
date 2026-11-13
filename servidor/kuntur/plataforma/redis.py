"""Cliente de Redis compartido por el proceso.

Redis solo guarda estado reconstruible (E03 §1): fila, cachés, limites, Pub/Sub, reloj de prueba.
"""

from redis.asyncio import Redis

TIEMPO_LIMITE_SEG = 2.0


def crear_cliente(url: str) -> "Redis":
    # Sin decodificar: cada usuario decide si un valor es texto o bytes.
    return Redis.from_url(
        url,
        socket_timeout=TIEMPO_LIMITE_SEG,
        socket_connect_timeout=TIEMPO_LIMITE_SEG,
        health_check_interval=30,
    )


async def responde(cliente: "Redis") -> bool:
    try:
        return bool(await cliente.ping())
    except Exception:  # cualquier falla de red significa "no listo"
        return False
