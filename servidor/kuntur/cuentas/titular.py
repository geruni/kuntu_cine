"""Derechos del titular (RF-CLI-20, E10 §7.2; T-048): descarga de sus datos y borrado de la cuenta.

``cuentas`` (N1) no puede leer compras, entradas, reembolsos ni reclamos: estan en modulos de
encima (E03 §4). Esos modulos aportan su parte con tres registros que llena ``principal`` al
arrancar (E03 §7.3, como ``registrar_vigilancia``):

- ``registrar_parte_datos(parte, fn)``: ``fn(sesion, cuenta_id, ahora)`` devuelve la parte
  ``compras``, ``entradas`` o ``reclamos`` de ``GET /yo/datos``.
- ``registrar_impedimento_borrado(nombre, fn)``: ``fn(sesion, cuenta_id, ahora)`` es verdadero si
  la cuenta no se puede borrar todavia (``CUENTA_CON_ENTRADAS_VIGENTES``, S-37).
- ``registrar_limpieza_borrado(nombre, fn)``: ``fn(sesion, cuenta_id, ahora)`` borra o limpia lo
  suyo **en la transaccion del borrado** (los datos personales de ``compra``, la bandeja y los
  correos pendientes).

Se registran por nombre: llamar dos veces a ``principal`` (varias apps en un proceso de pruebas)
reemplaza, no duplica. Sin registros (caja blanca de cuentas) las partes salen vacias y nada impide
ni limpia.

Nunca se registran el codigo, el correo, el nombre ni el contenido de la descarga.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.cuentas import dominio, repositorio
from kuntur.cuentas.dominio import Usuario, normalizar_correo
from kuntur.cuentas.servicio import Entorno, olvidar_al_confirmar
from kuntur.cuentas.vigilancia import vigilancia
from kuntur.plataforma import outbox, registros
from kuntur.plataforma.cripto import iguales
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

_registro = structlog.get_logger("kuntur.cuentas")
registros.permitir("borrado_impedido", ["impedimento"])

AAD_DNI = "cuenta.dni_cifrado"  # E10 §6: "<tabla>.<columna>"
AAD_TELEFONO = "cuenta.telefono_cifrado"
PARTES = ("compras", "entradas", "reclamos")  # las de modulos de encima (E07 §3)

ParteDatos = Callable[[AsyncSession, UUID, datetime], Awaitable[Any]]
Impedimento = Callable[[AsyncSession, UUID, datetime], Awaitable[bool]]
Limpieza = Callable[[AsyncSession, UUID, datetime], Awaitable[None]]

_partes: dict[str, ParteDatos] = {}
_impedimentos: dict[str, Impedimento] = {}
_limpiezas: dict[str, Limpieza] = {}


def registrar_parte_datos(parte: str, fn: ParteDatos) -> None:
    if parte not in PARTES:
        raise ValueError(f"parte de GET /yo/datos fuera de E07 §3: {parte}")
    _partes[parte] = fn


def registrar_impedimento_borrado(nombre: str, fn: Impedimento) -> None:
    _impedimentos[nombre] = fn


def registrar_limpieza_borrado(nombre: str, fn: Limpieza) -> None:
    _limpiezas[nombre] = fn


# --- GET /yo/datos -----------------------------------------------------------------------


def _fecha(momento: datetime | None) -> str | None:
    return None if momento is None else en_lima(momento)


async def datos_del_titular(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario
) -> dict[str, Any]:
    """Todo lo que el sistema tiene del titular (E10 §7.2, "acceso y portabilidad").

    Lo cifrado (DNI, telefono) va descifrado: es del propio titular. No van secretos: ni hashes
    (sesion, codigos), ni valores cifrados, ni el ``token_qr`` de las entradas (duda 330).
    """
    ahora = entorno.reloj.ahora()
    cuenta = await repositorio.cuenta_del_titular(sesion, usuario.cuenta_id)
    if cuenta is None:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    cifrador = entorno.cifrador
    passkeys = await repositorio.listar_credenciales(sesion, usuario.cuenta_id)
    datos: dict[str, Any] = {
        "generado_en": en_lima(ahora),
        "cuenta": {
            "id": str(cuenta.id),
            "tipo": cuenta.tipo,
            "correo": cuenta.correo,
            "nombre": cuenta.nombre,
            "dni": None
            if cuenta.dni_cifrado is None
            else cifrador.descifrar(bytes(cuenta.dni_cifrado), AAD_DNI),
            "telefono": None
            if cuenta.telefono_cifrado is None
            else cifrador.descifrar(bytes(cuenta.telefono_cifrado), AAD_TELEFONO),
            "estado": cuenta.estado,
            "declaro_mayor_edad_en": _fecha(cuenta.declaro_mayor_edad_en),
            "creado_en": en_lima(cuenta.creado_en),
            "ultimo_acceso_en": _fecha(cuenta.ultimo_acceso_en),
            "passkeys": [
                {
                    "id": str(p.id),
                    "nombre": p.nombre,
                    "creado_en": en_lima(p.creado_en),
                    "ultimo_uso_en": _fecha(p.ultimo_uso_en),
                }
                for p in passkeys
            ],
        },
        # El historial entero (la tabla solo se inserta): cada aceptacion o retiro con su version y
        # su fecha (CA-RNF-LEG-01-1).
        "consentimientos": [
            {
                "tipo": c.tipo,
                "version": c.version,
                "otorgado": bool(c.otorgado),
                "registrado_en": en_lima(c.registrado_en),
            }
            for c in await repositorio.historial_consentimientos(sesion, usuario.cuenta_id)
        ],
    }
    for parte in PARTES:
        fn = _partes.get(parte)
        datos[parte] = [] if fn is None else await fn(sesion, usuario.cuenta_id, ahora)
    datos["sesiones"] = [
        {
            "id": str(s.id),
            "metodo": s.metodo,
            "dispositivo": s.dispositivo,
            "creado_en": en_lima(s.creado_en),
            "ultimo_uso_en": en_lima(s.ultimo_uso_en),
            "vence_en": en_lima(s.vence_en),
            "revocada_en": _fecha(s.revocada_en),
            "actual": s.id == usuario.sesion_id,
        }
        for s in await repositorio.sesiones_de(sesion, usuario.cuenta_id)
    ]
    _registro.info("datos_descargados", cuenta_id=str(usuario.cuenta_id))
    return datos


# --- DELETE /yo --------------------------------------------------------------------------


async def borrar_cuenta(entorno: Entorno, usuario: Usuario, codigo: str) -> None:
    """E10 §7.2 paso a paso, en una sola transaccion propia (la sesion de la peticion ya se
    confirmo: ``ClienteAparte``; si siguiera abierta, la renovacion de la sesion dejaria su fila
    bloqueada y aqui se borra).

    1. El codigo: el ultimo pedido para el correo de la cuenta, sin usar, no vencido (vale 10 min,
       E10 §2.3) y con intentos. Incorrecto → se suma el intento, se **confirma** y despues
       ``CODIGO_INVALIDO`` (como al ingresar; si no, los intentos nunca llegarian a 5).
    2. Impedimentos → ``CUENTA_CON_ENTRADAS_VIGENTES`` y se revierte todo (el codigo no se gasta).
    3. Anonimizar la cuenta, borrar sesiones, llaves y codigos; las limpiezas registradas (compra,
       bandeja, correos pendientes); auditoria ``cuenta.eliminada`` y ``cuenta.eliminada`` en la
       bandeja de salida.
    4. Despues del ``COMMIT``: olvidar las sesiones en Redis (``olvidar_al_confirmar``).
    """
    error: str | None = None
    correo: str | None = None
    async with entorno.bd.transaccion() as sesion:
        ahora = entorno.reloj.ahora()
        # Primero la cuenta, con FOR UPDATE: espera a quien este creando algo que la referencia
        # (una compra, una entrada) y bloquea a los que lleguen despues hasta el COMMIT.
        cuenta = await repositorio.cuenta_del_titular(sesion, usuario.cuenta_id, bloquear=True)
        if cuenta is None or cuenta.estado != "activa" or cuenta.correo is None:
            raise ErrorDeNegocio("NO_AUTENTICADO")
        correo = normalizar_correo(cuenta.correo) or cuenta.correo
        if await vigilancia().acceso_bloqueado(sesion, correo, ahora):
            # R1 vigente: el codigo no se mira (ni correcto ni no), como al ingresar.
            raise ErrorDeNegocio("CODIGO_INVALIDO")
        guardado = await repositorio.ultimo_codigo(sesion, correo)
        if guardado is None or not dominio.codigo_vigente(guardado[1], ahora):
            error = "CODIGO_INVALIDO"
        elif not iguales(
            dominio.hash_codigo(entorno.firmador, correo, codigo), guardado[1].codigo_hash
        ):
            await repositorio.sumar_intento(sesion, guardado[0])
            error = "CODIGO_INVALIDO"
        else:
            await _impedir(sesion, usuario.cuenta_id, ahora)
            await _borrar(entorno, sesion, usuario, correo, ahora)
    if error is not None:
        # Despues del COMMIT del intento: antifraude abre su propia transaccion.
        await vigilancia().acceso_fallido(correo or "")
        raise ErrorDeNegocio(error)


async def _impedir(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    for nombre, fn in sorted(_impedimentos.items()):
        if await fn(sesion, cuenta_id, ahora):
            # Solo el nombre del impedimento (entradas, compras, reventa): sin datos personales.
            _registro.info("borrado_impedido", cuenta_id=str(cuenta_id), impedimento=nombre)
            raise ErrorDeNegocio(
                "CUENTA_CON_ENTRADAS_VIGENTES",
                "Tienes entradas para funciones que aun no terminan, reembolsos en curso u "
                "opciones de cancelacion por elegir.",
            )


async def _borrar(
    entorno: Entorno, sesion: AsyncSession, usuario: Usuario, correo: str, ahora: datetime
) -> None:
    if not await repositorio.anonimizar_cuenta(sesion, usuario.cuenta_id, ahora):
        raise ErrorDeNegocio("NO_AUTENTICADO")
    hashes = await repositorio.borrar_sesiones_de(sesion, usuario.cuenta_id)
    passkeys = await repositorio.borrar_credenciales_de(sesion, usuario.cuenta_id)
    await repositorio.borrar_codigos_de(sesion, correo)
    for _, fn in sorted(_limpiezas.items()):
        await fn(sesion, usuario.cuenta_id, ahora)
    # Solo ids y conteos (E09 §12): nada del correo, el nombre ni el documento.
    await registrar(
        sesion,
        Actor(id=usuario.cuenta_id, rol="cliente"),
        "cuenta.eliminada",
        "cuenta",
        str(usuario.cuenta_id),
        {"sesiones_cerradas": len(hashes), "passkeys_borradas": passkeys},
        ahora=ahora,
    )
    await outbox.publicar(
        sesion, "cuenta.eliminada", usuario.cuenta_id, {"cuenta_id": str(usuario.cuenta_id)},
        ahora=ahora,
    )  # fmt: skip
    # E10 §2.3: cerrar o revocar borra la clave de Redis, despues del COMMIT.
    olvidar_al_confirmar(sesion, entorno.redis, hashes)
    _registro.info("cuenta_eliminada", cuenta_id=str(usuario.cuenta_id))
