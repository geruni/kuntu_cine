"""Cuentas semilla (V03 §3.5). Clientes aqui; el personal llega con T-010."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas

CLIENTES = [f"cliente{i}@prueba.kuntur" for i in range(1, 6)]


async def sembrar_clientes(sesion: AsyncSession, ahora: datetime) -> None:
    await cuentas.asegurar_clientes(sesion, CLIENTES, ahora)
