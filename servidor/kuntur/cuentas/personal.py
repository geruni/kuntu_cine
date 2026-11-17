"""Casos de uso del personal (T-010, E10 §2.2): contrasena, TOTP y administracion.

Argon2id cuesta ≈ 25 ms de CPU: corre en un hilo para no detener el bucle de eventos.
"""

import asyncio
import time
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.cuentas import contrasenas, permisos, repositorio, servicio, totp
from kuntur.cuentas.dominio import Usuario
from kuntur.cuentas.servicio import Entorno, SesionNueva
from kuntur.cuentas.vigilancia import vigilancia
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

AAD_TOTP = "personal.totp_secreto_cifrado"
NO_INDICADO: Any = object()  # distingue "no vino" de "vino null" en PATCH


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


def actor_de(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


def _bloqueada(fila: Any, entorno: Entorno) -> bool:
    return fila.estado == "bloqueada" or (
        fila.bloqueada_hasta is not None and fila.bloqueada_hasta > entorno.reloj.ahora()
    )


async def _revocar_todas(
    entorno: Entorno, sesion: AsyncSession, cuenta_id: UUID, *, salvo: UUID | None = None
) -> None:
    hashes = await repositorio.revocar_sesiones_de(
        sesion, cuenta_id, entorno.reloj.ahora(), salvo=salvo
    )
    servicio.olvidar_al_confirmar(sesion, entorno.redis, hashes)


# --- ingreso -----------------------------------------------------------------------------


async def ingresar(
    entorno: Entorno, sesion: AsyncSession, correo: str, contrasena: str, dispositivo: str
) -> tuple[SesionNueva, str]:
    """Contrasena correcta → sesion **sin** segundo factor y ``"verificar"`` o ``"enrolar"``.

    R1 (E09 §13): con el correo bloqueado no se verifica la contrasena; una incorrecta (o un correo
    sin personal) cuenta como fallo del correo."""
    if await vigilancia().acceso_bloqueado(sesion, correo, entorno.reloj.ahora()):
        raise ErrorDeNegocio("CUENTA_BLOQUEADA")
    fila = await repositorio.personal_por_correo(sesion, correo)
    guardado = contrasenas.HASH_DE_RELLENO if fila is None else fila.contrasena_hash
    # Se verifica aunque la cuenta no exista: el tiempo no revela si existe.
    correcta = await asyncio.to_thread(contrasenas.coincide, contrasena, guardado)
    if fila is None or not correcta or not fila.activo:
        await vigilancia().acceso_fallido(correo)
        raise ErrorDeNegocio("CODIGO_INVALIDO", "Correo o contrasena incorrectos.")
    if _bloqueada(fila, entorno):
        raise ErrorDeNegocio("CUENTA_BLOQUEADA")
    nueva = await servicio.crear_sesion(
        entorno,
        sesion,
        cuenta_id=fila.id,
        tipo="personal",
        metodo="contrasena",
        dispositivo=dispositivo,
    )
    await repositorio.registrar_acceso(sesion, fila.id, entorno.reloj.ahora())
    return nueva, "verificar" if fila.totp_confirmado_en is not None else "enrolar"


def _exigir_personal(usuario: Usuario) -> None:
    if usuario.tipo != "personal":
        raise ErrorDeNegocio("SIN_PERMISO", "Solo para el personal.")


async def enrolar_totp(entorno: Entorno, sesion: AsyncSession, usuario: Usuario) -> dict[str, str]:
    _exigir_personal(usuario)
    fila = await repositorio.personal_bloqueado(sesion, usuario.cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    if fila.totp_confirmado_en is not None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "El segundo factor ya esta enrolado.")
    secreto = totp.nuevo_secreto()
    await repositorio.guardar_secreto_totp(
        sesion, usuario.cuenta_id, entorno.cifrador.cifrar(secreto, AAD_TOTP)
    )
    return {
        "uri_otpauth": totp.uri_otpauth(secreto, fila.correo),
        "secreto": totp.en_base32(secreto),
    }


async def verificar_totp(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario, codigo: str, dispositivo: str
) -> SesionNueva:
    """TOTP correcto → token de sesion **nuevo** con ``mfa_verificado_en``; el viejo se revoca."""
    _exigir_personal(usuario)
    fila = await repositorio.personal_bloqueado(sesion, usuario.cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    if _bloqueada(fila, entorno) or await vigilancia().acceso_bloqueado(
        sesion, fila.correo, entorno.reloj.ahora()
    ):
        raise ErrorDeNegocio("CUENTA_BLOQUEADA")
    if fila.totp_secreto_cifrado is None:
        raise ErrorDeNegocio("CODIGO_INVALIDO", "Primero debe enrolar el segundo factor.")
    secreto = entorno.cifrador.descifrar_bytes(bytes(fila.totp_secreto_cifrado), AAD_TOTP)
    # Reloj real (E03 §7.4): el TOTP no se mueve con el reloj de prueba.
    paso = totp.paso_valido(secreto, codigo, time.time(), fila.totp_ultimo_paso)
    if paso is None:
        await vigilancia().acceso_fallido(fila.correo)  # R1
        raise ErrorDeNegocio("CODIGO_INVALIDO")
    ahora = entorno.reloj.ahora()
    await repositorio.usar_paso_totp(sesion, usuario.cuenta_id, paso, ahora)
    anterior = await repositorio.revocar_sesion(sesion, usuario.sesion_id, usuario.cuenta_id, ahora)
    servicio.olvidar_al_confirmar(sesion, entorno.redis, [] if anterior is None else [anterior])
    return await servicio.crear_sesion(
        entorno,
        sesion,
        cuenta_id=usuario.cuenta_id,
        tipo="personal",
        metodo="contrasena",
        dispositivo=dispositivo,
        mfa_verificado_en=ahora,
    )


async def cambiar_contrasena(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario, actual: str, nueva: str
) -> None:
    """Cambia la contrasena y cierra las **demas** sesiones (E07 §3)."""
    _exigir_personal(usuario)
    fila = await repositorio.personal_bloqueado(sesion, usuario.cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    if not await asyncio.to_thread(contrasenas.coincide, actual, fila.contrasena_hash):
        # Tambien es una contrasena incorrecta para R1 (duda 282).
        await vigilancia().acceso_fallido(fila.correo)
        raise ErrorDeNegocio("CODIGO_INVALIDO", "La contrasena actual no es correcta.")
    motivo = contrasenas.motivo_invalida(nueva)
    if motivo is None and nueva == actual:
        motivo = "Debe ser distinta de la actual."
    if motivo is not None:
        raise _validacion("nueva", motivo)
    await repositorio.cambiar_contrasena(
        sesion, usuario.cuenta_id, await asyncio.to_thread(contrasenas.cifrar, nueva)
    )
    await _revocar_todas(entorno, sesion, usuario.cuenta_id, salvo=usuario.sesion_id)
    # La sesion actual sigue, pero su cache dice debe_cambiar_contrasena: se relee.
    propia = await repositorio.hash_de_sesion(sesion, usuario.sesion_id)
    servicio.olvidar_al_confirmar(sesion, entorno.redis, [] if propia is None else [propia])


# --- administracion (personal.administrar) -----------------------------------------------


def vista(fila: Any) -> dict[str, Any]:
    return {
        "id": str(fila.id),
        "correo": fila.correo,
        "nombre": fila.nombre,
        "rol": fila.rol,
        "sede_id": None if fila.sede_id is None else str(fila.sede_id),
        "activo": bool(fila.activo),
        "mfa_enrolado": fila.totp_confirmado_en is not None,
        "debe_cambiar_contrasena": bool(fila.debe_cambiar_contrasena),
        "creado_en": en_lima(fila.creado_en),
        "ultimo_acceso_en": None
        if fila.ultimo_acceso_en is None
        else en_lima(fila.ultimo_acceso_en),
    }


def _validar_rol_y_sede(rol: str, sede_id: UUID | None) -> None:
    if rol not in permisos.ROLES_PERSONAL:
        raise _validacion("rol", "Rol desconocido.")
    if rol in permisos.ROLES_CON_SEDE and sede_id is None:
        raise _validacion("sede_id", "Ese rol exige una sede.")
    if rol not in permisos.ROLES_CON_SEDE and sede_id is not None:
        raise _validacion("sede_id", "Ese rol opera en todas las sedes: no lleva sede.")


async def listar(sesion: AsyncSession, limite: int, cursor: UUID | None) -> dict[str, Any]:
    filas = await repositorio.listar_personal(sesion, limite + 1, cursor)
    siguiente = str(filas[limite - 1].id) if len(filas) > limite else None
    return {"items": [vista(f) for f in filas[:limite]], "cursor_siguiente": siguiente}


async def crear(
    entorno: Entorno,
    sesion: AsyncSession,
    actor: Usuario,
    *,
    correo: str,
    nombre: str,
    rol: str,
    sede_id: UUID | None,
    contrasena_inicial: str,
) -> dict[str, Any]:
    _validar_rol_y_sede(rol, sede_id)
    motivo = contrasenas.motivo_invalida(contrasena_inicial)
    if motivo is not None:
        raise _validacion("contrasena_inicial", motivo)
    if await repositorio.personal_por_correo(sesion, correo) is not None:
        raise _validacion("correo", "Ya existe personal con ese correo.")
    cuenta_id = uuid6.uuid7()
    ahora = entorno.reloj.ahora()
    try:
        await repositorio.insertar_personal(
            sesion,
            cuenta_id=cuenta_id,
            correo=correo,
            nombre=nombre,
            rol=rol,
            sede_id=sede_id,
            contrasena_hash=await asyncio.to_thread(contrasenas.cifrar, contrasena_inicial),
            debe_cambiar_contrasena=True,
            totp_secreto_cifrado=None,
            ahora=ahora,
        )
    except IntegrityError:
        # Correo repetido en una carrera, o una sede que no existe (FK de E06 §2).
        raise _validacion("sede_id", "Correo repetido o sede inexistente.") from None
    await registrar(
        sesion,
        actor_de(actor),
        "personal.creado",
        "cuenta",
        str(cuenta_id),
        {"rol": rol, "sede_id": None if sede_id is None else str(sede_id)},
        ahora=ahora,
    )
    fila = await repositorio.personal_bloqueado(sesion, cuenta_id)
    return vista(fila)


async def modificar(
    entorno: Entorno,
    sesion: AsyncSession,
    actor: Usuario,
    cuenta_id: UUID,
    *,
    rol: Any = NO_INDICADO,
    sede_id: Any = NO_INDICADO,
    activo: Any = NO_INDICADO,
) -> dict[str, Any]:
    """Cambia rol, sede o estado. Si algo cambia, revoca **todas** sus sesiones (CB-66)."""
    fila = await repositorio.personal_bloqueado(sesion, cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese miembro del personal.")
    antes = {"rol": fila.rol, "sede_id": fila.sede_id, "activo": bool(fila.activo)}
    despues = {
        "rol": antes["rol"] if rol is NO_INDICADO else rol,
        "sede_id": antes["sede_id"] if sede_id is NO_INDICADO else sede_id,
        "activo": antes["activo"] if activo is NO_INDICADO else bool(activo),
    }
    _validar_rol_y_sede(despues["rol"], despues["sede_id"])
    if despues != antes:
        try:
            await repositorio.actualizar_personal(
                sesion, cuenta_id, despues["rol"], despues["sede_id"], despues["activo"]
            )
        except IntegrityError:
            raise _validacion("sede_id", "No existe esa sede.") from None
        await _revocar_todas(entorno, sesion, cuenta_id)

        def _texto(d: dict[str, Any]) -> dict[str, Any]:
            return {**d, "sede_id": None if d["sede_id"] is None else str(d["sede_id"])}

        await registrar(
            sesion,
            actor_de(actor),
            "personal.modificado",
            "cuenta",
            str(cuenta_id),
            {"antes": _texto(antes), "despues": _texto(despues)},
            ahora=entorno.reloj.ahora(),
        )
    return vista(await repositorio.personal_bloqueado(sesion, cuenta_id))


async def restablecer_mfa(
    entorno: Entorno, sesion: AsyncSession, actor: Usuario, cuenta_id: UUID
) -> None:
    """Borra el segundo factor (debera enrolar de nuevo) y revoca sus sesiones (E10 §2.3)."""
    fila = await repositorio.personal_bloqueado(sesion, cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese miembro del personal.")
    await repositorio.restablecer_mfa(sesion, cuenta_id)
    await _revocar_todas(entorno, sesion, cuenta_id)
    await registrar(
        sesion,
        actor_de(actor),
        "personal.mfa_restablecido",
        "cuenta",
        str(cuenta_id),
        {},
        ahora=entorno.reloj.ahora(),
    )


# --- semilla y API de apoyo a pruebas ----------------------------------------------------


async def asegurar_personal(
    entorno: Entorno,
    sesion: AsyncSession,
    *,
    correo: str,
    nombre: str,
    rol: str,
    sede_id: UUID | None,
    contrasena: str,
    secreto_totp: bytes,
) -> UUID:
    """Crea (si falta) personal listo para usar: contrasena al dia y TOTP ya enrolado."""
    existente = await repositorio.personal_por_correo(sesion, correo)
    if existente is not None:
        return UUID(str(existente.id))
    _validar_rol_y_sede(rol, sede_id)
    cuenta_id = uuid6.uuid7()
    await repositorio.insertar_personal(
        sesion,
        cuenta_id=cuenta_id,
        correo=correo,
        nombre=nombre,
        rol=rol,
        sede_id=sede_id,
        contrasena_hash=await asyncio.to_thread(contrasenas.cifrar, contrasena),
        debe_cambiar_contrasena=False,
        totp_secreto_cifrado=entorno.cifrador.cifrar(secreto_totp, AAD_TOTP),
        ahora=entorno.reloj.ahora(),
    )
    return cuenta_id


async def sesion_de_prueba(entorno: Entorno, sesion: AsyncSession, correo: str) -> dict[str, Any]:
    """Sesion con el segundo factor ya verificado (``POST /api/prueba/sesiones-personal``)."""
    fila = await repositorio.personal_por_correo(sesion, correo)
    if fila is None or not fila.activo:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No hay personal activo con ese correo.")
    [nueva] = await servicio.sesiones_masivas(
        entorno,
        sesion,
        [fila.id],
        tipo="personal",
        metodo="contrasena",
        mfa_verificado_en=entorno.reloj.ahora(),
    )
    return {
        "cuenta_id": str(fila.id),
        "rol": fila.rol,
        "sede_id": None if fila.sede_id is None else str(fila.sede_id),
        "cookie_sesion": nueva.token,
        "csrf": nueva.csrf,
    }
