"""Proceso aparte para la prueba "al menos una vez": despacha la bandeja hasta vaciarla.

El suscriptor deja constancia en Redis (fuera de la transaccion), como lo haria un efecto externo.
Si el punto ``outbox_antes_de_marcar`` esta en ``matar``, el proceso termina con codigo 1.
"""

import asyncio
import os

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.outbox import Despachador, Evento, RegistroSuscriptores
from kuntur.plataforma.reloj import Reloj


async def principal() -> None:
    bd = BaseDatos(os.environ["T003_BD"])
    redis: Redis = Redis.from_url(os.environ["T003_REDIS"])
    registro = RegistroSuscriptores()

    async def anotar(_: AsyncSession, evento: Evento) -> None:
        await redis.rpush("t003:entregas", str(evento.id))

    registro.suscribir("compra.completada", anotar)
    reloj = Reloj(con_desfase=True, lector=redis)
    despachador = Despachador(bd, reloj, PuntosDeFalla(habilitado=True, almacen=redis), registro)
    while await despachador.ciclo():
        pass
    await bd.cerrar()
    await redis.aclose()


if __name__ == "__main__":
    asyncio.run(principal())
