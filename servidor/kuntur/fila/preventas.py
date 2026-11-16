"""Preventas: configuracion, estados y limites (E07 §5, E06 §6, E05 §2.6, E09 §3 y §6.3–6.5).

``preventa`` es la configuracion durable (PostgreSQL); la cola vive en Redis. Cada cambio se copia
al estado de su fila despues del ``COMMIT`` (``servicio.sembrar``, mejor esfuerzo: si Redis no
responde, ``admitir_fila`` lo copia en el ciclo siguiente). Nunca se llama a Redis con la
transaccion abierta.

Transiciones (E05 §2.6), siempre ``UPDATE … WHERE estado = <origen>``:
``programada → abierta`` y ``abierta → agotada`` las hace ``admitir_fila``;
``abierta|agotada → cerrada``, la gerencia (``POST …/cierre``) o ``admitir_fila`` cuando todas sus
funciones ya empezaron (E02 §9).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import SISTEMA, Actor, registrar
from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas.fachada import Usuario
from kuntur.fila import repositorio, servicio
from kuntur.plataforma.bd import al_confirmar
from kuntur.plataforma.errores import ErrorDeNegocio, ServicioNoDisponible
from kuntur.plataforma.reloj import en_lima

_registro = structlog.get_logger("kuntur.fila")


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


def vista(p: Any, funcion_ids: Sequence[UUID]) -> dict[str, Any]:
    """``preventa`` de E07 §5 (el diseno no fija su forma: duda 70 de la verificadora). Los campos
    son las columnas de E06 §6 con sus nombres, mas el ambito y las funciones."""
    return {
        "id": str(p.id),
        "pelicula_id": str(p.pelicula_id),
        "nombre": p.nombre,
        "inicia_en": en_lima(p.inicia_en),
        "ritmo_admision_por_min": p.ritmo_admision_por_min,
        "max_activos": p.max_activos,
        "max_asientos_por_compra": p.max_asientos_por_compra,
        "max_asientos_por_cuenta": p.max_asientos_por_cuenta,
        "estado": p.estado,
        "ambito": servicio.ambito_de_preventa(p.id),
        "funcion_ids": [str(f) for f in funcion_ids],
        "creado_en": en_lima(p.creado_en),
        "cerrada_en": None if p.cerrada_en is None else en_lima(p.cerrada_en),
    }


async def _vista(sesion: AsyncSession, p: Any) -> dict[str, Any]:
    funciones = (await catalogo.funciones_de_preventas(sesion, [p.id]))[p.id]
    return vista(p, [f.id for f in funciones])


def _sembrar_al_confirmar(sesion: AsyncSession, redis: Any, p: Any, ahora: datetime) -> None:
    """Despues del ``COMMIT``, copia a Redis la fila ya cambiada (``p``, leida en la transaccion).
    Si Redis no responde, la copia ``admitir_fila`` en el ciclo siguiente."""

    async def copiar() -> None:
        try:
            await servicio.sembrar(redis, p, ahora)
        except ServicioNoDisponible:
            _registro.warning("preventa_no_copiada_a_redis")

    al_confirmar(sesion, copiar)


# --- validaciones ------------------------------------------------------------------------


async def _validar_funciones(
    sesion: AsyncSession, pelicula_id: UUID, funcion_ids: Sequence[UUID], preventa_id: UUID | None
) -> None:
    """E07 §5: toda funcion debe estar ``programada`` y sin otra preventa (``ESTADO_INVALIDO``).
    Que sea de la misma pelicula no lo dice el diseno; se exige (lo conservador)."""
    if not funcion_ids:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Una preventa tiene al menos una funcion.",
            errores=[{"campo": "funcion_ids", "mensaje": "Vacio"}],
        )
    funciones = await catalogo.funciones_basicas(sesion, funcion_ids)
    faltan = [str(i) for i in funcion_ids if i not in funciones]
    if faltan:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe una de las funciones.", funcion_ids=faltan)
    ajenas = [str(f.id) for f in funciones.values() if f.pelicula_id != pelicula_id]
    if ajenas:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Las funciones de una preventa son de su pelicula.",
            errores=[{"campo": "funcion_ids", "mensaje": "De otra pelicula"}],
            funcion_ids=ajenas,
        )
    no_disponibles = [
        str(f.id)
        for f in funciones.values()
        if f.estado != "programada" or f.preventa_id not in (None, preventa_id)
    ]
    if no_disponibles:
        raise ErrorDeNegocio(
            "ESTADO_INVALIDO",
            "Las funciones de una preventa deben estar programadas y sin otra preventa.",
            funcion_ids=no_disponibles,
        )


async def _exigir_pelicula_libre(
    sesion: AsyncSession, pelicula_id: UUID, salvo: UUID | None
) -> None:
    if await repositorio.otra_viva_de_pelicula(sesion, pelicula_id, salvo):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La pelicula ya tiene otra preventa viva.")


async def _asignar(sesion: AsyncSession, preventa_id: UUID, funcion_ids: Sequence[UUID]) -> None:
    asignadas = await catalogo.asignar_preventa(sesion, funcion_ids, preventa_id)
    if asignadas != set(funcion_ids):
        # Otra transaccion cambio una funcion entre la validacion y el UPDATE.
        raise ErrorDeNegocio(
            "ESTADO_INVALIDO",
            "Las funciones de una preventa deben estar programadas y sin otra preventa.",
        )


def _es_viva_uq(e: IntegrityError) -> bool:
    return "preventa_viva_uq" in str(e.orig)


# --- administracion (E07 §5) -----------------------------------------------------------


async def listar(sesion: AsyncSession) -> list[dict[str, Any]]:
    filas = await repositorio.listar(sesion)
    funciones = await catalogo.funciones_de_preventas(sesion, [p.id for p in filas])
    return [vista(p, [f.id for f in funciones[p.id]]) for p in filas]


@dataclass(frozen=True)
class PreventaNueva:
    pelicula_id: UUID
    nombre: str
    inicia_en: datetime
    ritmo_admision_por_min: int
    max_asientos_por_compra: int
    max_asientos_por_cuenta: int
    funcion_ids: tuple[UUID, ...]
    estado: str = "programada"  # la semilla crea ``fn_preventa`` ya abierta (V03 §3.6)


async def insertar(
    sesion: AsyncSession, nueva: PreventaNueva, creado_por: UUID, ahora: datetime
) -> Any:
    """Valida, inserta y asigna las funciones. Sin auditoria ni Redis: los pone quien llama."""
    funcion_ids = list(dict.fromkeys(nueva.funcion_ids))
    await _validar_funciones(sesion, nueva.pelicula_id, funcion_ids, None)
    await _exigir_pelicula_libre(sesion, nueva.pelicula_id, None)
    preventa_id = uuid6.uuid7()
    try:
        async with sesion.begin_nested():
            await repositorio.insertar(
                sesion,
                {
                    "id": preventa_id,
                    "pelicula_id": nueva.pelicula_id,
                    "nombre": nueva.nombre,
                    "inicia_en": nueva.inicia_en,
                    "ritmo_admision_por_min": nueva.ritmo_admision_por_min,
                    "max_activos": 2000,  # E06 §6 DEFAULT; E07 §5 no lo recibe
                    "max_asientos_por_compra": nueva.max_asientos_por_compra,
                    "max_asientos_por_cuenta": nueva.max_asientos_por_cuenta,
                    "estado": nueva.estado,
                    "creado_por": creado_por,
                    "creado_en": ahora,
                },
            )
    except IntegrityError as e:
        if _es_viva_uq(e):
            raise ErrorDeNegocio(
                "ESTADO_INVALIDO", "La pelicula ya tiene otra preventa viva."
            ) from None
        raise
    await _asignar(sesion, preventa_id, funcion_ids)
    if nueva.estado == "abierta":
        await catalogo.abrir_funciones_de_preventa(sesion, preventa_id)
    return await repositorio.obtener(sesion, preventa_id)


async def crear(
    sesion: AsyncSession, redis: Any, usuario: Usuario, nueva: PreventaNueva, ahora: datetime
) -> dict[str, Any]:
    """``POST /admin/preventas``. Al confirmar, crea ``kc:fila:preventa-<id>:estado``."""
    p = await insertar(sesion, nueva, usuario.cuenta_id, ahora)
    await registrar(
        sesion,
        _actor(usuario),
        "preventa.creada",
        "preventa",
        str(p.id),
        {
            "pelicula_id": str(p.pelicula_id),
            "inicia_en": p.inicia_en.isoformat(),
            "ritmo_admision_por_min": p.ritmo_admision_por_min,
            "max_asientos_por_compra": p.max_asientos_por_compra,
            "max_asientos_por_cuenta": p.max_asientos_por_cuenta,
            "funcion_ids": [str(f) for f in nueva.funcion_ids],
        },
        ahora=ahora,
    )
    _sembrar_al_confirmar(sesion, redis, p, ahora)
    return await _vista(sesion, p)


async def _bloquear(sesion: AsyncSession, preventa_id: UUID) -> Any:
    p = await repositorio.obtener(sesion, preventa_id, bloquear=True)
    if p is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa preventa.")
    return p


def _comparable(valor: Any) -> Any:
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, UUID):
        return str(valor)
    return valor


async def modificar(
    sesion: AsyncSession,
    redis: Any,
    usuario: Usuario,
    preventa_id: UUID,
    cambios: Mapping[str, Any],
    ahora: datetime,
) -> dict[str, Any]:
    """``PATCH /admin/preventas/{id}``: solo si ``programada`` y aun no llego su inicio (la fila
    puede abrirse en Redis a esa hora aunque PostgreSQL todavia no lo sepa)."""
    p = await _bloquear(sesion, preventa_id)
    if p.estado != "programada" or p.inicia_en <= ahora:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se modifica una preventa programada.")
    pelicula_id = cambios.get("pelicula_id", p.pelicula_id)
    funcion_ids: list[UUID] | None = (
        list(dict.fromkeys(cambios["funcion_ids"])) if "funcion_ids" in cambios else None
    )
    if pelicula_id != p.pelicula_id or funcion_ids is not None:
        actuales = (await catalogo.funciones_de_preventas(sesion, [p.id]))[p.id]
        finales = funcion_ids if funcion_ids is not None else [f.id for f in actuales]
        await _validar_funciones(sesion, pelicula_id, finales, p.id)
    if pelicula_id != p.pelicula_id:
        await _exigir_pelicula_libre(sesion, pelicula_id, p.id)
    antes = {c: _comparable(getattr(p, c)) for c in repositorio.CAMPOS_MODIFICABLES if c in cambios}
    try:
        async with sesion.begin_nested():
            nueva = await repositorio.modificar(sesion, p.id, cambios)
    except IntegrityError as e:
        if _es_viva_uq(e):
            raise ErrorDeNegocio(
                "ESTADO_INVALIDO", "La pelicula ya tiene otra preventa viva."
            ) from None
        raise
    if nueva is None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se modifica una preventa programada.")
    if funcion_ids is not None:
        await _asignar(sesion, p.id, funcion_ids)
        await catalogo.soltar_preventa(sesion, p.id, funcion_ids)
    despues = {c: _comparable(getattr(nueva, c)) for c in antes}
    datos: dict[str, Any] = {"antes": antes, "despues": despues}
    if funcion_ids is not None:
        datos["funcion_ids"] = [str(f) for f in funcion_ids]
    await registrar(
        sesion, _actor(usuario), "preventa.modificada", "preventa", str(p.id), datos, ahora=ahora
    )
    _sembrar_al_confirmar(sesion, redis, nueva, ahora)
    return await _vista(sesion, nueva)


async def cambiar_ritmo(
    sesion: AsyncSession,
    redis: Any,
    usuario: Usuario,
    preventa_id: UUID,
    ritmo: int,
    ahora: datetime,
) -> dict[str, Any]:
    """``PUT /admin/preventas/{id}/ritmo``: sin detener nada. ``admitir_fila`` lee el ritmo de
    la tabla en cada ciclo (1 s) y el estado publico lo muestra en cuanto se copia a Redis, asi
    que aplica en ≤ 2 s (RNF-ESP-02, CB-38)."""
    p = await _bloquear(sesion, preventa_id)
    nueva = await repositorio.cambiar_ritmo(sesion, p.id, ritmo)
    if nueva is None:  # no puede pasar con la fila bloqueada
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa preventa.")
    await registrar(
        sesion,
        _actor(usuario),
        "preventa.ritmo_cambiado",
        "preventa",
        str(p.id),
        {"antes": p.ritmo_admision_por_min, "despues": ritmo},
        ahora=ahora,
    )
    _sembrar_al_confirmar(sesion, redis, nueva, ahora)
    return await _vista(sesion, nueva)


async def cerrar(
    sesion: AsyncSession, redis: Any, usuario: Usuario | None, preventa_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """``POST /admin/preventas/{id}/cierre`` (``usuario``) o el cierre automatico (``None``).
    E05 §2.6: solo ``abierta`` o ``agotada → cerrada``; una ``programada`` no se cierra
    (``ESTADO_INVALIDO``). Cerrar otra vez una cerrada devuelve lo mismo, sin otro registro."""
    p = await _bloquear(sesion, preventa_id)
    if p.estado == "cerrada":
        return await _vista(sesion, p)
    nueva = await repositorio.transicion(sesion, p.id, ("abierta", "agotada"), "cerrada", ahora)
    if nueva is None:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Solo se cierra una preventa abierta o agotada.")
    await registrar(
        sesion,
        SISTEMA if usuario is None else _actor(usuario),
        "preventa.cerrada",
        "preventa",
        str(p.id),
        {"antes": p.estado, "despues": "cerrada"},
        ahora=ahora,
    )
    _sembrar_al_confirmar(sesion, redis, nueva, ahora)
    return await _vista(sesion, nueva)


# --- para otros modulos ------------------------------------------------------------------


@dataclass(frozen=True)
class Limites:
    """E09 §3 reglas 1 y 2 de una funcion en preventa."""

    preventa_id: UUID
    pelicula_id: UUID
    max_asientos_por_compra: int
    max_asientos_por_cuenta: int


async def limites_de_preventa(sesion: AsyncSession, preventa_id: UUID | None) -> Limites | None:
    """Los limites de la preventa de una funcion mientras tiene ambito propio (``programada``,
    ``abierta`` o ``agotada``); ``None`` sin preventa o con la preventa cerrada."""
    if preventa_id is None:
        return None
    p = await repositorio.obtener(sesion, preventa_id)
    if p is None or p.estado not in repositorio.VIVAS:
        return None
    return Limites(p.id, p.pelicula_id, p.max_asientos_por_compra, p.max_asientos_por_cuenta)


async def preventa_de_pelicula(sesion: AsyncSession, pelicula_id: UUID) -> dict[str, Any] | None:
    """``preventa`` de ``GET /peliculas/{id}`` (E07 §4): ``{id, inicia_en, estado}`` o ``None``."""
    p = await repositorio.viva_de_pelicula(sesion, pelicula_id)
    if p is None:
        return None
    return {"id": str(p.id), "inicia_en": en_lima(p.inicia_en), "estado": p.estado}
