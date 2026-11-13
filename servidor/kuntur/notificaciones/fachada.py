"""Notificaciones: lo unico que otros modulos (y ``principal``) importan de aqui.

Hoy solo el correo del codigo de acceso (T-009). La bandeja, ``correo_saliente`` y el trabajo
``enviar_correos`` llegan con T-027.
"""

from collections.abc import Awaitable, Callable

from kuntur.notificaciones import plantillas
from kuntur.notificaciones.adaptadores.smtp import CorreoSmtp
from kuntur.notificaciones.puertos import Adjunto, ServicioCorreo
from kuntur.plataforma.config import Config

__all__ = [
    "Adjunto",
    "EnviadorCodigo",
    "ServicioCorreo",
    "crear_servicio_correo",
    "enviador_de_codigos",
]

# (destino, codigo, minutos de vigencia, clave de idempotencia)
EnviadorCodigo = Callable[[str, str, int, str], Awaitable[None]]


def crear_servicio_correo(config: Config) -> ServicioCorreo | None:
    """El adaptador de ``KC_CORREO``. ``None`` si no hay correo configurado.

    ``CorreoHttp`` (nube, AV-18) llega con el despliegue en la nube (T-055).
    """
    if config.correo == "smtp" and config.correo_smtp_url:
        return CorreoSmtp(config.correo_smtp_url, config.correo_remitente)
    return None


def enviador_de_codigos(servicio: ServicioCorreo) -> EnviadorCodigo:
    async def enviar(destino: str, codigo: str, minutos: int, clave: str) -> None:
        correo = plantillas.armar("codigo_acceso", codigo=codigo, minutos=str(minutos))
        await servicio.enviar(
            destino=destino,
            asunto=correo.asunto,
            html=correo.html,
            texto=correo.texto,
            adjuntos=[],
            clave_idempotencia=clave,
        )

    return enviar
