"""``CorreoHttp``: adaptador de ``ServicioCorreo`` hacia la API HTTP de Brevo (nube, E11 §3, AV-18).

Solo traduce: ni reintenta ni escribe en la base (E03 §6). Nunca registra el token, el destino ni el
contenido del correo; los errores del proveedor se traducen sin su mensaje (``ErrorDeProveedor``).

Brevo no tiene cabecera de idempotencia: un reintento tras un tiempo agotado podria duplicar un
correo (E03 §6 lo acepta para correo: es "al menos una vez"). La clave viaja como cabecera
``X-Kuntur-Clave`` para poder rastrear duplicados en el panel del proveedor.
"""

import base64
from typing import Any

import httpx

from kuntur.notificaciones.puertos import Adjunto
from kuntur.plataforma.errores import ErrorDeProveedor

URL_BREVO = "https://api.brevo.com/v3/smtp/email"
TIEMPO_LIMITE_SEG = 15.0  # E03 §6 regla 2: correo


class CorreoHttp:
    def __init__(
        self,
        token: str,
        remitente: str,
        *,
        url: str = URL_BREVO,
        cliente: httpx.AsyncClient | None = None,
        tiempo_limite: float = TIEMPO_LIMITE_SEG,
    ) -> None:
        if not token or not remitente:
            raise ValueError("KC_CORREO_HTTP_TOKEN y KC_CORREO_REMITENTE son obligatorios")
        self._token = token
        self._remitente = remitente
        self._url = url
        self._cliente = cliente or httpx.AsyncClient(timeout=tiempo_limite)

    @staticmethod
    def cuerpo_de(
        remitente: str,
        destino: str,
        asunto: str,
        html: str,
        texto: str,
        adjuntos: list[Adjunto],
        clave_idempotencia: str,
    ) -> dict[str, Any]:
        cuerpo: dict[str, Any] = {
            "sender": {"email": remitente, "name": "Kuntur Cines"},
            "to": [{"email": destino}],
            "subject": asunto,
            "htmlContent": html,
            "textContent": texto,
            "headers": {"X-Kuntur-Clave": clave_idempotencia},
        }
        if adjuntos:
            cuerpo["attachment"] = [
                {"name": a.nombre, "content": base64.b64encode(a.contenido).decode("ascii")}
                for a in adjuntos
            ]
        return cuerpo

    async def enviar(
        self,
        *,
        destino: str,
        asunto: str,
        html: str,
        texto: str,
        adjuntos: list[Adjunto],
        clave_idempotencia: str,
    ) -> None:
        cuerpo = self.cuerpo_de(
            self._remitente, destino, asunto, html, texto, adjuntos, clave_idempotencia
        )
        try:
            respuesta = await self._cliente.post(
                self._url,
                json=cuerpo,
                headers={"api-key": self._token, "accept": "application/json"},
            )
        except httpx.HTTPError:
            # Red caida o tiempo agotado: reintentable. Sin el mensaje (trae la URL y el destino).
            raise ErrorDeProveedor(reintentable=True) from None
        if respuesta.is_success:
            return
        # 429 y 5xx pasan solos con el tiempo; el resto (direccion invalida, llave mala, remitente
        # sin verificar) no cambia al reintentar.
        raise ErrorDeProveedor(
            reintentable=respuesta.status_code == 429 or respuesta.status_code >= 500
        )

    async def cerrar(self) -> None:
        await self._cliente.aclose()
