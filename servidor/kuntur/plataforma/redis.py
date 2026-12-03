"""Cliente de Redis compartido por el proceso.

Redis solo guarda estado reconstruible (E03 §1): fila, cachés, limites, Pub/Sub, reloj de prueba.
"""

from redis.asyncio import BlockingConnectionPool, Redis

TIEMPO_LIMITE_SEG = 2.0
MAX_CONEXIONES = 100  # por proceso; el tope que ya tenia el grupo por omision de redis-py


def crear_cliente(url: str) -> "Redis":
    """Grupo que **espera** una conexion libre (hasta ``TIEMPO_LIMITE_SEG``) en vez de fallar.

    El grupo por omision de redis-py lanza ``MaxConnectionsError`` en cuanto hay 100 comandos a la
    vez. En la prueba 4.3 (V01, 1 000 apartados simultaneos, ≈ 250 por proceso) eso hacia fallar
    150 de cada 250 llamadas a Redis (T-053): la cache de sesion caia a PostgreSQL y lo que falla
    abierto por diseno (limites, admision general) dejaba de proteger justo bajo carga.
    """
    grupo = BlockingConnectionPool.from_url(
        url,
        max_connections=MAX_CONEXIONES,
        timeout=TIEMPO_LIMITE_SEG,
        socket_timeout=TIEMPO_LIMITE_SEG,
        socket_connect_timeout=TIEMPO_LIMITE_SEG,
        health_check_interval=30,
    )
    # ``from_pool``: el cliente es dueno del grupo y lo cierra con ``aclose()``.
    # Sin decodificar: cada usuario decide si un valor es texto o bytes.
    return Redis.from_pool(grupo)


async def responde(cliente: "Redis") -> bool:
    try:
        return bool(await cliente.ping())
    except Exception:  # cualquier falla de red significa "no listo"
        return False
