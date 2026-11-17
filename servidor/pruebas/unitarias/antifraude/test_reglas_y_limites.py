"""Reglas y limites de E09 §13 sin base de datos ni Redis (T-043)."""

from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest

from kuntur.antifraude import dominio, servicio
from kuntur.antifraude.dominio import Cubeta, EstadoCubeta, Ventana
from kuntur.antifraude.limites import ContadorMemoria, Limitador, clave
from kuntur.plataforma.cripto import IndiceCiego
from kuntur.plataforma.errores import ErrorDeNegocio

# --- ventana deslizante ----------------------------------------------------------------------


def test_ventana_deja_pasar_hasta_el_maximo_y_rechaza_el_siguiente() -> None:
    v = Ventana(3, 600)
    assert dominio.decidir_ventana([0, 1, 2], 3, v).permitida is False
    assert dominio.decidir_ventana([0, 1], 3, v).permitida is True


def test_ventana_es_deslizante_y_no_se_reinicia_al_cambiar_de_minuto() -> None:
    """10 por minuto: 10 usos a los 59 s no permiten otros 10 a los 61 s."""
    v = Ventana(10, 60)
    usos = [59_000.0 + i for i in range(10)]
    assert dominio.decidir_ventana(usos, 61_000, v).permitida is False
    # Se libera cuando el primero de los 10 sale de la ventana.
    assert dominio.decidir_ventana(usos, 119_001, v).permitida is True


def test_retry_after_de_la_ventana_es_lo_que_falta_para_liberar_un_cupo() -> None:
    d = dominio.decidir_ventana([0.0, 100_000.0, 200_000.0], 300_000, Ventana(3, 600))
    assert d == dominio.Decision(False, 300)  # el de t=0 sale a los 600 s


def test_retry_after_nunca_es_cero_y_redondea_hacia_arriba() -> None:
    assert dominio.segundos_de_espera(0) == 1
    assert dominio.segundos_de_espera(1) == 1
    assert dominio.segundos_de_espera(1001) == 2


# --- cubeta ----------------------------------------------------------------------------------


def test_cubeta_llena_deja_pasar_la_rafaga_y_luego_el_ritmo() -> None:
    c = Cubeta(5, 10)
    estado = None
    resultados = []
    for _ in range(11):
        d, estado = dominio.decidir_cubeta(estado, 0, c)
        resultados.append(d.permitida)
    assert resultados == [True] * 10 + [False]
    # 200 ms despues hay una ficha mas (5 por segundo).
    d, estado = dominio.decidir_cubeta(estado, 200, c)
    assert d.permitida is True
    d, _ = dominio.decidir_cubeta(estado, 200, c)
    assert d == dominio.Decision(False, 1)


def test_cubeta_no_pasa_de_la_rafaga_ni_resta_si_el_reloj_retrocede() -> None:
    c = Cubeta(5, 10)
    d, e = dominio.decidir_cubeta(EstadoCubeta(0.0, 10_000), 1_000_000, c)
    assert d.permitida and e.fichas == 9
    d, e = dominio.decidir_cubeta(EstadoCubeta(0.5, 10_000), 9_000, c)
    assert not d.permitida and e.fichas == 0.5


# --- umbrales de R1 a R6 ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("regla", "justo_debajo", "dispara"),
    [
        (lambda n: dominio.r1_bloquea(n, 5), 4, 5),  # acceso_max_intentos
        (lambda n: dominio.r2_bloquea(n, 3), 2, 3),  # pago_rechazos_para_bloqueo
        (lambda n: dominio.r3_alerta(n, 5), 5, 6),  # "mas de" antifraude_max_compras_hora
        (dominio.r4_alerta, 10, 11),  # "mas de 10 entradas vivas"
        (dominio.r5_alerta, 2, 3),  # "3 o mas medios"
        (dominio.r6_alerta, 8, 9),  # "mas de 8 ofertas"
    ],
)
def test_umbrales_de_E09_13(regla: Any, justo_debajo: int, dispara: int) -> None:
    assert regla(justo_debajo) is False
    assert regla(dispara) is True


def test_solo_las_alertas_tienen_deduplicacion_y_R4_no_tiene_ventana() -> None:
    assert set(dominio.DEDUPLICAR_DURANTE) == {
        "velocidad_compras",
        "acaparamiento",
        "tarjetas_distintas",
        "reventa_intensiva",
    }
    assert dominio.DEDUPLICAR_DURANTE["acaparamiento"] is None
    assert dominio.DEDUPLICAR_DURANTE["reventa_intensiva"] == timedelta(days=7)


# --- limitador: falla abierta ----------------------------------------------------------------


class RedisCaido:
    async def ventana(self, *_: Any) -> Any:
        raise ConnectionError("redis no responde")

    cubeta = sumar = borrar = ventana


async def test_con_redis_caido_el_limitador_deja_pasar_y_no_cuenta() -> None:
    lim = Limitador(RedisCaido())
    assert (await lim.ventana("apartar", "c", Ventana(1, 60))).permitida
    assert (await lim.cubeta("cuenta", "c", Cubeta(5, 10))).permitida
    assert await lim.sumar("acceso_fallido", "x", 900) is None
    await lim.borrar("acceso_fallido", "x")  # tampoco revienta


@pytest.fixture
def entorno_memoria() -> Any:
    reloj_ms = [0.0]
    lim = Limitador(ContadorMemoria(), reloj_ms=lambda: reloj_ms[0])
    entorno = servicio.Entorno(
        bd=None,  # type: ignore[arg-type]
        reloj=None,  # type: ignore[arg-type]
        limitador=lim,
        indice=IndiceCiego(b"k" * 32),
    )
    servicio.configurar(entorno)
    yield entorno, reloj_ms
    servicio.configurar(None)


async def test_verificar_limite_responde_429_con_retry_after(entorno_memoria: Any) -> None:
    cuenta = uuid4()
    for _ in range(6):
        await servicio.verificar_limite("turno", cuenta)
    with pytest.raises(ErrorDeNegocio) as e:
        await servicio.verificar_limite("turno", cuenta)
    assert e.value.codigo == "LIMITE_DE_PETICIONES" and e.value.estado == 429
    assert e.value.cabeceras == {"Retry-After": "60"}


async def test_el_limite_por_correo_guarda_el_indice_ciego_y_no_el_correo(
    entorno_memoria: Any,
) -> None:
    entorno, _ = entorno_memoria
    for _ in range(3):
        await servicio.verificar_limite("codigo_correo", " Ana@Ejemplo.pe ")
    with pytest.raises(ErrorDeNegocio):
        await servicio.verificar_limite("codigo_correo", "ana@ejemplo.pe")  # mismo correo
    claves = list(entorno.limitador.contador.usos)
    assert claves == [clave("codigo_correo", entorno.indice.calcular("ana@ejemplo.pe").hex())]
    assert not any("ana" in c for c in claves)


async def test_los_alcances_no_se_mezclan_entre_cuentas(entorno_memoria: Any) -> None:
    a, b = uuid4(), uuid4()
    for _ in range(10):
        await servicio.verificar_limite("apartar", a)
    await servicio.verificar_limite("apartar", b)  # otra cuenta: su propio cupo


async def test_sin_antifraude_configurado_no_limita() -> None:
    servicio.configurar(None)
    for _ in range(50):
        await servicio.verificar_limite("turno", "c")


async def test_alcance_desconocido_es_error_de_programacion() -> None:
    with pytest.raises(ValueError, match="alcance"):
        await servicio.verificar_limite("otra_ruta", "c")
