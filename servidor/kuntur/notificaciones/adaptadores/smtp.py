"""``CorreoSmtp``: adaptador de ``ServicioCorreo`` hacia ``correo`` (Mailpit) en local (E02 §4).

``smtplib`` es bloqueante: el envio corre en un hilo para no detener el bucle de eventos.
"""

import asyncio
import smtplib
from email.message import EmailMessage
from urllib.parse import urlsplit

from kuntur.notificaciones.puertos import Adjunto
from kuntur.plataforma.errores import ErrorDeProveedor

TIEMPO_LIMITE_SEG = 15.0  # E03 §6 regla 2: correo


class CorreoSmtp:
    def __init__(self, url: str, remitente: str, *, tiempo_limite: float = TIEMPO_LIMITE_SEG):
        partes = urlsplit(url)
        if partes.scheme != "smtp" or not partes.hostname:
            raise ValueError("KC_CORREO_SMTP_URL debe ser smtp://host:puerto")
        self.host = partes.hostname
        self.puerto = partes.port or 25
        self.remitente = remitente
        self.tiempo_limite = tiempo_limite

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
        mensaje = EmailMessage()
        mensaje["From"] = self.remitente
        mensaje["To"] = destino
        mensaje["Subject"] = asunto
        # Con la clave en Message-ID, un reenvio del mismo correo se reconoce como duplicado.
        mensaje["Message-ID"] = f"<{clave_idempotencia}@kuntur>"
        mensaje.set_content(texto)
        mensaje.add_alternative(html, subtype="html")
        for adjunto in adjuntos:
            principal, _, secundario = adjunto.tipo_mime.partition("/")
            mensaje.add_attachment(
                adjunto.contenido, maintype=principal, subtype=secundario, filename=adjunto.nombre
            )
        try:
            await asyncio.to_thread(self._enviar, mensaje)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
            # Direccion rechazada: reintentar no cambia nada. Sin el mensaje (trae el correo).
            raise ErrorDeProveedor(reintentable=False) from None
        except (TimeoutError, smtplib.SMTPException, OSError):
            raise ErrorDeProveedor(reintentable=True) from None

    def _enviar(self, mensaje: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.puerto, timeout=self.tiempo_limite) as smtp:
            smtp.send_message(mensaje)
