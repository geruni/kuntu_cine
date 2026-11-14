"""``ServicioPagos.cobrar`` con el simulador real y el cortacircuitos en Redis (RF-SIS-03)."""

import time
import uuid
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from kuntur.pagos.adaptadores.simulada import PasarelaSimulada
from kuntur.pagos.servicio import ServicioPagos, Tiempos
from kuntur.plataforma.cortacircuitos import Cortacircuitos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import Reloj

from .conftest import SECRETA, SECRETO_WEBHOOK, Simulador


@pytest.fixture
async def entorno(
    simulador: Simulador, url_redis: str
) -> AsyncIterator[tuple[ServicioPagos, Simulador, Reloj]]:
    simulador.reiniciar()
    redis: Redis = Redis.from_url(url_redis)
    await redis.flushdb()
    reloj = Reloj(con_desfase=True, lector=redis)
    pasarela = PasarelaSimulada(simulador.url, SECRETA, SECRETO_WEBHOOK)
    servicio = ServicioPagos(pasarela, Cortacircuitos("pasarela", redis, reloj))
    try:
        yield servicio, simulador, reloj
    finally:
        simulador.falla("ninguna")
        await servicio.cerrar()
        await redis.aclose()


async def _cobrar(s: ServicioPagos, token: str, referencia: str, intento: uuid.UUID | None = None):  # type: ignore[no-untyped-def]
    return await s.cobrar(
        intento_id=intento or uuid.uuid4(),
        monto_centimos=2200,
        medio="tarjeta",
        token=token,
        referencia=referencia,
    )


async def test_cinco_cobros_caidos_abren_y_el_sexto_se_rechaza_al_instante(
    entorno: tuple[ServicioPagos, Simulador, Reloj],
) -> None:
    s, sim, reloj = entorno
    s.tiempos = Tiempos(esperas_s=(0.01, 0.01))  # la regla de reintentos ya se prueba aparte
    tokens = [sim.token_tarjeta("aprobado") for _ in range(6)]
    sim.falla("caida")
    for i in range(5):
        await s.permitir_cobro()
        assert await _cobrar(s, tokens[i], f"KC-CAIDA{i}") is None
    assert await s.cortacircuitos.estado() == "abierto"

    sim.falla("ninguna")
    inicio = time.monotonic()
    with pytest.raises(ErrorDeNegocio) as exc:
        await s.permitir_cobro()
    assert time.monotonic() - inicio < 0.1
    assert exc.value.codigo == "PASARELA_NO_DISPONIBLE"
    assert int(exc.value.cabeceras["Retry-After"]) == 30
    assert sim.cargos() == []

    # A los 30 s: semiabierto, una llamada de prueba; su exito cierra el circuito.
    reloj.fijar_desfase_local(31)
    await s.permitir_cobro()
    r = await _cobrar(s, tokens[5], "KC-PRUEBA")
    assert r is not None and r.estado == "aprobado"
    assert await s.cortacircuitos.estado() == "cerrado"


async def test_rechazos_de_negocio_no_abren_el_cortacircuitos(
    entorno: tuple[ServicioPagos, Simulador, Reloj],
) -> None:
    s, sim, _ = entorno
    for i in range(6):
        await s.permitir_cobro()
        r = await _cobrar(s, sim.token_tarjeta("fondos_insuficientes"), f"KC-FONDOS{i}")
        assert r is not None and r.motivo == "fondos_insuficientes"
    assert await s.cortacircuitos.estado() == "cerrado"


async def test_error_500_pasajero_se_resuelve_con_reintento_y_un_solo_cargo(
    entorno: tuple[ServicioPagos, Simulador, Reloj],
) -> None:
    """Como CA-RF-SIS-03-3: ``error_500`` durante 1 s, menos que las esperas de 0,5 s y 1,5 s."""
    s, sim, _ = entorno
    token = sim.token_tarjeta("aprobado")
    sim.falla("error_500", duracion_seg=1)
    r = await _cobrar(s, token, "KC-500")
    assert r is not None and r.estado == "aprobado"
    assert [c["referencia"] for c in sim.cargos()] == ["KC-500"]


@pytest.mark.parametrize("comportamiento", ["error_500_despues", "cortar"])
async def test_cobro_hecho_sin_respuesta_se_recupera_con_la_misma_clave(
    entorno: tuple[ServicioPagos, Simulador, Reloj], comportamiento: str
) -> None:
    """La pasarela cobro y respondio ``500`` (…0127) o corto la conexion (…0135): el reintento
    con la **misma** clave devuelve ese cargo y no cobra otra vez (G01 §4)."""
    s, sim, _ = entorno
    intento = uuid.uuid4()
    r = await _cobrar(s, sim.token_tarjeta(comportamiento), "KC-UNO", intento)
    assert r is not None and r.estado == "aprobado"
    assert r.clave_idempotencia == str(intento)
    (cargo,) = sim.cargos()
    assert cargo["clave_idempotencia"] == str(intento)
    assert await s.cortacircuitos.estado() == "cerrado"
