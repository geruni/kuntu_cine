"""Pruebas que matan mutantes de ``precios/dominio.py`` que sobrevivieron (T-058, V01 §7).

Cada prueba dice la regla de negocio que protege (E09 §2). Valen en la corrida normal: no dependen
de ``mutmut``.
"""

import time
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.precios import dominio as d
from pruebas.unitarias.precios.semilla_v1 import (
    JUEVES,
    LIMA,
    PRECIOS_BASE,
    TIPOS,
    V1,
    funcion,
)

BAJA = Decimal("0.50")


# --- E09 §2.2: condiciones --------------------------------------------------------------------
def test_la_hora_y_el_dia_son_de_lima_aunque_el_servidor_este_en_otra_zona(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-13: la funcion de las 22:00 de Lima es del jueves aunque el reloj del servidor sea UTC.

    ``astimezone(None)`` usaria la zona del servidor y daria viernes 03:00.
    """
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        noche = d.FuncionPrecio(LIMA, "2D", datetime(2026, 11, 20, 3, 0, tzinfo=UTC))
        c = d.Condiciones.desde_json({"dias_semana": [4], "hora_desde": "22:00"})
        assert c.se_cumplen(noche, "regular", BAJA, None)
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_json_de_condiciones_vacias_son_todas_nulas() -> None:
    """E07 §13.1: todas las claves, ``null`` las que no restringen (ninguna falla con ``None``)."""
    assert d.Condiciones().a_json() == dict.fromkeys(d.CONDICIONES)


def test_a_json_conserva_cada_ocupacion_en_su_clave() -> None:
    crudo = {
        "ocupacion_actual_min": "0.10",
        "ocupacion_actual_max": "0.20",
        "ocupacion_esperada_min": "0.30",
        "ocupacion_esperada_max": "0.40",
    }
    salida = d.Condiciones.desde_json(crudo).a_json()
    assert {k: salida[k] for k in crudo} == crudo


def test_condiciones_que_no_son_objeto_dicen_cual_es_el_error() -> None:
    with pytest.raises(d.CondicionesInvalidas) as e:
        d.Condiciones.desde_json("lunes")  # type: ignore[arg-type]
    assert [c for c, _ in e.value.errores] == ["condiciones"]
    assert all(isinstance(m, str) and m for _, m in e.value.errores)


def test_los_mensajes_de_formato_dicen_que_campo_fallo() -> None:
    """Un mensaje con el nombre del formato o de la clase ayuda a quien edita la regla."""
    for crudo, mensaje in (
        ({"formatos": ["4D"]}, "Formato invalido"),
        ({"clases_precio": ["vip"]}, "Clase de precio invalido"),
    ):
        with pytest.raises(d.CondicionesInvalidas) as e:
            d.Condiciones.desde_json(crudo)
        assert [m for _, m in e.value.errores] == [mensaje]


@pytest.mark.parametrize(
    "crudo",
    [
        {"dias_semana": "1"},
        {"dias_semana": [0]},
        {"hora_desde": "7:00"},
        {"ocupacion_actual_min": [0.1]},
        {"ocupacion_actual_min": 1.5},
        {"ocupacion_actual_min": "mucho"},
        {"sede_ids": "x"},
        {"sede_ids": ["no-es-uuid"]},
        {"formatos": "2D"},
        {"dia": [1]},
    ],
)
def test_cada_error_de_condiciones_trae_un_mensaje_de_texto(crudo: dict[str, object]) -> None:
    """E07 §2: ``datos.errores[].mensaje`` es texto; ``str(None)`` ("None") no sirve a nadie."""
    errores = d.errores_de_condiciones(crudo, "c")
    assert errores
    for e in errores:
        assert set(e) == {"campo", "mensaje"}
        assert isinstance(e["mensaje"], str) and e["mensaje"] not in ("", "None")


def test_una_regla_por_clase_de_precio_aplica_solo_a_esa_clase() -> None:
    """E09 §2.2: ``clases_precio`` se compara con la clase que se esta calculando."""
    solo_prime = d.Regla(
        UUID(int=70),
        "Solo prime",
        1,
        Decimal(10),
        d.Condiciones.desde_json({"clases_precio": ["prime"]}),
    )
    v = replace(V1, reglas=(solo_prime,))
    fn = funcion(LIMA, "2D", JUEVES)
    assert d.reglas_aplicables(v, fn, "prime", BAJA, None) == (solo_prime,)
    assert d.reglas_aplicables(v, fn, "regular", BAJA, None) == ()
    assert d.calcular_precios(fn, "prime", BAJA, None, v, TIPOS).reglas_aplicadas == (solo_prime,)
    assert d.calcular_precios(fn, "regular", BAJA, None, v, TIPOS).reglas_aplicadas == ()


# --- E09 §2.1: ocupacion actual ---------------------------------------------------------------
def test_ocupacion_con_un_solo_asiento_disponible() -> None:
    """Queda aforo (1): sin ventas la ocupacion es 0, no 1."""
    assert d.ocupacion_actual(0, 0, 1, 0) == 0
    assert d.ocupacion_actual(1, 0, 1, 0) == 1
    assert d.ocupacion_actual(0, 0, 11, 10) == 0


# --- E09 §2.3: calculo ------------------------------------------------------------------------
def test_sin_precio_base_el_error_dice_cual_falta() -> None:
    fn = funcion(LIMA, "3D", JUEVES)
    v = replace(V1, precios_base=PRECIOS_BASE[:1])
    with pytest.raises(ErrorDeNegocio) as e:
        d.calcular_precios(fn, "regular", BAJA, None, v, TIPOS)
    assert e.value.codigo == "PRECIO_INVALIDO"
    assert isinstance(e.value.detalle, str) and e.value.detalle
    assert e.value.datos["errores"] == [
        {"campo": "precios_base", "mensaje": f"Falta el precio base 3D regular de la sede {LIMA}"}
    ]


def test_un_tipo_inactivo_no_corta_el_calculo_de_los_siguientes() -> None:
    """RN-16: un tipo desactivado se salta; los que vienen despues siguen con su precio."""
    inactivo = d.TipoEntrada("viejo", Decimal("50"), activo=False)
    r = d.calcular_precios(
        funcion(LIMA, "2D", JUEVES), "regular", BAJA, None, V1, (inactivo, *TIPOS)
    )
    assert set(r.precios) == {t.codigo for t in TIPOS}


def test_un_precio_en_cero_dice_que_tipo_lo_causo() -> None:
    """E09 §2.3: ``PRECIO_INVALIDO`` con el tipo que quedaria en 0."""
    gratis = d.TipoEntrada("regalo", Decimal("100"))
    with pytest.raises(ErrorDeNegocio) as e:
        d.calcular_precios(funcion(LIMA, "2D", JUEVES), "regular", BAJA, None, V1, (gratis,))
    assert e.value.codigo == "PRECIO_INVALIDO"
    assert isinstance(e.value.detalle, str) and e.value.detalle
    assert e.value.datos["tipo_entrada"] == "regalo"
    assert e.value.datos["errores"] == [
        {"campo": "tipos_entrada", "mensaje": "El tipo regalo queda en 0"}
    ]


def test_detalle_redondea_la_mitad_hacia_arriba() -> None:
    """E07 §13.1: ``0.125`` → ``0.13`` (no al par ``0.12``); igual con el ajuste de una regla."""
    regla = d.Regla(UUID(int=71), "Fina", 1, Decimal("-12.345"))
    v = replace(V1, reglas=(regla,))
    r = d.calcular_precios(
        funcion(LIMA, "2D", JUEVES), "regular", Decimal("0.125"), Decimal("0.375"), v, TIPOS
    )
    detalle = r.detalle()
    assert detalle["reglas"][0]["ajuste_pct"] == "-12.35"
    assert detalle["ocupacion_actual"] == "0.13"
    assert detalle["ocupacion_esperada"] == "0.38"
    assert d.CambioGrande("regla", "x", Decimal("2.675")).a_json()["cambio_pct"] == "2.68"


# --- E09 §2.5: validacion ---------------------------------------------------------------------
def test_una_sala_regular_pide_2d_regular() -> None:
    otra = UUID(int=9)
    assert d.combinaciones_requeridas({LIMA: ["regular"], otra: ["3d"]}) == {
        (LIMA, "2D", "regular"),
        (otra, "2D", "regular"),
        (otra, "3D", "regular"),
    }


def test_monto_igual_al_piso_o_al_techo_es_valido() -> None:
    """E09 §2.5.1: ``piso ≤ monto ≤ techo`` con los dos extremos incluidos."""
    pb = replace(PRECIOS_BASE[0], monto_centimos=900, piso_centimos=900, techo_centimos=900)
    v = replace(V1, precios_base=(pb, *PRECIOS_BASE[1:]))
    assert d.errores_de_version(v, d.combinaciones_requeridas({LIMA: ["regular", "3d", "prime"]}),
                                TIPOS) == []  # fmt: skip
    pb = replace(PRECIOS_BASE[0], monto_centimos=900, piso_centimos=900)
    assert d.errores_de_version(replace(V1, precios_base=(pb,)), [], TIPOS) == []
    pb = replace(PRECIOS_BASE[0], monto_centimos=2700)
    assert d.errores_de_version(replace(V1, precios_base=(pb,)), [], TIPOS) == []


def test_los_faltantes_salen_ordenados_por_sede_formato_y_clase() -> None:
    """E09 §2.5.2: el orden de los errores no depende del orden de un ``set``."""
    sedes = [UUID(int=i) for i in (3, 1, 4, 2)]
    requeridas = d.combinaciones_requeridas({s: ["regular", "3d", "prime"] for s in sedes})
    errores = d.errores_de_version(replace(V1, precios_base=()), requeridas, TIPOS)
    esperado = [
        f"Falta el precio base {formato} {clase} de la sede {UUID(int=i)}"
        for i in (1, 2, 3, 4)
        for formato, clase in (("2D", "prime"), ("2D", "regular"), ("3D", "regular"))
    ]
    assert [e["mensaje"] for e in errores] == esperado


def test_todo_error_de_version_trae_campo_y_mensaje_de_texto() -> None:
    """E07 §2: cada error de validacion es ``{campo, mensaje}`` con texto util."""
    malo = d.PrecioBase(LIMA, "4D", "vip", 1830, 10, 5)
    otro = replace(malo)  # repetida
    regla = d.Regla(UUID(int=72), "Cero", 1, Decimal(0))
    promo = d.TipoEntrada("promo", Decimal("100"))
    v = d.Version(V1.id, Decimal(50), (malo, otro), (regla,))
    errores = d.errores_de_version(v, [(UUID(int=8), "2D", "regular")], (promo,))
    assert len(errores) >= 8
    for e in errores:
        assert set(e) == {"campo", "mensaje"}
        assert isinstance(e["mensaje"], str) and e["mensaje"] not in ("", "None")
    assert "Con el tipo promo el precio quedaria en 0" in [e["mensaje"] for e in errores]


def test_validar_version_lanza_con_un_detalle_de_texto() -> None:
    malo = replace(PRECIOS_BASE[0], monto_centimos=1830)
    with pytest.raises(ErrorDeNegocio) as e:
        d.validar_version(replace(V1, precios_base=(malo,)), [], TIPOS)
    assert e.value.codigo == "PRECIO_INVALIDO"
    assert isinstance(e.value.detalle, str) and e.value.detalle


# --- E09 §2.6: cambio grande ------------------------------------------------------------------
def test_un_precio_nuevo_no_corta_la_comparacion_de_los_demas() -> None:
    """Una sede nueva al principio de la lista no oculta el cambio grande de las siguientes."""
    nueva = d.PrecioBase(UUID(int=5), "2D", "regular", 9000, 900, 9000)
    cambiada = replace(PRECIOS_BASE[0], monto_centimos=900)
    borrador = replace(V1, precios_base=(nueva, cambiada))
    anterior = replace(V1, precios_base=(PRECIOS_BASE[0],))
    (c,) = d.cambios_grandes(borrador, anterior, Decimal(30))
    assert c.clave == PRECIOS_BASE[0].clave


def test_un_cambio_grande_de_regla_se_llama_regla() -> None:
    fuerte = d.Regla(UUID(int=61), "Fuerte", 1, Decimal(-45))
    (c,) = d.cambios_grandes(replace(V1, reglas=()), replace(V1, reglas=(fuerte,)), Decimal(30))
    assert c.tipo == "regla"
    assert c.a_json() == {"tipo": "regla", "nombre": "Fuerte", "cambio_pct": "45.00"}
