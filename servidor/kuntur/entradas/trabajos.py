"""Trabajo ``vencer_entradas`` (E02 §9, cada 5 min; E05 §2.2).

``vigente → vencida`` cuando la funcion termino (``termina_en <= ahora``). Por lotes, cada uno en
su transaccion, para no tener bloqueadas miles de filas a la vez. Una ``usada`` sigue ``usada`` y
una ``en_reventa`` la resuelve ``expirar_ofertas_reventa``.

En la misma transaccion el asiento pasa ``vendido → libre`` (duda 159): INV-02 no admite un
asiento vendido a una entrada vencida. Orden de bloqueo ``asiento_funcion`` → ``entrada``: se
leen las candidatas sin bloquear, se bloquean sus asientos y recien entonces se toca la entrada.
No se publica ``asientos.cambiados``: la funcion ya termino y nadie mira ese mapa.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.entradas import repositorio
from kuntur.inventario import fachada as inventario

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
            leidas, vencidas = await _vencer_lote(sesion, terminadas, ahora)
        total += vencidas
        # Si nada avanzo, lo que queda lo tiene otra transaccion: lo toma el siguiente ciclo.
        if leidas < LOTE or vencidas == 0:
            break
    if total:
        _registro.info("entradas_vencidas", cantidad=total)
    return False


async def _vencer_lote(
    sesion: AsyncSession, funcion_ids: list[UUID], ahora: datetime
) -> tuple[int, int]:
    candidatas = await repositorio.candidatas_a_vencer(sesion, funcion_ids, LOTE)
    ternas = [(c.funcion_id, c.asiento_id, c.id) for c in candidatas]
    bloqueadas = await inventario.bloquear_vendidos_sin_espera(sesion, ternas)
    vencidas = set(await repositorio.vencer(sesion, sorted(bloqueadas)))
    await inventario.liberar_vendidos_de(sesion, [t for t in ternas if t[2] in vencidas], ahora)
    return len(candidatas), len(vencidas)
