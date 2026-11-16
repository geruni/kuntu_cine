"""Trabajo ``admitir_fila`` (E02 §9, cada 1 s; E09 §6.3 a §6.5)."""

from datetime import datetime
from typing import Any

import structlog

from kuntur.catalogo import fachada as catalogo
from kuntur.fila import preventas, repositorio, servicio
from kuntur.inventario import fachada as inventario
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ServicioNoDisponible

_registro = structlog.get_logger("kuntur.fila")
_SIN_REDIS: tuple[type[BaseException], ...] = (*servicio.FALLAS_REDIS, ServicioNoDisponible)

# Estados de funcion que ya no venden por la web: si todas las funciones de una preventa estan
# asi (o ya empezaron), la preventa se cierra (E02 §9, ``actualizar_estados_funcion``; el cierre
# lo hace este trabajo porque ``catalogo`` no conoce la fila).
_TERMINADAS = ("en_curso", "finalizada", "cancelada")


async def admitir_fila(ctx: Any) -> None:
    """Un ``tick`` por ambito vivo: ``general`` y cada preventa ``programada``, ``abierta`` o
    ``agotada``. Para cada preventa, en este orden:

    1. copia su configuracion a Redis (y crea el estado si falta: Redis reiniciado);
    2. si Redis ya la abrio o ya paso su inicio, PostgreSQL se pone al dia **antes** del ``tick``:
       ``preventa programada → abierta`` y sus funciones ``programada → en_preventa``;
    3. agotado o pausa (E09 §6.5) con ``inventario.disponibilidad``;
    4. ``tick`` con el ritmo leido de ``preventa`` en este ciclo. Mientras PostgreSQL no confirma
       la apertura, el ``tick`` no admite a nadie (``retener``): nadie recibe pase antes de que
       sus funciones esten ``en_preventa``.

    Un ambito que falla no detiene a los demas. Sin Redis no hay nada que admitir: el ciclo
    siguiente sigue donde quedo (la cubeta acumula a lo sumo 5 s, E09 §6.4).
    """
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        cfg = await servicio.configuracion(sesion)
        vivas = await repositorio.vivas(sesion)
    vivos = [servicio.GENERAL, *(servicio.ambito_de_preventa(p.id) for p in vivas)]
    try:
        await servicio.tick(ctx.redis, servicio.GENERAL, vivos, cfg, ahora)
    except servicio.FALLAS_REDIS:
        _registro.warning("fila_tick_sin_redis", ambito_general=True)
    for p in vivas:
        try:
            await _ciclo_preventa(ctx, p, vivos, cfg, ahora)
        except _SIN_REDIS:
            _registro.warning("fila_tick_sin_redis", ambito_general=False)


async def _ciclo_preventa(
    ctx: Any, p: Any, vivos: list[str], cfg: servicio.Configuracion, ahora: datetime
) -> None:
    estado_redis = await servicio.sembrar(ctx.redis, p, ahora)
    estado = p.estado
    if estado == "programada" and (estado_redis == "abierta" or p.inicia_en <= ahora):
        estado = await _abrir_en_postgresql(ctx, p, ahora)

    en_pausa = False
    if estado in ("abierta", "agotada"):
        async with ctx.bd.transaccion() as sesion:
            funciones = (await catalogo.funciones_de_preventas(sesion, [p.id]))[p.id]
            if all(f.estado in _TERMINADAS or f.inicia_en <= ahora for f in funciones):
                await preventas.cerrar(sesion, ctx.redis, None, p.id, ahora)
                return
            if estado == "abierta":
                vigentes = [
                    f.id for f in funciones if f.estado == "en_preventa" and f.inicia_en > ahora
                ]
                libres, apartados = await inventario.disponibilidad(sesion, vigentes)
                if libres == 0 and apartados == 0:
                    agotada = await _agotar(sesion, p.id, ahora)
                    if agotada is not None:
                        estado = "agotada"
                        p = agotada
                elif libres == 0:
                    en_pausa = True
        if estado == "agotada":
            await servicio.sembrar(ctx.redis, p, ahora)  # agotada tambien en Redis

    await servicio.tick(
        ctx.redis,
        servicio.ambito_de_preventa(p.id),
        vivos,
        cfg,
        ahora,
        ritmo_por_min=p.ritmo_admision_por_min,
        en_pausa=en_pausa,
        retener=estado != "abierta",
    )


async def _abrir_en_postgresql(ctx: Any, p: Any, ahora: datetime) -> str:
    """E09 §6.3: ``preventa programada → abierta`` y sus funciones ``programada → en_preventa``,
    en una transaccion. Devuelve el estado que quedo en la base."""
    async with ctx.bd.transaccion() as sesion:
        abierta = await repositorio.transicion(sesion, p.id, ("programada",), "abierta", ahora)
        if abierta is None:  # otro ciclo la movio antes
            return await repositorio.estado_de(sesion, p.id) or p.estado
        await catalogo.abrir_funciones_de_preventa(sesion, p.id)
    _registro.info("preventa_abierta", preventa_id=str(p.id))
    return "abierta"


async def _agotar(sesion: Any, preventa_id: Any, ahora: datetime) -> Any:
    """E09 §6.5: ``abierta → agotada`` con ``preventa.agotada`` en la bandeja de salida."""
    agotada = await repositorio.transicion(sesion, preventa_id, ("abierta",), "agotada", ahora)
    if agotada is not None:
        await outbox.publicar(
            sesion,
            "preventa.agotada",
            preventa_id,
            {"preventa_id": str(preventa_id)},
            ahora=ahora,
        )
    return agotada
