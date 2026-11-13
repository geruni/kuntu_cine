"""Flujos reales de autenticacion (E07 §3, E10 §2) y utilidades de tiempo."""

from __future__ import annotations

import base64
import hashlib
import hmac
import struct
import time
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from kc import config
from kc.apoyo import Apoyo
from kc.http import Usuario, esperar_estado

LIMA = ZoneInfo(config.ZONA_LIMA)


# --- tiempo -----------------------------------------------------------------
def fecha(texto: str) -> datetime:
    """ISO 8601 con zona (E07 §1)."""
    valor = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    assert valor.tzinfo is not None, f"fecha sin zona horaria: {texto}"
    return valor


def en_lima(texto: str) -> datetime:
    return fecha(texto).astimezone(LIMA)


def iso(valor: datetime) -> str:
    return valor.isoformat()


def ahora_prueba(apoyo: Apoyo) -> datetime:
    return fecha(apoyo.reloj()["ahora"])


def dia_lima_a_las(base: datetime, dias: int, hora: int, minuto: int = 0) -> datetime:
    """`base` + `dias` (fecha de Lima) a la hora indicada, hora de Lima."""
    d = base.astimezone(LIMA).date() + timedelta(days=dias)
    return datetime(d.year, d.month, d.day, hora, minuto, tzinfo=LIMA)


# --- TOTP (RFC 6238; solo para calcular el codigo que teclearia una persona) ---
_ultimo_paso_usado: dict[str, int] = {}


def totp(secreto_b32: str, paso: int | None = None) -> str:
    if paso is None:
        paso = int(time.time() // 30)
    llave = base64.b32decode(secreto_b32.upper() + "=" * (-len(secreto_b32) % 8))
    digest = hmac.new(llave, struct.pack(">Q", paso), hashlib.sha1).digest()
    desplazamiento = digest[-1] & 0x0F
    numero = struct.unpack(">I", digest[desplazamiento : desplazamiento + 4])[0] & 0x7FFFFFFF
    return f"{numero % 1_000_000:06d}"


def totp_fresco(correo: str, secreto_b32: str = config.TOTP_SEMILLA) -> str:
    """Codigo de un paso de 30 s aun no usado por esa cuenta: el servidor
    rechaza con razon un paso ya usado (E10 §2.2, `totp_ultimo_paso`)."""
    while True:
        paso = int(time.time() // 30)
        if paso > _ultimo_paso_usado.get(correo, -1):
            break
        time.sleep(0.5)  # espera del reloj real del TOTP, no del sistema
    _ultimo_paso_usado[correo] = paso
    return totp(secreto_b32, paso)


def totp_incorrecto(secreto_b32: str = config.TOTP_SEMILLA) -> str:
    """Un codigo que no coincide con ningun paso dentro de la tolerancia ± 1."""
    paso = int(time.time() // 30)
    validos = {totp(secreto_b32, paso + d) for d in range(-2, 3)}
    candidato = 0
    while f"{candidato:06d}" in validos:
        candidato += 1
    return f"{candidato:06d}"


# --- clientes ---------------------------------------------------------------
def version_documento(publico: Usuario, tipo: str) -> str:
    return str(esperar_estado(publico.get(f"/documentos-legales/{tipo}"), 200)["version"])


def pedir_codigo(apoyo: Apoyo, usuario: Usuario, correo: str) -> str:
    esperar_estado(usuario.post("/autenticacion/codigos", json={"correo": correo}), 202)
    return apoyo.ultimo_codigo(correo)


def token_registro(apoyo: Apoyo, usuario: Usuario, correo: str) -> str:
    codigo = pedir_codigo(apoyo, usuario, correo)
    cuerpo = esperar_estado(
        usuario.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo}), 200
    )
    assert cuerpo.get("registro_pendiente") is True, f"correo nuevo sin registro_pendiente: {cuerpo}"
    return str(cuerpo["token_registro"])


def cuerpo_registro(
    usuario: Usuario, token: str, nombre: str = "Persona de Prueba", marketing: bool = False
) -> dict[str, Any]:
    return {
        "token_registro": token,
        "nombre": nombre,
        "declara_mayor_edad": True,
        "consentimientos": {
            "terminos": version_documento(usuario, "terminos"),
            "privacidad": version_documento(usuario, "privacidad"),
            "marketing": marketing,
        },
    }


def registrar_cliente(apoyo: Apoyo, correo: str, marketing: bool = False) -> Usuario:
    """Registro completo por codigo (CA-RF-CLI-17-1). Devuelve el navegador con sesion."""
    u = Usuario(etiqueta=correo)
    token = token_registro(apoyo, u, correo)
    cuerpo = esperar_estado(
        u.post("/cuentas", json=cuerpo_registro(u, token, marketing=marketing)), 201
    )
    u.datos["cuenta"] = cuerpo.get("cuenta", cuerpo)
    u.datos["correo"] = correo
    return u


def ingresar_cliente(apoyo: Apoyo, correo: str) -> Usuario:
    """Ingreso por codigo de una cuenta existente: crea una sesion nueva."""
    u = Usuario(etiqueta=correo)
    codigo = pedir_codigo(apoyo, u, correo)
    cuerpo = esperar_estado(
        u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo}), 200
    )
    assert "registro_pendiente" not in cuerpo or not cuerpo["registro_pendiente"], cuerpo
    u.datos["cuenta"] = cuerpo.get("cuenta", cuerpo)
    return u


# --- personal -----------------------------------------------------------------
def ingresar_personal_sin_mfa(correo: str, contrasena: str = config.CONTRASENA_PERSONAL) -> tuple[Usuario, dict[str, Any]]:
    u = Usuario(etiqueta=correo)
    cuerpo = esperar_estado(
        u.post("/autenticacion/personal/sesiones", json={"correo": correo, "contrasena": contrasena}),
        200,
    )
    assert "kc_sesion" in u.cookies, "el ingreso del personal no entrego la cookie kc_sesion"
    return u, cuerpo


def ingresar_personal(correo: str, secreto: str = config.TOTP_SEMILLA) -> Usuario:
    u, cuerpo = ingresar_personal_sin_mfa(correo)
    assert cuerpo.get("mfa") == "verificar", cuerpo
    esperar_estado(
        u.post("/autenticacion/personal/totp/verificacion", json={"codigo": totp_fresco(correo, secreto)}),
        200,
    )
    return u
