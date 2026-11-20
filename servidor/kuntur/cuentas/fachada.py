"""Cuentas: lo unico que otros modulos (y ``principal``) importan de aqui.

Para proteger una ruta: ``usuario: ConSesion`` (cualquier sesion, personal con segundo factor),
``usuario: Cliente`` (solo clientes) o ``usuario: SesionCualquiera`` (sin exigir segundo factor).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import dominio, permisos, personal, repositorio, servicio
from kuntur.cuentas.acceso import (
    PUBLICA,
    Cliente,
    ClienteAparte,
    ClienteOpcional,
    ConSesion,
    ConSesionAparte,
    SesionCualquiera,
    anotar_rutas,
    autorizar_canal_cuenta,
    exigir_permiso,
    exigir_sede,
    identificar_vivo,
    requiere,
    requiere_aparte,
)
from kuntur.cuentas.dominio import Usuario, normalizar_correo
from kuntur.cuentas.servicio import Entorno, EnviadorCodigo
from kuntur.cuentas.titular import (
    registrar_impedimento_borrado,
    registrar_limpieza_borrado,
    registrar_parte_datos,
)
from kuntur.cuentas.vigilancia import Vigilancia, registrar_vigilancia
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import Config
from kuntur.plataforma.cripto import Cifrador, Firmador, iguales
from kuntur.plataforma.reloj import Reloj

__all__ = [
    "PUBLICA",
    "Cliente",
    "ClienteAparte",
    "ClienteOpcional",
    "ConSesion",
    "ConSesionAparte",
    "Entorno",
    "EnviadorCodigo",
    "SesionCualquiera",
    "Usuario",
    "Vigilancia",
    "alcance_de",
    "anotar_rutas",
    "asegurar_clientes",
    "asegurar_personal",
    "autorizar_canal_cuenta",
    "cliente_por_correo",
    "codigo_de_acceso_vigente",
    "correo_de",
    "crear_entorno",
    "cuentas_con_rol",
    "exigir_permiso",
    "exigir_sede",
    "identificar_vivo",
    "ids_de_cuentas",
    "normalizar_correo",
    "registrar_impedimento_borrado",
    "registrar_limpieza_borrado",
    "registrar_parte_datos",
    "registrar_vigilancia",
    "requiere",
    "requiere_aparte",
    "sesion_de_personal",
    "sesiones_de_clientes",
]


def crear_entorno(
    config: Config, bd: BaseDatos, redis: Any, reloj: Reloj, enviador: EnviadorCodigo | None
) -> Entorno:
    return Entorno(
        bd=bd,
        redis=redis,
        reloj=reloj,
        firmador=Firmador(config.llave_sesion()),
        cifrador=Cifrador(config.llave_datos()),
        url_publica=config.url_publica,
        enviador=enviador,
    )


async def asegurar_clientes(
    sesion: AsyncSession, correos: Sequence[str], ahora: datetime
) -> dict[str, UUID]:
    """Crea las cuentas de cliente que falten (semilla, pruebas) y devuelve correo → id."""
    return await servicio.asegurar_clientes(sesion, correos, ahora)


async def sesiones_de_clientes(
    entorno: Entorno, sesion: AsyncSession, correos: Sequence[str]
) -> list[dict[str, str]]:
    """Una sesion nueva por correo, creando la cuenta si falta (``POST /api/prueba/sesiones``)."""
    unicos = list(dict.fromkeys(correos))
    ids = await servicio.asegurar_clientes(sesion, unicos, entorno.reloj.ahora())
    cuentas = [ids[c] for c in unicos]
    nuevas = await servicio.sesiones_masivas(
        entorno, sesion, cuentas, tipo="cliente", metodo="codigo"
    )
    return [
        {"cuenta_id": str(cuenta), "correo": correo, "cookie_sesion": n.token, "csrf": n.csrf}
        for correo, cuenta, n in zip(unicos, cuentas, nuevas, strict=True)
    ]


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
    """Personal listo para usar (semilla): contrasena al dia y TOTP ya enrolado."""
    return await personal.asegurar_personal(
        entorno,
        sesion,
        correo=correo,
        nombre=nombre,
        rol=rol,
        sede_id=sede_id,
        contrasena=contrasena,
        secreto_totp=secreto_totp,
    )


async def sesion_de_personal(entorno: Entorno, sesion: AsyncSession, correo: str) -> dict[str, Any]:
    """Sesion con segundo factor ya verificado (``POST /api/prueba/sesiones-personal``)."""
    return await personal.sesion_de_prueba(entorno, sesion, correo)


async def ids_de_cuentas(sesion: AsyncSession, correos: Sequence[str]) -> dict[str, UUID]:
    """Correo → id de las cuentas vivas (``GET /api/prueba/semilla``)."""
    return await repositorio.ids_por_correo(sesion, correos)


async def codigo_de_acceso_vigente(
    bd: BaseDatos, entorno: Entorno, correo: str, codigo: str, ahora: datetime
) -> bool:
    """Si ``codigo`` todavia sirve para entrar con ``correo`` (``GET /api/prueba/codigos-acceso``,
    duda 64): es el ultimo pedido, no se uso, no vencio y no agoto sus intentos."""
    async with bd.transaccion() as sesion:
        guardado = await repositorio.ultimo_codigo(sesion, correo, bloquear=False)
    if guardado is None:
        return False
    _, datos = guardado
    return iguales(dominio.hash_codigo(entorno.firmador, correo, codigo), datos.codigo_hash) and (
        dominio.codigo_vigente(datos, ahora)
    )


def alcance_de(usuario: Usuario, permiso: str) -> str | None:
    """``"sede"``, ``"todas"`` o ``None``, segun la matriz de E10 §4 (que vive solo en
    ``permisos.py``). Para filtrar una lista por la sede del usuario sin comparar roles a mano."""
    return permisos.alcance(permiso, usuario.rol)


async def cliente_por_correo(sesion: AsyncSession, correo: str) -> UUID | None:
    """La cuenta de cliente (no eliminada) con ese correo, o ``None``. Para ``cortesias``: la
    entrada de una cortesia es de la cuenta de su ``destinatario_correo`` (duda 234)."""
    return await repositorio.cliente_por_correo(sesion, correo)


async def correo_de(sesion: AsyncSession, cuenta_id: UUID) -> str | None:
    """Para ``notificaciones`` (N2): el correo de una cuenta activa, o ``None`` (eliminada o
    bloqueada). Nunca se registra."""
    return await repositorio.correo_activo(sesion, cuenta_id)


async def cuentas_con_rol(
    sesion: AsyncSession, rol: str, sede_id: UUID | None = None
) -> list[UUID]:
    """Para ``notificaciones``: el personal activo con ese rol (E08 §2: "a finanzas", "a los
    gerentes"); con ``sede_id``, solo el de esa sede ("a los supervisores de la sede")."""
    return await repositorio.personal_activo_con_rol(sesion, rol, sede_id)
