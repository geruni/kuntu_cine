"""Notificaciones: lo unico que otros modulos (y ``principal``) importan de aqui.

El correo del codigo de acceso (T-009) se envia en linea. Todo lo demas (T-027) pasa por la
bandeja (``notificacion``) y por ``correo_saliente``, que envia el trabajo ``enviar_correos``.
"""

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas
from kuntur.notificaciones import plantillas, repositorio, servicio
from kuntur.notificaciones.adaptadores.http import CorreoHttp
from kuntur.notificaciones.adaptadores.smtp import CorreoSmtp
from kuntur.notificaciones.puertos import Adjunto, ServicioCorreo
from kuntur.notificaciones.servicio import (
    Contexto,
    CuentaDeCompra,
    Reclamante,
    ReclamanteDe,
    configurar,
)
from kuntur.notificaciones.suscriptores import MENSAJES, avisar_funcion_cancelada
from kuntur.notificaciones.trabajos import enviar_correos
from kuntur.plataforma.config import Config

__all__ = [
    "Adjunto",
    "Contexto",
    "CuentaDeCompra",
    "EnviadorCodigo",
    "Reclamante",
    "ReclamanteDe",
    "ServicioCorreo",
    "avisar_cuenta",
    "avisar_finanzas",
    "avisar_funcion_cancelada",
    "avisar_rol",
    "borrar_de_cuenta",
    "configurar",
    "crear_servicio_correo",
    "enviador_de_codigos",
    "enviar_correo",
    "enviar_correo_a_rol",
    "enviar_correos",
]

# (destino, codigo, minutos de vigencia, clave de idempotencia)
EnviadorCodigo = Callable[[str, str, int, str], Awaitable[None]]


def crear_servicio_correo(config: Config) -> ServicioCorreo | None:
    """El adaptador de ``KC_CORREO``. ``None`` si no hay correo configurado.

    ``CorreoHttp`` es el de la nube (``demo``, AV-18).
    """
    if config.correo == "smtp" and config.correo_smtp_url:
        return CorreoSmtp(config.correo_smtp_url, config.correo_remitente)
    if config.correo == "http" and config.correo_http_token.get_secret_value():
        return CorreoHttp(config.correo_http_token.get_secret_value(), config.correo_remitente)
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


async def enviar_correo(
    sesion: AsyncSession,
    destino: str,
    plantilla: str,
    datos: Mapping[str, Any],
    clave: str,
    ahora: datetime,
) -> bool:
    """E03 §5: encola el correo en ``correo_saliente`` (no envia; lo hace ``enviar_correos``), en
    la transaccion de quien llama. ``destino`` se guarda cifrado; ``datos`` solo lleva ids (lo
    demas lo aporta el contexto registrado de la plantilla al enviarlo). Idempotente por
    ``clave``."""
    return await servicio.encolar_correo_a(sesion, destino, plantilla, datos, clave, ahora)


async def borrar_de_cuenta(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    """Para el borrado de cuenta (E10 §7.2), en su transaccion: la bandeja y los correos aun
    pendientes de la cuenta. El suscriptor de ``cuenta.eliminada`` hace lo mismo despues."""
    await repositorio.borrar_de_cuenta(sesion, cuenta_id)


async def avisar_finanzas(
    sesion: AsyncSession, tipo: str, datos: Mapping[str, Any], clave: str, ahora: datetime
) -> None:
    """Bandeja de todo ``finanzas`` activo, en la transaccion de quien llama (E09 §17.1: comprobante
    rechazado; E09 §5.8: reembolso ``requiere_revision``). ``tipo`` es uno de ``MENSAJES``;
    ``datos`` solo lleva ids. Idempotente por ``clave``."""
    titulo, cuerpo, _ = MENSAJES[tipo]
    valores = {k: str(v) for k, v in datos.items()}
    await servicio.notificar_rol(
        sesion, "finanzas", tipo, titulo, cuerpo.format(**valores), datos, clave, ahora
    )


async def avisar_cuenta(
    sesion: AsyncSession,
    cuenta_id: UUID,
    tipo: str,
    datos: Mapping[str, Any],
    clave: str,
    ahora: datetime,
    **valores: str,
) -> bool:
    """Bandeja de una cuenta, en la transaccion de quien llama (la respuesta a un reclamo).
    ``tipo`` es uno de ``MENSAJES`` y ``valores`` completa su texto; ``datos`` solo lleva ids.
    Idempotente por ``clave``."""
    titulo, cuerpo, _ = MENSAJES[tipo]
    return await servicio.notificar(
        sesion, cuenta_id, tipo, titulo.format(**valores), cuerpo.format(**valores), datos, clave,
        ahora,
    )  # fmt: skip


async def avisar_rol(
    sesion: AsyncSession,
    rol: str,
    tipo: str,
    datos: Mapping[str, Any],
    clave_base: str,
    ahora: datetime,
    *,
    sede_id: UUID | None = None,
    **valores: str,
) -> list[UUID]:
    """Bandeja de todo el personal activo con ``rol`` (con ``sede_id``, solo el de esa sede), en
    la transaccion de quien llama (``vigilar_reclamos``). Idempotente por ``clave_base`` y
    cuenta. Devuelve a quienes."""
    titulo, cuerpo, _ = MENSAJES[tipo]
    return await servicio.notificar_rol(
        sesion, rol, tipo, titulo.format(**valores), cuerpo.format(**valores), datos, clave_base,
        ahora, sede_id=sede_id,
    )  # fmt: skip


async def enviar_correo_a_rol(
    sesion: AsyncSession,
    rol: str,
    plantilla: str,
    datos: Mapping[str, Any],
    clave_base: str,
    ahora: datetime,
) -> int:
    """Encola ``plantilla`` a todo el personal activo con ``rol``, en la transaccion de quien
    llama (el ancla diaria de la auditoria a ``admin_ti``, E09 §12). Idempotente por
    ``clave_base`` y cuenta. Devuelve cuantos correos encolo."""
    enviados = 0
    for cuenta_id in await cuentas.cuentas_con_rol(sesion, rol, None):
        enviados += await servicio.encolar_correo(
            sesion, cuenta_id, plantilla, datos, f"{clave_base}:{cuenta_id}", ahora
        )
    return enviados
