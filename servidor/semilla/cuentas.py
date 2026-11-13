"""Cuentas semilla (V03 §3.5).

Personal: contrasena ``Kuntur-Prueba-2026!``, sin cambio pendiente y TOTP ``JBSWY3DPEHPK3PXP``
ya enrolado. Solo existe en ``local`` y ``prueba`` (lo carga ``POST /api/prueba/reinicio``).
El personal con sede (cajeros, ingreso, supervisores, operaciones) se siembra con las sedes, en
``semilla/catalogo.py`` (T-011): aqui solo el de alcance global.
"""

import base64
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas

CLIENTES = [f"cliente{i}@prueba.kuntur" for i in range(1, 6)]
CONTRASENA_PERSONAL = "Kuntur-Prueba-2026!"
SECRETO_TOTP = base64.b32decode("JBSWY3DPEHPK3PXP")

# (correo, nombre, rol, codigo de sede o None)
PERSONAL: list[tuple[str, str, str, str | None]] = [
    ("cajero.lol@prueba.kuntur", "Cajero Los Olivos", "cajero", "LOL"),
    ("cajero.cus@prueba.kuntur", "Cajero Cusco", "cajero", "CUS"),
    ("ingreso.lol@prueba.kuntur", "Ingreso Los Olivos", "personal_ingreso", "LOL"),
    ("ingreso2.lol@prueba.kuntur", "Ingreso 2 Los Olivos", "personal_ingreso", "LOL"),
    ("supervisor.lol@prueba.kuntur", "Supervisor Los Olivos", "supervisor_sede", "LOL"),
    ("supervisor.cus@prueba.kuntur", "Supervisor Cusco", "supervisor_sede", "CUS"),
    ("operaciones.lol@prueba.kuntur", "Operaciones Los Olivos", "operaciones", "LOL"),
    ("operaciones.cus@prueba.kuntur", "Operaciones Cusco", "operaciones", "CUS"),
    ("gerente1@prueba.kuntur", "Gerente 1", "gerencia_comercial", None),
    ("gerente2@prueba.kuntur", "Gerente 2", "gerencia_comercial", None),
    ("finanzas@prueba.kuntur", "Finanzas", "finanzas", None),
    ("admin@prueba.kuntur", "Admin TI", "admin_ti", None),
]


async def sembrar_clientes(sesion: AsyncSession, ahora: datetime, _: cuentas.Entorno) -> None:
    await cuentas.asegurar_clientes(sesion, CLIENTES, ahora)


async def sembrar_personal(
    sesion: AsyncSession,
    ahora: datetime,
    entorno: cuentas.Entorno,
    sedes: dict[str, UUID] | None = None,
) -> None:
    """Siembra el personal global y, si se pasan ``sedes`` (codigo → id), el de cada sede."""
    for correo, nombre, rol, sede in PERSONAL:
        if sede is not None and (sedes is None or sede not in sedes):
            continue
        await cuentas.asegurar_personal(
            entorno,
            sesion,
            correo=correo,
            nombre=nombre,
            rol=rol,
            sede_id=None if sede is None else (sedes or {})[sede],
            contrasena=CONTRASENA_PERSONAL,
            secreto_totp=SECRETO_TOTP,
        )
