"""Scripts Lua de la fila contra un Redis real (E09 §6; T-036).

Las preventas (T-037) aun no tienen tabla: aqui se prepara su ``estado`` a mano en Redis, como lo
dejara T-037, para probar la cubeta, la apertura y el cupo entre ambitos.
"""

import math
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from redis.asyncio import Redis

from kuntur.fila import scripts, servicio
from kuntur.fila.servicio import GENERAL, Configuracion, clave
from kuntur.plataforma.errores import ErrorDeNegocio, ServicioNoDisponible

T0 = datetime(2026, 11, 17, 15, 0, tzinfo=UTC)
CFG = Configuracion(ritmo_general_por_min=500, max_activos=2000, pase_ms=600_000, sondeo_seg=6)


@pytest.fixture
async def redis(url_redis: str) -> AsyncIterator[Redis]:
    cliente = Redis.from_url(url_redis)
    await cliente.flushdb()
    yield cliente
    await cliente.flushdb()
    await cliente.aclose()


def _ms(momento: datetime) -> int:
    return int(momento.timestamp() * 1000)


async def _preventa(
    redis: Redis, *, estado: str = "abierta", abre_en: datetime = T0, max_activos: int = 2000
) -> str:
    """El ``estado`` de una preventa como lo dejara T-037 (E02 §13)."""
    ambito = f"preventa-{uuid.uuid4()}"
    await redis.hset(
        clave(ambito, "estado"),
        mapping={
            "estado": estado,
            "admitidos_hasta": 0,
            "ritmo_por_min": 60,
            "max_activos": max_activos,
            "fichas": 0,
            "ultimo_tick_ms": _ms(T0),
            "abre_en_ms": _ms(abre_en),
        },
    )
    return ambito


async def _poner_en_espera(redis: Redis, ambito: str, n: int) -> None:
    """``n`` turnos en espera sin admitir a nadie (el ``unirse`` de una preventa sin fichas)."""
    for _ in range(n):
        t = await servicio.unirse_en(redis, ambito, uuid.uuid4(), CFG, [ambito], T0)
        assert t["estado_turno"] == "en_espera", t


async def _admitidos(redis: Redis, ambito: str) -> int:
    return int(await redis.zcard(clave(ambito, "activos")))


# --- general -----------------------------------------------------------------------------------


async def test_general_admite_de_inmediato_y_repetir_da_el_mismo_turno(redis: Redis) -> None:
    cuenta = uuid.uuid4()
    primero = await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    assert primero["estado_turno"] == "admitido"
    assert primero["ordinal"] == 1
    assert primero["pase_vence_en"] is not None
    assert primero["fila"]["estado"] == "abierta"
    assert primero["fila"]["ritmo_por_min"] == 500
    assert primero["fila"]["abre_en"] is None
    otra_vez = await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    mio = await servicio.mio_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    assert otra_vez["ordinal"] == mio["ordinal"] == 1
    assert await servicio.tiene_pase(redis, GENERAL, cuenta, T0)


async def test_con_el_cupo_lleno_el_sexto_espera_y_entra_cuando_vence_un_pase(
    redis: Redis,
) -> None:
    cfg = Configuracion(500, 5, 600_000, 6)
    cuentas = [uuid.uuid4() for _ in range(6)]
    turnos = [await servicio.unirse_en(redis, GENERAL, c, cfg, [GENERAL], T0) for c in cuentas]
    assert [t["estado_turno"] for t in turnos] == ["admitido"] * 5 + ["en_espera"]
    # Con el cupo lleno, el tick no admite aunque haya fichas.
    assert await servicio.tick(redis, GENERAL, [GENERAL], cfg, T0 + timedelta(seconds=1)) == 0
    # Vencen los cinco pases: el sexto entra en el siguiente ciclo.
    despues = T0 + timedelta(milliseconds=600_001)
    assert await servicio.tick(redis, GENERAL, [GENERAL], cfg, despues) == 1
    sexto = await servicio.mio_en(redis, GENERAL, cuentas[5], cfg, [GENERAL], despues)
    assert sexto["estado_turno"] == "admitido"
    assert sexto["fila"]["admitidos_hasta"] == 6


async def test_el_cupo_de_un_ambito_descuenta_los_activos_de_los_demas(redis: Redis) -> None:
    """E09 §6.1: min(max_activos, fila_max_activos − activos de los demas)."""
    cfg = Configuracion(500, 5, 600_000, 6)
    otro = await _preventa(redis)
    vence = T0 + timedelta(minutes=10)
    await servicio.otorgar_pases(redis, otro, [uuid.uuid4() for _ in range(3)], vence)
    # Un pase vencido de otro ambito no ocupa cupo.
    await servicio.otorgar_pases(redis, otro, [uuid.uuid4()], T0 - timedelta(seconds=1))
    vivos = [GENERAL, otro]
    turnos = [
        await servicio.unirse_en(redis, GENERAL, uuid.uuid4(), cfg, vivos, T0) for _ in range(3)
    ]
    assert [t["estado_turno"] for t in turnos] == ["admitido", "admitido", "en_espera"]


async def test_pase_vencido_da_un_turno_nuevo_al_final(redis: Redis) -> None:
    """CB-34, RN-41."""
    cuenta = uuid.uuid4()
    t = await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    for _ in range(3):
        await servicio.unirse_en(redis, GENERAL, uuid.uuid4(), CFG, [GENERAL], T0)
    despues = T0 + timedelta(seconds=601)
    assert not await servicio.tiene_pase(redis, GENERAL, cuenta, despues)
    with pytest.raises(ErrorDeNegocio) as e:
        await servicio.mio_en(redis, GENERAL, cuenta, CFG, [GENERAL], despues)
    assert e.value.codigo == "NO_ENCONTRADO"
    nuevo = await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], despues)
    assert nuevo["ordinal"] == 5 > t["ordinal"]
    assert nuevo["estado_turno"] == "admitido"


async def test_liberar_cupo_consume_el_pase_y_el_siguiente_turno_es_nuevo(redis: Redis) -> None:
    cuenta = uuid.uuid4()
    await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    await servicio.liberar_cupo(redis, GENERAL, cuenta)
    assert not await servicio.tiene_pase(redis, GENERAL, cuenta, T0)
    nuevo = await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    assert nuevo["ordinal"] == 2


async def test_salir_deja_la_fila_y_el_pase(redis: Redis) -> None:
    cuenta = uuid.uuid4()
    await servicio.unirse_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)
    await servicio._ejecutar(redis, scripts.SALIR, servicio._claves(GENERAL), [str(cuenta)])
    assert not await servicio.tiene_pase(redis, GENERAL, cuenta, T0)
    with pytest.raises(ErrorDeNegocio):
        await servicio.mio_en(redis, GENERAL, cuenta, CFG, [GENERAL], T0)


# --- cubeta (E09 §6.4): ritmo × t ± 1 por ciclo ---------------------------------------------------


@pytest.mark.parametrize(
    ("ritmo", "pasos_ms"),
    [
        (60, [1000] * 90),
        (500, [1000] * 90),
        (90, [1000] * 90),  # 1,5 por ciclo: fracciones acumuladas
        (7, [1000] * 90),  # menos de 1 por ciclo
        (500, [700, 1300, 1000, 950, 1050] * 18),  # ciclos irregulares
    ],
)
async def test_la_cubeta_admite_ritmo_por_t_mas_menos_1_en_cada_ciclo(
    redis: Redis, ritmo: int, pasos_ms: list[int]
) -> None:
    ambito = await _preventa(redis)
    await _poner_en_espera(redis, ambito, 2000)
    ahora, transcurrido = T0, 0
    for paso in pasos_ms:
        ahora += timedelta(milliseconds=paso)
        transcurrido += paso
        await servicio.tick(redis, ambito, [ambito], CFG, ahora, ritmo_por_min=ritmo)
        esperado = ritmo * transcurrido / 60_000
        admitidos = await _admitidos(redis, ambito)
        assert abs(admitidos - esperado) <= 1, (transcurrido, admitidos, esperado)
    # Error < 10 % en el minuto (RNF-ESP-02) cuando el ritmo da al menos 10 por minuto.
    if ritmo >= 10:
        assert math.isclose(await _admitidos(redis, ambito), ritmo * 1.5, rel_tol=0.1)


async def test_tras_un_hueco_largo_la_cubeta_no_pasa_de_la_rafaga(redis: Redis) -> None:
    """dt se limita a 5 s y las fichas a 10 s de ritmo."""
    ambito = await _preventa(redis)
    await _poner_en_espera(redis, ambito, 500)
    admitidos = await servicio.tick(
        redis, ambito, [ambito], CFG, T0 + timedelta(minutes=10), ritmo_por_min=600
    )
    assert admitidos == 50  # 600/min × 5 s


async def test_en_pausa_no_admite_y_al_seguir_admite(redis: Redis) -> None:
    ambito = await _preventa(redis)
    await _poner_en_espera(redis, ambito, 10)
    t1 = T0 + timedelta(seconds=2)
    assert (
        await servicio.tick(redis, ambito, [ambito], CFG, t1, ritmo_por_min=60, en_pausa=True) == 0
    )
    assert (
        await servicio.tick(
            redis, ambito, [ambito], CFG, t1 + timedelta(seconds=1), ritmo_por_min=60
        )
        >= 1
    )


async def test_admitidos_hasta_sigue_al_mayor_ordinal_admitido(redis: Redis) -> None:
    ambito = await _preventa(redis)
    await _poner_en_espera(redis, ambito, 5)
    await servicio.tick(redis, ambito, [ambito], CFG, T0 + timedelta(seconds=2), ritmo_por_min=60)
    interno = await servicio._ejecutar(
        redis, scripts.INTERNO, servicio._claves(ambito), [str(_ms(T0))]
    )
    estado = servicio._hash(interno[0])
    assert estado["admitidos_hasta"] == "2"
    # Vaciada la espera, admitidos_hasta = seq.
    await servicio.tick(redis, ambito, [ambito], CFG, T0 + timedelta(seconds=7), ritmo_por_min=60)
    assert await redis.hget(clave(ambito, "estado"), "admitidos_hasta") == b"5"


# --- apertura (E09 §6.3) --------------------------------------------------------------------------


async def test_la_primera_operacion_tras_abre_en_abre_y_sortea_la_sala_previa(redis: Redis) -> None:
    abre = T0 + timedelta(hours=1)
    ambito = await _preventa(redis, estado="programada", abre_en=abre)
    vivos = [ambito]
    cuentas = [uuid.uuid4() for _ in range(200)]
    antes = abre - timedelta(milliseconds=1)
    for c in cuentas:
        t = await servicio.unirse_en(redis, ambito, c, CFG, vivos, antes)
        assert t["estado_turno"] == "antes_de_apertura"
        assert t["ordinal"] is None
    assert (await servicio.mio_en(redis, ambito, cuentas[0], CFG, vivos, antes))["ordinal"] is None
    # Un tick antes de la hora no abre.
    await servicio.tick(redis, ambito, vivos, CFG, antes, ritmo_por_min=60)
    assert await redis.hget(clave(ambito, "estado"), "estado") == b"programada"

    # La consulta de turnos/mio a la hora exacta abre la fila (no hace falta el trabajo).
    primero = await servicio.mio_en(redis, ambito, cuentas[0], CFG, vivos, abre)
    assert primero["estado_turno"] == "en_espera"
    assert primero["fila"]["estado"] == "abierta"
    ordinales = [
        (await servicio.mio_en(redis, ambito, c, CFG, vivos, abre))["ordinal"] for c in cuentas
    ]
    assert sorted(ordinales) == list(range(1, 201))
    assert ordinales != list(range(1, 201)), "el orden de la sala previa debe ser aleatorio"
    # Quien llega despues de abrir va al final, por orden de llegada.
    tarde = await servicio.unirse_en(redis, ambito, uuid.uuid4(), CFG, vivos, abre)
    assert tarde["ordinal"] == 201
    assert tarde["estado_turno"] == "en_espera", "la apertura deja fichas = 0"
    assert await redis.hget(clave(ambito, "estado"), "fichas") == b"0"


async def test_agotada_responde_FILA_AGOTADA(redis: Redis) -> None:
    ambito = await _preventa(redis, estado="agotada")
    with pytest.raises(ErrorDeNegocio) as e:
        await servicio.unirse_en(redis, ambito, uuid.uuid4(), CFG, [ambito], T0)
    assert e.value.codigo == "FILA_AGOTADA"


async def test_una_preventa_sin_estado_no_existe(redis: Redis) -> None:
    with pytest.raises(ErrorDeNegocio) as e:
        await servicio.unirse_en(redis, f"preventa-{uuid.uuid4()}", uuid.uuid4(), CFG, [], T0)
    assert e.value.codigo == "NO_ENCONTRADO"


# --- sin Redis (E09 §6.6, CB-37) ------------------------------------------------------------------


async def test_sin_redis_la_fila_responde_503_y_el_pase_falla_segun_el_ambito() -> None:
    caido = Redis(host="127.0.0.1", port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    try:
        with pytest.raises(ServicioNoDisponible) as e:
            await servicio.unirse_en(caido, GENERAL, uuid.uuid4(), CFG, [GENERAL], T0)
        assert e.value.reintentar_seg == 5
        # general: falla abierta.
        assert await servicio.tiene_pase(caido, GENERAL, uuid.uuid4(), T0)
        # preventa: falla cerrada.
        with pytest.raises(ServicioNoDisponible):
            await servicio.exigir_pase(caido, f"preventa-{uuid.uuid4()}", uuid.uuid4(), T0)
        # Liberar y extender son de mejor esfuerzo: no lanzan.
        await servicio.liberar_cupo(caido, GENERAL, uuid.uuid4())
        await servicio.extender_cupo(caido, GENERAL, uuid.uuid4(), T0)
    finally:
        await caido.aclose()
