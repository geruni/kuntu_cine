"""Reglas puras de ``cuentas`` (E10 §2): codigos, tokens, CSRF y vigencia de sesiones.

Sin base de datos, sin red y sin reloj implicito: el momento llega siempre por parametro.
"""

import base64
import binascii
import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from kuntur.plataforma.cripto import Firmador, iguales

CODIGO_VIGENCIA = timedelta(minutes=10)
CODIGO_MAX_INTENTOS = 5
TOKEN_REGISTRO_VIGENCIA = timedelta(minutes=15)
SESION_CLIENTE = timedelta(days=30)  # desde el ultimo uso
SESION_PERSONAL = timedelta(hours=12)  # absolutas
RENOVACION_MINIMA = timedelta(hours=1)  # la sesion de cliente se renueva a lo sumo cada hora

Tipo = Literal["cliente", "personal"]
_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TELEFONO = re.compile(r"^9\d{8}$")


def normalizar_correo(texto: str) -> str | None:
    """Correo en minusculas y sin espacios, o ``None`` si no parece un correo."""
    correo = texto.strip().lower()
    if len(correo) > 254 or not _CORREO.match(correo):
        return None
    return correo


def telefono_valido(texto: str) -> bool:
    """Celular peruano: 9 digitos que empiezan en 9 (duda 36)."""
    return bool(_TELEFONO.match(texto))


# --- codigo de acceso --------------------------------------------------------------------


def generar_codigo() -> str:
    """6 digitos con ``secrets`` (E10 §2.1)."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_codigo(firmador: Firmador, correo: str, codigo: str) -> bytes:
    """``HMAC-SHA-256(KC_CLAVE_SESION, correo ‖ codigo)``: lo unico que se guarda del codigo."""
    return firmador.firmar(correo.encode() + codigo.encode())


@dataclass(frozen=True)
class CodigoGuardado:
    codigo_hash: bytes
    vence_en: datetime
    intentos: int
    usado_en: datetime | None


def codigo_vigente(guardado: CodigoGuardado, ahora: datetime) -> bool:
    """Sirve si no se uso, no vencio y no agoto sus intentos (el valor se compara aparte)."""
    return (
        guardado.usado_en is None
        and guardado.vence_en > ahora
        and guardado.intentos < CODIGO_MAX_INTENTOS
    )


# --- token de registro -------------------------------------------------------------------

_PROPOSITO_REGISTRO = b"registro:"


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def _desde_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def firmar_token_registro(firmador: Firmador, correo: str, ahora: datetime) -> str:
    """``<carga>.<firma>``; la carga lleva el correo y el vencimiento (15 min, E10 §2.1)."""
    vence = int((ahora + TOKEN_REGISTRO_VIGENCIA).timestamp())
    carga = _b64(json.dumps({"correo": correo, "vence": vence}, separators=(",", ":")).encode())
    firma = _b64(firmador.firmar(_PROPOSITO_REGISTRO + carga.encode()))
    return f"{carga}.{firma}"


def leer_token_registro(firmador: Firmador, token: str, ahora: datetime) -> str | None:
    """El correo del token, o ``None`` si la firma no coincide o ya vencio."""
    carga, _, firma = token.partition(".")
    if not carga or not firma:
        return None
    try:
        firma_bytes = _desde_b64(firma)
        if not firmador.verificar(_PROPOSITO_REGISTRO + carga.encode(), firma_bytes):
            return None
        datos = json.loads(_desde_b64(carga))
    except (binascii.Error, ValueError):
        return None
    if not isinstance(datos, dict) or not isinstance(datos.get("correo"), str):
        return None
    vence = datos.get("vence")
    if not isinstance(vence, int) or vence <= ahora.timestamp():
        return None
    correo: str = datos["correo"]
    return correo


# --- sesiones ----------------------------------------------------------------------------


def csrf_de(firmador: Firmador, sesion_id: UUID) -> str:
    """``kc_csrf = HMAC(KC_CLAVE_SESION, id de sesion)`` (E10 §2.3)."""
    return _b64(firmador.firmar(str(sesion_id).encode()))


def csrf_valido(firmador: Firmador, sesion_id: UUID, recibido: str | None) -> bool:
    return recibido is not None and iguales(csrf_de(firmador, sesion_id), recibido)


def vence_sesion(tipo: Tipo, desde: datetime) -> datetime:
    return desde + (SESION_CLIENTE if tipo == "cliente" else SESION_PERSONAL)


def debe_renovar(tipo: Tipo, ultimo_uso_en: datetime, ahora: datetime) -> bool:
    """La de cliente se extiende con el uso, a lo sumo una vez por hora; la de personal, nunca."""
    return tipo == "cliente" and ahora - ultimo_uso_en >= RENOVACION_MINIMA


_NAVEGADORES = (
    ("Edg/", "Edge"),
    ("OPR/", "Opera"),
    ("SamsungBrowser/", "Samsung Internet"),
    ("Firefox/", "Firefox"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)
_SISTEMAS = (
    ("Android", "Android"),
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Windows", "Windows"),
    ("Mac OS X", "macOS"),
    ("CrOS", "ChromeOS"),
    ("Linux", "Linux"),
)


def dispositivo_de(agente: str | None) -> str:
    """Texto como "Chrome en Android" a partir del ``User-Agent`` (E06 §2)."""
    agente = agente or ""
    navegador = next((n for marca, n in _NAVEGADORES if marca in agente), "Navegador desconocido")
    sistema = next((s for marca, s in _SISTEMAS if marca in agente), "sistema desconocido")
    return f"{navegador} en {sistema}"


@dataclass(frozen=True)
class Usuario:
    """Quien hace la peticion, segun su sesion. ``rol`` es ``"cliente"`` para clientes."""

    cuenta_id: UUID
    sesion_id: UUID
    tipo: Tipo
    rol: str
    sede_id: UUID | None
    mfa_verificado_en: datetime | None
    debe_cambiar_contrasena: bool

    @property
    def es_cliente(self) -> bool:
        return self.tipo == "cliente"
