"""Trabajo ``vencer_entradas`` (E02 §9, cada 5 min; E05 §2.2).

``vigente → vencida`` cuando la funcion termino (``termina_en <= ahora``). Por lotes, cada uno en
su transaccion, para no tener bloqueadas miles de filas a la vez. Una ``usada`` sigue ``usada`` y
una ``en_reventa`` la resuelve ``expirar_ofertas_reventa``.
"""

from typing import Any

import structlog

from kuntur.catalogo import fachada as catalogo
from kuntur.entradas import repositorio

_registro = structlog.get_logger("kuntur.entradas")

LOTE = 500


async def vencer_entradas(ctx: Any) -> bool:
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        candidatas = await repositorio.funciones_con_vigentes(sesion)
        funciones = await catalogo.funciones_para_entradas(sesion, candidatas)
    terminadas = sorted(f.id for f in funciones.values() if f.termina_en <= ahora)
    total = 0
    while terminadas:
        async with ctx.bd.transaccion() as sesion:
            vencidas = await repositorio.vencer_lote(sesion, terminadas, LOTE)
        total += len(vencidas)
        if len(vencidas) < LOTE:
            break
    if total:
        _registro.info("entradas_vencidas", cantidad=total)
    return False
