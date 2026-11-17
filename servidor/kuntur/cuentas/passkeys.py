"""Llaves de acceso (WebAuthn) de los clientes (E10 §2.1, E07 §3, RF-CLI-17; T-015).

- RP ID = dominio de ``KC_URL_PUBLICA``; origen esperado = ``KC_URL_PUBLICA``.
- Credencial descubrible, verificacion de usuario ``preferred``, atestacion ``none``.
- El desafio vive 5 min en ``kc:webauthn:desafio:<desafio en base64url>`` y se consume con
  ``GETDEL``: sirve una sola vez. Al ingresar no hay sesion, por eso la clave es el propio desafio,
  que el navegador devuelve firmado dentro de ``clientDataJSON``.
- Se verifica y se actualiza el contador de firmas (``UPDATE … WHERE contador = <anterior>``).
"""

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from kuntur.cuentas import repositorio
from kuntur.cuentas.servicio import Entorno, SesionNueva, crear_sesion
from kuntur.cuentas.vigilancia import vigilancia
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

PREFIJO_DESAFIO = "kc:webauthn:desafio:"  # E02 §13 (acordado en T-015)
DESAFIO_SEG = 300
NOMBRE_RP = "Kuntur Cines"


# --- funciones puras ---------------------------------------------------------------------


def rp_de(url_publica: str) -> tuple[str, str]:
    """(RP ID, origen esperado) a partir de ``KC_URL_PUBLICA``."""
    partes = urlsplit(url_publica)
    if not partes.scheme or not partes.hostname:
        raise ValueError("KC_URL_PUBLICA no es una URL absoluta")
    return partes.hostname, f"{partes.scheme}://{partes.netloc}"


def a_base64url(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def de_base64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def clave_desafio(desafio_b64: str) -> str:
    return PREFIJO_DESAFIO + desafio_b64


def desafio_de(respuesta: dict[str, Any]) -> str | None:
    """El desafio (base64url) que el navegador firmo en ``response.clientDataJSON``."""
    try:
        cliente = json.loads(de_base64url(str(respuesta["response"]["clientDataJSON"])))
    except (KeyError, TypeError, ValueError, binascii.Error):
        return None
    desafio = cliente.get("challenge") if isinstance(cliente, dict) else None
    return desafio if isinstance(desafio, str) and desafio else None


# --- desafios en Redis -------------------------------------------------------------------


async def _guardar_desafio(entorno: Entorno, desafio: bytes, datos: dict[str, str]) -> None:
    await entorno.redis.set(clave_desafio(a_base64url(desafio)), json.dumps(datos), ex=DESAFIO_SEG)


async def _consumir_desafio(
    entorno: Entorno, respuesta: dict[str, Any]
) -> tuple[bytes, dict[str, str]] | None:
    desafio = desafio_de(respuesta)
    if desafio is None:
        return None
    guardado = await entorno.redis.getdel(clave_desafio(desafio))
    if guardado is None:
        return None
    try:
        return de_base64url(desafio), json.loads(guardado)
    except (ValueError, binascii.Error):
        return None


# --- registro ----------------------------------------------------------------------------


async def opciones_registro(
    entorno: Entorno, sesion: AsyncSession, cuenta_id: UUID
) -> dict[str, Any]:
    fila = await repositorio.vista_cuenta(sesion, cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    rp_id, _ = rp_de(entorno.url_publica)
    opciones = generate_registration_options(
        rp_id=rp_id,
        rp_name=NOMBRE_RP,
        user_id=cuenta_id.bytes,
        user_name=fila.correo,
        user_display_name=fila.nombre,
        attestation=AttestationConveyancePreference.NONE,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=c)
            for c in await repositorio.credenciales_de_cuenta(sesion, cuenta_id)
        ],
    )
    await _guardar_desafio(
        entorno, opciones.challenge, {"proposito": "registro", "cuenta_id": str(cuenta_id)}
    )
    resultado: dict[str, Any] = json.loads(options_to_json(opciones))
    return resultado


async def registrar(
    entorno: Entorno,
    sesion: AsyncSession,
    cuenta_id: UUID,
    respuesta: dict[str, Any],
    nombre: str,
) -> dict[str, Any]:
    def invalida() -> ErrorDeNegocio:
        return ErrorDeNegocio(
            "VALIDACION",
            "La respuesta del autenticador no es valida.",
            errores=[{"campo": "response", "mensaje": "No se pudo verificar la llave de acceso"}],
        )

    consumido = await _consumir_desafio(entorno, respuesta)
    if consumido is None:
        raise invalida()
    desafio, datos = consumido
    if datos.get("proposito") != "registro" or datos.get("cuenta_id") != str(cuenta_id):
        raise invalida()
    rp_id, origen = rp_de(entorno.url_publica)
    try:
        verificada = verify_registration_response(
            credential=respuesta,
            expected_challenge=desafio,
            expected_rp_id=rp_id,
            expected_origin=origen,
            require_user_verification=False,
        )
    except (WebAuthnException, KeyError, TypeError, ValueError):
        raise invalida() from None
    ahora = entorno.reloj.ahora()
    credencial = uuid6.uuid7()
    try:
        async with sesion.begin_nested():
            await repositorio.insertar_credencial(
                sesion,
                credencial=credencial,
                cuenta_id=cuenta_id,
                credencial_id=verificada.credential_id,
                clave_publica=verificada.credential_public_key,
                contador=verificada.sign_count,
                nombre=nombre,
                ahora=ahora,
            )
    except IntegrityError:
        # La misma credencial ya estaba registrada (en esta u otra cuenta).
        raise invalida() from None
    return {"id": str(credencial), "nombre": nombre}


# --- acceso ------------------------------------------------------------------------------


async def opciones_acceso(entorno: Entorno) -> dict[str, Any]:
    rp_id, _ = rp_de(entorno.url_publica)
    # Sin allow_credentials: la credencial es descubrible y el autenticador elige la cuenta.
    opciones = generate_authentication_options(
        rp_id=rp_id, user_verification=UserVerificationRequirement.PREFERRED
    )
    await _guardar_desafio(entorno, opciones.challenge, {"proposito": "acceso"})
    resultado: dict[str, Any] = json.loads(options_to_json(opciones))
    return resultado


@dataclass(frozen=True)
class AccesoPasskey:
    cuenta_id: UUID
    sesion: SesionNueva


async def acceder(
    entorno: Entorno, sesion: AsyncSession, respuesta: dict[str, Any], dispositivo: str
) -> AccesoPasskey:
    consumido = await _consumir_desafio(entorno, respuesta)
    if consumido is None or consumido[1].get("proposito") != "acceso":
        raise ErrorDeNegocio("CODIGO_INVALIDO", "Desafio vencido, usado o desconocido.")
    desafio = consumido[0]
    try:
        credencial_id = de_base64url(str(respuesta["rawId"]))
    except (KeyError, ValueError, binascii.Error):
        raise ErrorDeNegocio("CODIGO_INVALIDO") from None
    fila = await repositorio.credencial_para_acceso(sesion, credencial_id)
    if fila is None:
        raise ErrorDeNegocio("CODIGO_INVALIDO", "Llave de acceso desconocida.")
    # El userHandle, si viene, debe ser la cuenta duena de la credencial.
    manejador = (respuesta.get("response") or {}).get("userHandle")
    if manejador:
        try:
            if de_base64url(str(manejador)) != fila.cuenta_id.bytes:
                raise ErrorDeNegocio("CODIGO_INVALIDO")
        except (ValueError, binascii.Error):
            raise ErrorDeNegocio("CODIGO_INVALIDO") from None
    rp_id, origen = rp_de(entorno.url_publica)
    try:
        verificada = verify_authentication_response(
            credential=respuesta,
            expected_challenge=desafio,
            expected_rp_id=rp_id,
            expected_origin=origen,
            credential_public_key=bytes(fila.clave_publica),
            credential_current_sign_count=fila.contador,
            require_user_verification=False,
        )
    except (WebAuthnException, KeyError, TypeError, ValueError):
        raise ErrorDeNegocio(
            "CODIGO_INVALIDO", "No se pudo verificar la llave de acceso."
        ) from None
    ahora = entorno.reloj.ahora()
    if (
        fila.estado != "activa"
        or (fila.bloqueada_hasta is not None and fila.bloqueada_hasta > ahora)
        or (
            fila.correo is not None
            and await vigilancia().acceso_bloqueado(sesion, fila.correo, ahora)
        )
    ):
        # R1 bloquea el correo: tambien la llave de esa cuenta (sus fallos no cuentan, duda 282).
        raise ErrorDeNegocio("CUENTA_BLOQUEADA")
    # Contador de firmas: si otra peticion lo movio entre la lectura y aqui, no se acepta.
    actualizado = await repositorio.actualizar_contador(
        sesion, fila.id, fila.contador, verificada.new_sign_count, ahora
    )
    if not actualizado:
        raise ErrorDeNegocio("CODIGO_INVALIDO", "La llave de acceso se uso a la vez en otro lugar.")
    nueva = await crear_sesion(
        entorno,
        sesion,
        cuenta_id=fila.cuenta_id,
        tipo="cliente",
        metodo="passkey",
        dispositivo=dispositivo,
    )
    await repositorio.registrar_acceso(sesion, fila.cuenta_id, ahora)
    return AccesoPasskey(fila.cuenta_id, nueva)


# --- administracion ----------------------------------------------------------------------


async def listar(sesion: AsyncSession, cuenta_id: UUID) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": str(f.id),
                "nombre": f.nombre,
                "creado_en": en_lima(f.creado_en),
                "ultimo_uso_en": None if f.ultimo_uso_en is None else en_lima(f.ultimo_uso_en),
            }
            for f in await repositorio.listar_credenciales(sesion, cuenta_id)
        ]
    }


async def borrar(sesion: AsyncSession, cuenta_id: UUID, credencial: UUID) -> None:
    if not await repositorio.borrar_credencial(sesion, cuenta_id, credencial):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa llave de acceso.")
