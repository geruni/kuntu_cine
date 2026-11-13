"""Cuentas: lo unico que otros modulos (y ``principal``) importan de aqui.

Para proteger una ruta: ``usuario: ConSesion`` (cualquier sesion, personal con segundo factor),
``usuario: Cliente`` (solo clientes) o ``usuario: SesionCualquiera`` (sin exigir segundo factor).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import servicio
from kuntur.cuentas.acceso import (
    Cliente,
    ConSesion,
    SesionCualquiera,
    autorizar_canal_cuenta,
    identificar_vivo,
)
from kuntur.cuentas.dominio import Usuario, normalizar_correo
from kuntur.cuentas.servicio import Entorno, EnviadorCodigo
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import Config
from kuntur.plataforma.cripto import Cifrador, Firmador
from kuntur.plataforma.reloj import Reloj

__all__ = [
    "Cliente",
    "ConSesion",
    "Entorno",
    "EnviadorCodigo",
    "SesionCualquiera",
    "Usuario",
    "asegurar_clientes",
    "autorizar_canal_cuenta",
    "crear_entorno",
    "identificar_vivo",
    "normalizar_correo",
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
