"""Tamano maximo del cuerpo de una peticion (E10 §9: 64 KB; 1 MB en la sincronizacion del lector).

nginx corta a 1 MB para todo (``client_max_body_size``); el limite fino vive aqui porque es una
regla de la API, y un despliegue sin ese proxy (la nube de E11 §3) tambien debe cumplirla.

E02 §11 no tiene un codigo para "cuerpo demasiado grande": se responde ``VALIDACION`` (422) con el
campo ``cuerpo``, que es un dato de entrada invalido (decision de T-054, duda 372).

ASGI puro, como ``MiddlewareTraza``: un ``BaseHTTPMiddleware`` romperia las respuestas en flujo.
"""

from __future__ import annotations

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kuntur.plataforma import errores

LIMITE_BYTES = 64 * 1024
LIMITE_SINCRONIZACION_BYTES = 1024 * 1024
RUTA_SINCRONIZACION = "/api/v1/ingreso/sincronizaciones"  # E07 §8.3: hasta 500 validaciones


def limite_de(metodo: str, ruta: str) -> int:
    if metodo == "POST" and ruta.rstrip("/") == RUTA_SINCRONIZACION:
        return LIMITE_SINCRONIZACION_BYTES
    return LIMITE_BYTES


def _mensaje(limite: int) -> str:
    return f"El cuerpo de la peticion supera el maximo de {limite // 1024} KB."


class MiddlewareLimiteCuerpo:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limite = limite_de(str(scope.get("method", "")), str(scope.get("path", "")))
        largo = next((v for k, v in scope.get("headers", []) if k == b"content-length"), None)
        if largo is not None:
            # Con Content-Length el servidor HTTP no entrega mas bytes que los declarados: basta
            # con mirarlo, sin leer ni guardar el cuerpo.
            if not largo.isdigit() or int(largo) > limite:
                await _rechazar(send, limite)
                return
            await self.app(scope, receive, send)
            return

        # Sin Content-Length (envio por trozos): se junta hasta el limite y se le repite a la app.
        trozos: list[bytes] = []
        total = 0
        while True:
            mensaje = await receive()
            if mensaje["type"] != "http.request":
                # El cliente se fue antes de terminar: no hay a quien responder.
                return
            trozo = mensaje.get("body", b"")
            total += len(trozo)
            if total > limite:
                await _rechazar(send, limite)
                return
            trozos.append(trozo)
            if not mensaje.get("more_body", False):
                break

        entregado = False

        async def repetir() -> Message:
            nonlocal entregado
            if not entregado:
                entregado = True
                return {"type": "http.request", "body": b"".join(trozos), "more_body": False}
            # Despues del cuerpo, la app solo espera la desconexion (SSE, respuestas en flujo).
            return await receive()

        await self.app(scope, repetir, send)


async def _rechazar(send: Send, limite: int) -> None:
    cuerpo = errores.cuerpo_problema(
        "VALIDACION",
        _mensaje(limite),
        {"errores": [{"campo": "cuerpo", "mensaje": _mensaje(limite)}]},
    )
    datos = json.dumps(cuerpo).encode()
    await send(
        {
            "type": "http.response.start",
            "status": errores.CODIGOS["VALIDACION"][0],
            "headers": [
                (b"content-type", errores.MEDIO_PROBLEMA.encode()),
                (b"content-length", str(len(datos)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": datos})
