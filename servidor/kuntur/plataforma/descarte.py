"""Descarte de carga: un proceso con demasiadas peticiones en curso responde ``503`` al instante.

Por que (T-053, decision sobre la duda 400): con ``max_fails=2 fail_timeout=5s`` (E11 §2.2), nginx
cuenta como falla del upstream cada peticion que pasa los 15 s de E10 §9. En la apertura de una
preventa (4.2) las dos replicas estaban vivas pero saturadas: las dos quedaban marcadas caidas a la
vez y durante 5 s todo recibia ``502``, tambien el mapa, el SSE y los pagos. Responder ``503`` antes
de llegar a esos 15 s rompe la cascada: nginx no cuenta un ``503`` como falla (no esta en
``proxy_next_upstream``), y una replica caida de verdad (4.5) sigue dando errores de conexion, que
si cuenta.

Dos topes, porque la 4.2 mostro que uno solo no basta:

- **Espera.** nginx pone en ``X-KC-Enviada`` el instante (``$msec``) en que pasa la peticion a la
  replica. Si al llegar a este middleware ya esperaron mas de ``MAX_ESPERA_SEG``, se descarta. Con
  la CPU saturada la cola esta *antes* de la app (bucle de eventos, socket): con solo el tope de
  cantidad, la 4.2 con 2 procesos descarto 631 y aun asi tuvo 11 752 tiempos agotados y 76 441
  ``no live upstreams``. Descartar cuesta una fraccion de lo que cuesta atender, asi que la cola
  se vacia sola. Se usa la hora real (``time.time``), no ``Reloj.ahora()``: se compara con el reloj
  del proxy, no es una regla de negocio y en prueba el ``Reloj`` lleva desfase.
- **Cantidad.** Peticiones en curso dentro del proceso (cuando la espera es *dentro* de la app, por
  ejemplo en la base). Sin proxy (la nube de E11 §3) es el unico que actua.

Por que no ``uvicorn --limit-concurrency``: cuenta las **conexiones** abiertas, y aqui hay muchas
que no trabajan (las inactivas que nginx guarda con ``keepalive`` y cada SSE, que dura minutos).
Con un tope que dejara pasar esas, no descartaria nada a tiempo. Aqui se cuentan solo peticiones en
curso del proceso, sin el SSE, la salud ni el soporte de pruebas.

E02 §11 no tiene un codigo de sobrecarga: se responde ``ERROR_INTERNO`` con el estado real (``503``)
y ``Retry-After``, como el ``504`` del proxy (duda 373). Nada se hizo todavia, asi que reintentar
es seguro (un pago reintenta con la misma ``Idempotency-Key``).

ASGI puro, como ``MiddlewareTraza``: un ``BaseHTTPMiddleware`` romperia las respuestas en flujo.
"""

from __future__ import annotations

import json
import time

from starlette.types import ASGIApp, Receive, Scope, Send

from kuntur.plataforma import errores

# Peticiones en curso por proceso. Debe dejar pasar la rafaga de la 4.3 (1 000 apartados a la vez)
# y cortar mucho antes de los 15 s. Con 300 (≈ 250 por proceso con 2 x 2) se descartaron 69 en la
# 4.3: los procesos de una replica comparten el socket y el reparto no es parejo. Con ≈ 5 ms de CPU
# por peticion, 600 en un proceso son ≈ 3 s de cola. Medido en T-053 (ver antes-y-despues.md).
MAX_EN_CURSO = 600
REINTENTAR_SEG = 1
# Espera maxima desde que nginx envio la peticion. Deja ≈ 10 s para atenderla dentro de los 15 s de
# E10 §9, despues de los cuales nginx cuenta una falla (y con 2, marca la replica caida).
MAX_ESPERA_SEG = 5.0
CABECERA_ENVIADA = b"x-kc-enviada"

# Lo que no es trabajo corto de un cliente: el SSE vive minutos, la salud debe decir la verdad
# aunque el proceso este lleno (la usan docker y la sonda) y el soporte de pruebas no existe fuera
# de local y prueba.
_SIN_TOPE = ("/api/v1/eventos", "/api/v1/salud/", "/api/prueba/")

_DETALLE = "El servicio esta ocupado. Reintente en un momento."


def _cuerpo() -> bytes:
    cuerpo = errores.cuerpo_problema("ERROR_INTERNO", _DETALLE)
    cuerpo["status"] = 503
    return json.dumps(cuerpo).encode()


class MiddlewareDescarte:
    def __init__(self, app: ASGIApp, max_en_curso: int = MAX_EN_CURSO) -> None:
        self.app = app
        self.max_en_curso = max_en_curso
        self.en_curso = 0
        self.descartadas = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or str(scope.get("path", "")).startswith(_SIN_TOPE):
            await self.app(scope, receive, send)
            return
        if self.en_curso >= self.max_en_curso or _espero_demasiado(scope):
            self.descartadas += 1
            await _rechazar(send)
            return
        # Un solo hilo por proceso (asyncio): el contador no necesita candado.
        self.en_curso += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.en_curso -= 1


def _espero_demasiado(scope: Scope) -> bool:
    for nombre, valor in scope.get("headers", []):
        if nombre == CABECERA_ENVIADA:
            try:
                return time.time() - float(valor) > MAX_ESPERA_SEG
            except ValueError:
                return False  # mal formada: no es motivo para rechazar
    return False


async def _rechazar(send: Send) -> None:
    datos = _cuerpo()
    await send(
        {
            "type": "http.response.start",
            "status": 503,
            "headers": [
                (b"content-type", errores.MEDIO_PROBLEMA.encode()),
                (b"content-length", str(len(datos)).encode()),
                (b"retry-after", str(REINTENTAR_SEG).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": datos})
