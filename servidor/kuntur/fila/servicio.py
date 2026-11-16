"""Fila virtual (E09 §6; E07 §5; E02 §13): turnos, admision, pase y cupo.

Todo el estado vive en Redis; cada operacion es un script Lua (``scripts.py``) que recibe la hora
del ``Reloj`` como argumento. Aqui se arma cada llamada (claves, parametros, ambitos vivos) y se
traduce su respuesta a la forma de E07 §5.

Ambitos: ``general`` siempre existe y esta abierto. Las preventas (``preventa-<id>``) llegan con
T-037: ``ambitos_vivos`` y ``existe_ambito`` son los puntos donde las suma.

Sin Redis (E09 §6.6, CB-37): las rutas de la fila responden ``503`` con ``Retry-After: 5``. La
verificacion del pase falla cerrada en una preventa y abierta en ``general`` (PostgreSQL sigue
impidiendo la doble venta).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import structlog
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.fila import scripts
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.errores import ErrorDeNegocio, ServicioNoDisponible
from kuntur.plataforma.reloj import en_lima

GENERAL = "general"
REINTENTO_SIN_REDIS_SEG = 5  # E09 §6.6
_PATRON_AMBITO = re.compile(
    r"^(general|preventa-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)
# Lo que el cliente de Redis lanza cuando Redis no responde (pausado, caido, sin red).
FALLAS_REDIS: tuple[type[BaseException], ...] = (RedisError, OSError, TimeoutError)

_registro = structlog.get_logger("kuntur.fila")


# --- claves (E02 §13) ---------------------------------------------------------------------


def clave(ambito: str, parte: str) -> str:
    return f"kc:fila:{ambito}:{parte}"


def clave_activos(ambito: str) -> str:
    return clave(ambito, "activos")


def _claves(ambito: str, otros: Sequence[str] = ()) -> list[str]:
    propias = [clave(ambito, p) for p in ("estado", "seq", "previa", "espera", "turnos", "activos")]
    return propias + [clave_activos(o) for o in otros if o != ambito]


def _ms(momento: datetime) -> int:
    return int(momento.timestamp() * 1000)


def _de_ms(ms: float) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


# --- ambitos -------------------------------------------------------------------------------


def ambito_de(preventa_id: UUID | None) -> str:
    """E09 §6.1. Sin la tabla de preventas (T-037), una funcion con preventa usa su ambito
    ``preventa-<id>`` y las demas el ``general``. T-037 mira tambien el estado de la preventa."""
    return GENERAL if preventa_id is None else f"preventa-{preventa_id}"


async def ambitos_vivos(sesion: AsyncSession) -> list[str]:
    """Ambitos cuyo cupo se reparte (E09 §6.1). T-037 suma las preventas ``abierta``,
    ``programada`` y ``agotada``."""
    del sesion
    return [GENERAL]


async def existe_ambito(sesion: AsyncSession, ambito: str) -> bool:
    """``general`` siempre; una preventa, cuando exista su tabla (T-037)."""
    del sesion
    return _PATRON_AMBITO.fullmatch(ambito) is not None and ambito == GENERAL


async def _exigir_ambito(sesion: AsyncSession, ambito: str) -> None:
    if not await existe_ambito(sesion, ambito):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa fila.")


# --- parametros ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Configuracion:
    ritmo_general_por_min: int
    max_activos: int
    pase_ms: int
    sondeo_seg: int


async def configuracion(sesion: AsyncSession) -> Configuracion:
    return Configuracion(
        ritmo_general_por_min=await parametros.valor(sesion, "fila_ritmo_general_por_min"),
        max_activos=await parametros.valor(sesion, "fila_max_activos"),
        pase_ms=await parametros.valor(sesion, "pase_duracion_seg") * 1000,
        sondeo_seg=await parametros.valor(sesion, "fila_sondeo_seg"),
    )


def _argumentos(
    ambito: str, cfg: Configuracion, ahora: datetime, ritmo: int | None, ultimo: str
) -> list[str]:
    ritmo_usado = cfg.ritmo_general_por_min if ambito == GENERAL else ritmo
    return [
        str(_ms(ahora)),
        "1" if ambito == GENERAL else "0",
        "" if ritmo_usado is None else str(ritmo_usado),
        str(cfg.max_activos),
        str(cfg.pase_ms),
        ultimo,
    ]


async def _ejecutar(redis: Any, fuente: str, claves: list[str], argumentos: list[str]) -> Any:
    """Un script, una ida a Redis (EVALSHA con respaldo en EVAL). Sin Redis → ``503``."""
    try:
        return await redis.register_script(fuente)(keys=claves, args=argumentos)
    except FALLAS_REDIS as exc:
        _registro.warning("fila_sin_redis", tipo=type(exc).__name__)
        raise _sin_redis() from None


def _sin_redis() -> ServicioNoDisponible:
    return ServicioNoDisponible(
        REINTENTO_SIN_REDIS_SEG, "La fila no responde por ahora. Reintente en unos segundos."
    )


# --- respuestas (E07 §5) -------------------------------------------------------------------


def _texto(valor: Any) -> str:
    return valor.decode() if isinstance(valor, bytes) else str(valor)


def _hash(plano: Sequence[Any]) -> dict[str, str]:
    textos = [_texto(v) for v in plano]
    return dict(zip(textos[::2], textos[1::2], strict=True))


def _entero(valor: str | None) -> int:
    return int(float(valor)) if valor else 0


def estado_fila(
    ambito: str, estado: dict[str, str], cfg: Configuracion, ahora: datetime
) -> dict[str, Any]:
    abre_en_ms = _entero(estado.get("abre_en_ms"))
    return {
        "ambito": ambito,
        "estado": estado.get("estado", "abierta"),
        # La pausa por falta de asientos libres llega con las preventas (T-037, E09 §6.5).
        "en_pausa": False,
        "abre_en": en_lima(_de_ms(abre_en_ms)) if abre_en_ms > 0 else None,
        "admitidos_hasta": _entero(estado.get("admitidos_hasta")),
        "ritmo_por_min": _entero(estado.get("ritmo_por_min")),
        "sondeo_seg": cfg.sondeo_seg,
        "generado_en": en_lima(ahora),
    }


_ESTADO_TURNO = {
    "ADMITIDO": "admitido",
    "EN_ESPERA": "en_espera",
    "ANTES_DE_APERTURA": "antes_de_apertura",
}


def turno(
    ambito: str, respuesta: Sequence[Any], cfg: Configuracion, ahora: datetime
) -> dict[str, Any]:
    """Traduce ``{tipo, ordinal, vence_ms, estado}`` de UNIRSE o MIO al ``turno`` de E07 §5."""
    tipo, ordinal, vence = (_texto(v) for v in respuesta[:3])
    admitido = tipo == "ADMITIDO"
    return {
        "ambito": ambito,
        "estado_turno": _ESTADO_TURNO[tipo],
        "ordinal": int(ordinal) if ordinal else None,
        "pase_vence_en": en_lima(_de_ms(float(vence))) if admitido else None,
        "fila": estado_fila(ambito, _hash(respuesta[3]), cfg, ahora),
    }


# --- operaciones de la API -----------------------------------------------------------------


async def _preparar(sesion: AsyncSession, ambito: str) -> tuple[Configuracion, list[str]]:
    await _exigir_ambito(sesion, ambito)
    return await configuracion(sesion), await ambitos_vivos(sesion)


async def unirse_en(
    redis: Any,
    ambito: str,
    cuenta_id: UUID,
    cfg: Configuracion,
    vivos: Sequence[str],
    ahora: datetime,
) -> dict[str, Any]:
    """El script ``unirse`` (E09 §6.2), sin PostgreSQL: lo prueba la integracion."""
    respuesta = await _ejecutar(
        redis,
        scripts.UNIRSE,
        _claves(ambito, vivos),
        _argumentos(ambito, cfg, ahora, None, str(cuenta_id)),
    )
    tipo = _texto(respuesta[0])
    if tipo == "NO_EXISTE":
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa fila.")
    if tipo == "AGOTADA":
        raise ErrorDeNegocio("FILA_AGOTADA")
    return turno(ambito, respuesta, cfg, ahora)


async def mio_en(
    redis: Any,
    ambito: str,
    cuenta_id: UUID,
    cfg: Configuracion,
    vivos: Sequence[str],
    ahora: datetime,
) -> dict[str, Any]:
    """La consulta de ``turnos/mio``, sin PostgreSQL. Tambien abre la fila si ya llego la hora
    (E09 §6.3). Un turno cuyo pase vencio o se consumio ya no es un turno: ``NO_ENCONTRADO``, y
    el cliente pide uno nuevo (duda 195)."""
    respuesta = await _ejecutar(
        redis,
        scripts.MIO,
        _claves(ambito, vivos),
        _argumentos(ambito, cfg, ahora, None, str(cuenta_id)),
    )
    if _texto(respuesta[0]) in ("NO_EXISTE", "NINGUNO"):
        raise ErrorDeNegocio("NO_ENCONTRADO", "No tiene turno en esta fila.")
    return turno(ambito, respuesta, cfg, ahora)


async def unirse(
    sesion: AsyncSession, redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """``POST /filas/{ambito}/turnos``. Repetirla devuelve el mismo turno (RN-41)."""
    cfg, vivos = await _preparar(sesion, ambito)
    return await unirse_en(redis, ambito, cuenta_id, cfg, vivos, ahora)


async def mio(
    sesion: AsyncSession, redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime
) -> dict[str, Any]:
    """``GET /filas/{ambito}/turnos/mio``."""
    cfg, vivos = await _preparar(sesion, ambito)
    return await mio_en(redis, ambito, cuenta_id, cfg, vivos, ahora)


async def salir(sesion: AsyncSession, redis: Any, ambito: str, cuenta_id: UUID) -> None:
    """``DELETE /filas/{ambito}/turnos/mio``: deja la fila y el pase (duda 196)."""
    await _exigir_ambito(sesion, ambito)
    await _ejecutar(redis, scripts.SALIR, _claves(ambito), [str(cuenta_id)])


async def estado(sesion: AsyncSession, redis: Any, ambito: str, ahora: datetime) -> dict[str, Any]:
    """``GET /filas/{ambito}/estado`` (publico)."""
    cfg, _ = await _preparar(sesion, ambito)
    respuesta = await _ejecutar(
        redis, scripts.ESTADO, _claves(ambito), _argumentos(ambito, cfg, ahora, None, "")
    )
    if _texto(respuesta[0]) == "NO_EXISTE":
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa fila.")
    return estado_fila(ambito, _hash(respuesta[1]), cfg, ahora)


# --- admision (trabajo admitir_fila) ---------------------------------------------------------


async def tick(
    redis: Any,
    ambito: str,
    vivos: Sequence[str],
    cfg: Configuracion,
    ahora: datetime,
    *,
    ritmo_por_min: int | None = None,
    en_pausa: bool = False,
) -> int:
    """E09 §6.4 para un ambito. Devuelve cuantos admitio. En ``general`` el ritmo es el
    parametro; en una preventa, el que el trabajo leyo de PostgreSQL en este ciclo (T-037)."""
    respuesta = await redis.register_script(scripts.TICK)(
        keys=_claves(ambito, vivos),
        args=_argumentos(ambito, cfg, ahora, ritmo_por_min, "1" if en_pausa else "0"),
    )
    return int(_texto(respuesta[1]))


# --- pase y cupo (E09 §6.6) ------------------------------------------------------------------


async def tiene_pase(redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime) -> bool:
    """``verificar_pase``: ``ZSCORE activos cuenta > ahora_ms``.

    Sin Redis: en ``general`` devuelve verdadero (falla abierta); en una preventa responde
    ``503`` con ``Retry-After`` (falla cerrada, RNF-ESP-05).
    """
    try:
        vence = await redis.zscore(clave_activos(ambito), str(cuenta_id))
    except FALLAS_REDIS:
        _registro.warning("fila_sin_redis", ambito_general=ambito == GENERAL)
        if ambito == GENERAL:
            return True
        raise _sin_redis() from None
    return vence is not None and float(vence) > _ms(ahora)


async def exigir_pase(redis: Any, ambito: str, cuenta_id: UUID, ahora: datetime) -> None:
    """Lo llaman el mapa, las sugerencias, apartar, el canal ``funcion:<id>`` y la compra de una
    reventa (T-040, CB-35)."""
    if not await tiene_pase(redis, ambito, cuenta_id, ahora):
        raise ErrorDeNegocio("PASE_REQUERIDO")


async def extender_cupo(redis: Any, ambito: str, cuenta_id: UUID, hasta: datetime) -> None:
    """Al apartar: el pase dura al menos hasta ``vence_en + pago_gracia_seg`` (solo sube)."""
    try:
        await redis.zadd(clave_activos(ambito), {str(cuenta_id): _ms(hasta)}, gt=True)
    except FALLAS_REDIS:
        _registro.warning("fila_cupo_no_extendido")


async def liberar_cupo(redis: Any, ambito: str, cuenta_id: UUID) -> None:
    """Compra completada: ``ZREM activos cuenta`` (E09 §6.6, S-40; duda 102: solo al terminar
    T3). El turno sigue en ``turnos``: si la persona vuelve a pedir turno, recibe uno nuevo al
    final (E09 §6.2). Mejor esfuerzo: sin Redis, el pase vence solo."""
    try:
        await redis.zrem(clave_activos(ambito), str(cuenta_id))
    except FALLAS_REDIS:
        _registro.warning("fila_cupo_no_liberado")


async def otorgar_pases(
    redis: Any, ambito: str, cuenta_ids: Sequence[UUID], hasta: datetime
) -> None:
    """Pase directo (V03 §2 ``POST /pases``): reemplaza el vencimiento de cada cuenta."""
    if cuenta_ids:
        await redis.zadd(clave_activos(ambito), {str(c): _ms(hasta) for c in cuenta_ids})


async def interno(sesion: AsyncSession, redis: Any, ambito: str, ahora: datetime) -> dict[str, Any]:
    """``GET /api/prueba/fila/{ambito}`` (V03 §2): cantidades, sin identificar a nadie."""
    await _exigir_ambito(sesion, ambito)
    crudo = await redis.register_script(scripts.INTERNO)(
        keys=_claves(ambito), args=[str(_ms(ahora))]
    )
    est = _hash(crudo[0])
    return {
        "estado": est.get("estado", "abierta" if ambito == GENERAL else None),
        "en_espera": int(_texto(crudo[1])),
        "activos": int(_texto(crudo[2])),
        "previa": int(_texto(crudo[3])),
        "fichas": float(est.get("fichas", "0")),
        "admitidos_hasta": _entero(est.get("admitidos_hasta")),
        "seq": int(_texto(crudo[4])),
    }
