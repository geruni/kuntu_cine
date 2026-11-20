"""Casos de uso de ``cuentas`` para clientes (T-009): codigos, registro, sesiones, consentimientos.

Sesiones (E10 §2.3): el token va en la cookie y en la base solo su SHA-256. La sesion se guarda 60 s
en Redis (``kc:sesion:<hash>``); cerrar o revocar borra la clave **despues** del ``COMMIT``, asi la
siguiente peticion con esa cookie ya lee la base y recibe ``NO_AUTENTICADO``.
"""

import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import dominio, repositorio
from kuntur.cuentas.dominio import Tipo, Usuario
from kuntur.cuentas.permisos import permisos_de
from kuntur.cuentas.vigilancia import vigilancia
from kuntur.plataforma.bd import BaseDatos, al_confirmar
from kuntur.plataforma.cripto import Cifrador, Firmador, huella, iguales, token_aleatorio
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor
from kuntur.plataforma.reloj import Reloj, en_lima

_registro = structlog.get_logger("kuntur.cuentas")

PREFIJO_CACHE = "kc:sesion:"  # E02 §13
CACHE_SEG = 60
DOCUMENTOS_DE_REGISTRO = ("terminos", "privacidad")

# (destino, codigo, minutos de vigencia, clave de idempotencia). Lo registra ``principal`` con el
# ``ServicioCorreo`` de ``notificaciones``, que esta en un nivel superior (E03 §4).
EnviadorCodigo = Callable[[str, str, int, str], Awaitable[None]]


@dataclass
class Entorno:
    bd: BaseDatos
    redis: Any
    reloj: Reloj
    firmador: Firmador
    cifrador: Cifrador
    url_publica: str
    enviador: EnviadorCodigo | None = None


@dataclass(frozen=True)
class SesionNueva:
    sesion_id: UUID
    token: str
    csrf: str
    vence_en: datetime


# --- cache de sesiones -------------------------------------------------------------------


def clave_cache(token_hash: bytes) -> str:
    return PREFIJO_CACHE + token_hash.hex()


async def _cache_leer(redis: Any, token_hash: bytes) -> dict[str, Any] | None:
    try:
        crudo = await redis.get(clave_cache(token_hash))
    except Exception:
        # Sin Redis se lee la base: mas lento, pero correcto.
        _registro.warning("cache_sesion_no_disponible")
        return None
    return None if crudo is None else dict(json.loads(crudo))


async def _cache_poner(redis: Any, token_hash: bytes, datos: dict[str, Any]) -> None:
    try:
        await redis.set(clave_cache(token_hash), json.dumps(datos), ex=CACHE_SEG)
    except Exception:
        _registro.warning("cache_sesion_no_disponible")


async def olvidar_sesiones(redis: Any, hashes: Sequence[bytes]) -> None:
    if hashes:
        await redis.delete(*(clave_cache(h) for h in hashes))


def olvidar_al_confirmar(sesion: AsyncSession, redis: Any, hashes: Sequence[bytes]) -> None:
    lista = list(hashes)
    if lista:
        al_confirmar(sesion, lambda: olvidar_sesiones(redis, lista))


def _a_usuario(datos: dict[str, Any]) -> Usuario:
    mfa = datos["mfa_verificado_en"]
    return Usuario(
        cuenta_id=UUID(datos["cuenta_id"]),
        sesion_id=UUID(datos["sesion_id"]),
        tipo=datos["tipo"],
        rol=datos["rol"],
        sede_id=None if datos["sede_id"] is None else UUID(datos["sede_id"]),
        mfa_verificado_en=None if mfa is None else datetime.fromisoformat(mfa),
        debe_cambiar_contrasena=bool(datos["debe_cambiar_contrasena"]),
    )


async def cargar_usuario(
    entorno: Entorno, sesion: AsyncSession, token: str
) -> tuple[Usuario, datetime | None]:
    """La sesion vigente de ese token, o ``NO_AUTENTICADO``.

    Renueva la de cliente si toca y devuelve su nuevo vencimiento (``None`` si no se renovo).
    """
    token_hash = huella(token)
    ahora = entorno.reloj.ahora()
    datos = await _cache_leer(entorno.redis, token_hash)
    if datos is None:
        fila = await repositorio.sesion_por_hash(sesion, token_hash)
        if (
            fila is None
            or fila.revocada_en is not None
            or fila.vence_en <= ahora
            or fila.estado != "activa"
            or (fila.tipo == "personal" and not fila.activo)
        ):
            raise ErrorDeNegocio("NO_AUTENTICADO")
        datos = {
            "sesion_id": str(fila.id),
            "cuenta_id": str(fila.cuenta_id),
            "tipo": fila.tipo,
            "rol": fila.rol or "cliente",
            "sede_id": None if fila.sede_id is None else str(fila.sede_id),
            "mfa_verificado_en": (
                None if fila.mfa_verificado_en is None else fila.mfa_verificado_en.isoformat()
            ),
            "debe_cambiar_contrasena": bool(fila.debe_cambiar_contrasena),
            "vence_en": fila.vence_en.isoformat(),
            "ultimo_uso_en": fila.ultimo_uso_en.isoformat(),
        }
        await _cache_poner(entorno.redis, token_hash, datos)
    if datetime.fromisoformat(datos["vence_en"]) <= ahora:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    tipo: Tipo = datos["tipo"]
    if not dominio.debe_renovar(tipo, datetime.fromisoformat(datos["ultimo_uso_en"]), ahora):
        return _a_usuario(datos), None
    vence = dominio.vence_sesion(tipo, ahora)
    await repositorio.renovar_sesion(sesion, UUID(datos["sesion_id"]), ahora, vence)
    renovados = {**datos, "ultimo_uso_en": ahora.isoformat(), "vence_en": vence.isoformat()}
    al_confirmar(sesion, lambda: _cache_poner(entorno.redis, token_hash, renovados))
    return _a_usuario(datos), vence


async def crear_sesion(
    entorno: Entorno,
    sesion: AsyncSession,
    *,
    cuenta_id: UUID,
    tipo: Tipo,
    metodo: str,
    dispositivo: str,
    mfa_verificado_en: datetime | None = None,
) -> SesionNueva:
    ahora = entorno.reloj.ahora()
    sesion_id = uuid6.uuid7()
    token = token_aleatorio()
    vence = dominio.vence_sesion(tipo, ahora)
    await repositorio.insertar_sesion(
        sesion,
        sesion_id=sesion_id,
        cuenta_id=cuenta_id,
        token_hash=huella(token),
        metodo=metodo,
        mfa_verificado_en=mfa_verificado_en,
        dispositivo=dispositivo,
        ahora=ahora,
        vence_en=vence,
    )
    return SesionNueva(sesion_id, token, dominio.csrf_de(entorno.firmador, sesion_id), vence)


async def cerrar_sesion(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario, sesion_id: UUID
) -> None:
    """Cierra una sesion propia (la actual u otra). Ajena o ya cerrada: ``NO_ENCONTRADO``."""
    token_hash = await repositorio.revocar_sesion(
        sesion, sesion_id, usuario.cuenta_id, entorno.reloj.ahora()
    )
    if token_hash is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa sesion.")
    olvidar_al_confirmar(sesion, entorno.redis, [token_hash])


async def listar_sesiones(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario
) -> list[dict[str, Any]]:
    filas = await repositorio.sesiones_activas(sesion, usuario.cuenta_id, entorno.reloj.ahora())
    return [
        {
            "id": str(f.id),
            "dispositivo": f.dispositivo,
            "creado_en": en_lima(f.creado_en),
            "ultimo_uso_en": en_lima(f.ultimo_uso_en),
            "actual": f.id == usuario.sesion_id,
        }
        for f in filas
    ]


# --- codigo de acceso --------------------------------------------------------------------


async def pedir_codigo(entorno: Entorno, sesion: AsyncSession, correo: str) -> None:
    """Guarda un codigo nuevo y lo envia despues del ``COMMIT``.

    No mira si la cuenta existe: el mismo trabajo para todos los correos hace que la respuesta no
    revele nada (CA-RF-CLI-17-3). El correo sin cuenta recibe el codigo para registrarse.
    """
    ahora = entorno.reloj.ahora()
    codigo = dominio.generar_codigo()
    codigo_id = uuid6.uuid7()
    await repositorio.insertar_codigo(
        sesion,
        codigo_id,
        correo,
        dominio.hash_codigo(entorno.firmador, correo, codigo),
        ahora + dominio.CODIGO_VIGENCIA,
        ahora,
    )
    enviador = entorno.enviador
    if enviador is None:
        _registro.warning("codigo_sin_servicio_de_correo")
        return
    minutos = int(dominio.CODIGO_VIGENCIA.total_seconds() // 60)

    async def enviar() -> None:
        # Fuera de la transaccion (CLAUDE.md). Si el envio falla, la persona pide otro codigo.
        try:
            await enviador(correo, codigo, minutos, str(codigo_id))
        except ErrorDeProveedor as e:
            _registro.warning("codigo_no_enviado", reintentable=e.reintentable)

    al_confirmar(sesion, enviar)


@dataclass(frozen=True)
class Ingreso:
    """Resultado de ingresar con codigo: sesion de una cuenta, o token para registrarse."""

    cuenta_id: UUID | None = None
    sesion: SesionNueva | None = None
    token_registro: str | None = None


async def ingresar_con_codigo(
    entorno: Entorno, correo: str, codigo: str, dispositivo: str
) -> Ingreso:
    """Verifica el codigo en su propia transaccion.

    Un intento fallido se suma y se **confirma** antes de responder ``CODIGO_INVALIDO``: si la
    transaccion de la peticion se revirtiera con el error, los intentos nunca llegarian a 5.
    """
    error: str | None = None
    resultado = Ingreso()
    async with entorno.bd.transaccion() as sesion:
        ahora = entorno.reloj.ahora()
        # R1 (E09 §13): con el correo bloqueado no se mira el codigo, ni correcto ni no: el
        # bloqueo es del correo, exista o no la cuenta (no revela nada).
        if await vigilancia().acceso_bloqueado(sesion, correo, ahora):
            raise ErrorDeNegocio("CUENTA_BLOQUEADA")
        guardado = await repositorio.ultimo_codigo(sesion, correo)
        if guardado is None or not dominio.codigo_vigente(guardado[1], ahora):
            error = "CODIGO_INVALIDO"
        elif not iguales(
            dominio.hash_codigo(entorno.firmador, correo, codigo), guardado[1].codigo_hash
        ):
            await repositorio.sumar_intento(sesion, guardado[0])
            error = "CODIGO_INVALIDO"
        else:
            await repositorio.marcar_codigo_usado(sesion, guardado[0], ahora)
            cuenta = await repositorio.cuenta_cliente_por_correo(sesion, correo)
            if cuenta is None:
                token = dominio.firmar_token_registro(entorno.firmador, correo, ahora)
                resultado = Ingreso(token_registro=token)
            elif cuenta.estado != "activa" or (
                cuenta.bloqueada_hasta is not None and cuenta.bloqueada_hasta > ahora
            ):
                error = "CUENTA_BLOQUEADA"
            else:
                nueva = await crear_sesion(
                    entorno,
                    sesion,
                    cuenta_id=cuenta.id,
                    tipo="cliente",
                    metodo="codigo",
                    dispositivo=dispositivo,
                )
                await repositorio.registrar_acceso(sesion, cuenta.id, ahora)
                resultado = Ingreso(cuenta_id=cuenta.id, sesion=nueva)
        if error == "CUENTA_BLOQUEADA":
            # El codigo no se gasta en una cuenta bloqueada: se revierte todo.
            raise ErrorDeNegocio("CUENTA_BLOQUEADA")
    if error is not None:
        # Despues del COMMIT del intento: antifraude abre su propia transaccion.
        await vigilancia().acceso_fallido(correo)
        raise ErrorDeNegocio(error)
    return resultado


# --- registro ----------------------------------------------------------------------------


async def versiones_vigentes(sesion: AsyncSession, ahora: datetime) -> dict[str, str]:
    versiones = {}
    for tipo in DOCUMENTOS_DE_REGISTRO:
        doc = await repositorio.documento_vigente(sesion, tipo, ahora)
        if doc is None:
            raise RuntimeError(f"no hay {tipo} vigente: falta la migracion 0003")
        versiones[tipo] = doc.version
    return versiones


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


async def registrar_cliente(
    entorno: Entorno,
    sesion: AsyncSession,
    *,
    token_registro: str,
    nombre: str,
    terminos: str,
    privacidad: str,
    marketing: bool,
    dispositivo: str,
) -> tuple[UUID, SesionNueva]:
    ahora = entorno.reloj.ahora()
    correo = dominio.leer_token_registro(entorno.firmador, token_registro, ahora)
    if correo is None:
        raise _validacion("token_registro", "El token de registro no es valido o vencio.")
    vigentes = await versiones_vigentes(sesion, ahora)
    for tipo, aceptada in (("terminos", terminos), ("privacidad", privacidad)):
        if aceptada != vigentes[tipo]:
            raise _validacion(
                f"consentimientos.{tipo}", f"Debe aceptar la version vigente ({vigentes[tipo]})."
            )
    if await repositorio.cuenta_cliente_por_correo(sesion, correo) is not None:
        raise _validacion("token_registro", "Ese correo ya tiene una cuenta.")
    cuenta_id = uuid6.uuid7()
    try:
        await repositorio.insertar_cuenta_cliente(sesion, cuenta_id, correo, nombre, ahora)
    except IntegrityError:
        # Dos registros simultaneos con el mismo token: gana uno (indice unico de E06 §2).
        raise _validacion("token_registro", "Ese correo ya tiene una cuenta.") from None
    await _consentir(sesion, cuenta_id, vigentes, marketing, ahora)
    nueva = await crear_sesion(
        entorno,
        sesion,
        cuenta_id=cuenta_id,
        tipo="cliente",
        metodo="codigo",
        dispositivo=dispositivo,
    )
    return cuenta_id, nueva


async def _consentir(
    sesion: AsyncSession,
    cuenta_id: UUID,
    vigentes: dict[str, str],
    marketing: bool,
    ahora: datetime,
) -> None:
    for tipo in DOCUMENTOS_DE_REGISTRO:
        await repositorio.insertar_consentimiento(
            sesion, uuid6.uuid7(), cuenta_id, tipo, vigentes[tipo], True, ahora
        )
    # El de marketing se rige por la politica de privacidad vigente (duda 33).
    await repositorio.insertar_consentimiento(
        sesion, uuid6.uuid7(), cuenta_id, "marketing", vigentes["privacidad"], marketing, ahora
    )


# --- cuenta y consentimientos ------------------------------------------------------------


async def vista_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> dict[str, Any]:
    """El objeto ``cuenta`` de E07 §3."""
    fila = await repositorio.vista_cuenta(sesion, cuenta_id)
    if fila is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    return {
        "id": str(fila.id),
        "tipo": fila.tipo,
        "correo": fila.correo,
        "nombre": fila.nombre,
        "rol": fila.rol or "cliente",
        "sede_id": None if fila.sede_id is None else str(fila.sede_id),
        "tiene_passkey": bool(fila.tiene_passkey),
        "creado_en": en_lima(fila.creado_en),
        # Campo agregado en T-051 (no está en E07 §3): el cliente no tiene ninguno.
        "permisos": permisos_de(fila.rol) if fila.rol else [],
    }


async def actualizar_cuenta(
    entorno: Entorno,
    sesion: AsyncSession,
    usuario: Usuario,
    *,
    nombre: str | None,
    telefono: str | None,
) -> dict[str, Any]:
    cambios: dict[str, str | bytes] = {}
    if nombre is not None:
        cambios["nombre"] = nombre
    if telefono is not None:
        if not dominio.telefono_valido(telefono):
            raise _validacion("telefono", "Debe ser un celular de 9 digitos que empieza en 9.")
        cambios["telefono_cifrado"] = entorno.cifrador.cifrar(telefono, "cuenta.telefono_cifrado")
    if cambios:
        await repositorio.actualizar_cuenta(sesion, usuario.cuenta_id, cambios)
    return await vista_cuenta(sesion, usuario.cuenta_id)


async def consentimientos(sesion: AsyncSession, cuenta_id: UUID) -> dict[str, Any]:
    vigentes = {f.tipo: f for f in await repositorio.consentimientos_vigentes(sesion, cuenta_id)}
    respuesta: dict[str, Any] = {}
    for tipo in DOCUMENTOS_DE_REGISTRO:
        fila = vigentes.get(tipo)
        respuesta[tipo] = (
            None
            if fila is None
            else {"version": fila.version, "registrado_en": en_lima(fila.registrado_en)}
        )
    marketing = vigentes.get("marketing")
    respuesta["marketing"] = {
        "otorgado": bool(marketing.otorgado) if marketing else False,
        "registrado_en": en_lima(marketing.registrado_en) if marketing else None,
    }
    return respuesta


async def cambiar_marketing(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario, otorgado: bool
) -> dict[str, Any]:
    """Agrega un registro al historial; terminos y privacidad no se tocan (CA-RF-CLI-20-1)."""
    ahora = entorno.reloj.ahora()
    vigentes = await versiones_vigentes(sesion, ahora)
    await repositorio.insertar_consentimiento(
        sesion,
        uuid6.uuid7(),
        usuario.cuenta_id,
        "marketing",
        vigentes["privacidad"],
        otorgado,
        ahora,
    )
    return await consentimientos(sesion, usuario.cuenta_id)


async def documento_legal(entorno: Entorno, sesion: AsyncSession, tipo: str) -> dict[str, Any]:
    fila = await repositorio.documento_vigente(sesion, tipo, entorno.reloj.ahora())
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No hay un documento vigente de ese tipo.")
    return {
        "tipo": fila.tipo,
        "version": fila.version,
        "contenido_md": fila.contenido_md,
        "vigente_desde": en_lima(fila.vigente_desde),
    }


# --- altas masivas (semilla y API de apoyo a pruebas) ------------------------------------


async def asegurar_clientes(
    sesion: AsyncSession, correos: Sequence[str], ahora: datetime
) -> dict[str, UUID]:
    """Crea las cuentas de cliente que falten (con sus consentimientos) y devuelve todas."""
    existentes = await repositorio.clientes_por_correos(sesion, correos)
    faltan = [c for c in dict.fromkeys(correos) if c not in existentes]
    if faltan:
        ids = [uuid6.uuid7() for _ in faltan]
        nombres = [c.split("@", 1)[0] for c in faltan]
        await repositorio.insertar_clientes_masivo(sesion, ids, faltan, nombres, ahora)
        vigentes = await versiones_vigentes(sesion, ahora)
        tipos = [*DOCUMENTOS_DE_REGISTRO, "marketing"]
        cuentas = [i for i in ids for _ in tipos]
        await repositorio.insertar_consentimientos_masivo(
            sesion,
            [uuid6.uuid7() for _ in cuentas],
            cuentas,
            tipos * len(ids),
            [vigentes.get(t, vigentes["privacidad"]) for t in tipos] * len(ids),
            [True, True, False] * len(ids),
            ahora,
        )
        existentes.update(zip(faltan, ids, strict=True))
    return existentes


async def sesiones_masivas(
    entorno: Entorno,
    sesion: AsyncSession,
    cuentas: Sequence[UUID],
    *,
    tipo: Tipo,
    metodo: str,
    mfa_verificado_en: datetime | None = None,
) -> list[SesionNueva]:
    ahora = entorno.reloj.ahora()
    vence = dominio.vence_sesion(tipo, ahora)
    nuevas = []
    for _ in cuentas:
        sesion_id = uuid6.uuid7()
        token = token_aleatorio()
        nuevas.append(
            SesionNueva(sesion_id, token, dominio.csrf_de(entorno.firmador, sesion_id), vence)
        )
    await repositorio.insertar_sesiones_masivo(
        sesion,
        ids=[n.sesion_id for n in nuevas],
        cuentas=list(cuentas),
        hashes=[huella(n.token) for n in nuevas],
        metodo=metodo,
        mfa_verificado_en=mfa_verificado_en,
        dispositivo="API de apoyo a pruebas",
        ahora=ahora,
        vence_en=vence,
    )
    return nuevas
