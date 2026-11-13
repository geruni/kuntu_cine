"""Precios semilla (V03 §3.4): tipos de entrada y la version 1, aprobada y vigente desde el
reinicio. Va despues del catalogo: los precios base salen de las sedes sembradas y su zona."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas
from kuntur.precios import fachada as precios

AUTOR = "gerente1@prueba.kuntur"  # V03 §3.5: la version 1 la crea gerencia comercial


async def sembrar(sesion: AsyncSession, ahora: datetime, _: cuentas.Entorno) -> None:
    autor = (await cuentas.ids_de_cuentas(sesion, [AUTOR]))[AUTOR]
    await precios.sembrar(sesion, ahora, autor)
