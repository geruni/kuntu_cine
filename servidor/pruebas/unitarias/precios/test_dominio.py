"""Motor de precios: ejemplos de V03 §3.4 y E09 §2, validacion (§2.5) y cambio grande (§2.6)."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.precios import dominio as d
from pruebas.unitarias.precios.semilla_v1 import (
    ALTA_OCUPACION,
    BAJA_DEMANDA,
    CUSCO,
    JUEVES,
    LIMA,
    LUNES,
    LUNES_A_MIERCOLES,
    PRECIOS_BASE,
    SABADO,
    TIPOS,
    V1,
    funcion,
    soles,
)

BAJA = Decimal("0.50")


def calcular(
    fn: d.FuncionPrecio,
    clase: str = "regular",
    ocupacion: Decimal = BAJA,
    esperada: Decimal | None = None,
    version: d.Version = V1,
    tipos: tuple[d.TipoEntrada, ...] = TIPOS,
) -> d.ResultadoPrecios:
    return d.calcular_precios(fn, clase, ocupacion, esperada, version, tipos)


# --- V03 §3.4: los precios esperados de la semilla -----------------------------------------------
@pytest.mark.parametrize(
    ("fn", "clase", "ocupacion", "adulto", "nino"),
    [
        (funcion(LIMA, "2D", JUEVES), "regular", BAJA, "18,00", "12,50"),
        (funcion(LIMA, "2D", LUNES), "regular", BAJA, "12,50", "9,00"),
        (funcion(LIMA, "3D", JUEVES), "regular", BAJA, "22,00", "15,50"),
        (funcion(LIMA, "2D", JUEVES), "prime", BAJA, "35,00", "24,50"),
        (funcion(LIMA, "2D", SABADO, 20), "regular", BAJA, "20,50", "14,50"),
        (funcion(LIMA, "2D", SABADO, 20), "regular", Decimal("0.85"), "23,00", "16,00"),
        (funcion(CUSCO, "2D", JUEVES), "regular", BAJA, "15,00", "10,50"),
        (funcion(CUSCO, "3D", LUNES), "regular", BAJA, "13,50", "9,50"),
    ],
)
def test_precios_de_la_semilla(
    fn: d.FuncionPrecio, clase: str, ocupacion: Decimal, adulto: str, nino: str
) -> None:
    r = calcular(fn, clase, ocupacion)
    assert r.adulto_centimos == soles(adulto)
    assert r.precios == {
        "adulto": soles(adulto),
        "nino": soles(nino),
        "adulto_mayor": soles(nino),
        "discapacidad": soles(nino),
    }


def test_ejemplo_de_e09_tope_de_50() -> None:
    """Base 18, piso 9, techo 30; −30 % y −40 %; tope 50 % → 0,42 → 0,50 → 9,00; nino 6,50."""
    pb = d.PrecioBase(LIMA, "2D", "regular", 1800, 900, 3000)
    extra = d.Regla(
        UUID(int=99),
        "Lunes extra",
        50,
        Decimal("-40"),
        d.Condiciones.desde_json({"dias_semana": [1]}),
    )
    v = d.Version(V1.id, Decimal(50), (pb,), (LUNES_A_MIERCOLES, extra))
    r = calcular(funcion(LIMA, "2D", LUNES), version=v)
    assert r.tope_aplicado
    assert r.factor == Decimal("0.50")
    assert r.limite_aplicado is None  # 9,00 justo en el piso: no lo baja el piso, sino el tope
    assert (r.adulto_centimos, r.precios["nino"]) == (900, 650)


def test_tope_visible_con_piso_bajo() -> None:
    """La correccion de la duda 18 de la verificadora: con piso 5,00 el tope se distingue."""
    pb = d.PrecioBase(LIMA, "2D", "regular", 1800, 500, 2700)
    extra = d.Regla(UUID(int=99), "Lunes extra", 50, Decimal("-40"),
                    d.Condiciones.desde_json({"dias_semana": [1]}))  # fmt: skip
    v = d.Version(V1.id, Decimal(50), (pb,), (LUNES_A_MIERCOLES, extra))
    assert calcular(funcion(LIMA, "2D", LUNES), version=v).adulto_centimos == 900
    v30 = replace(v, tope_descuento_pct=Decimal(30))
    assert calcular(funcion(LIMA, "2D", LUNES), version=v30).adulto_centimos == 1250  # 12,60
    sin_tope = replace(v, tope_descuento_pct=Decimal(90))
    assert calcular(funcion(LIMA, "2D", LUNES), version=sin_tope).adulto_centimos == 750


def test_piso_y_techo_ganan() -> None:
    piso = replace(V1, precios_base=(d.PrecioBase(LIMA, "2D", "regular", 1800, 1500, 2700),))
    r = calcular(funcion(LIMA, "2D", LUNES), version=piso)
    assert (r.adulto_centimos, r.limite_aplicado) == (1500, "piso")
    recargo = d.Regla(UUID(int=7), "Recargo", 1, Decimal(50))
    techo = d.Version(V1.id, Decimal(50), (d.PrecioBase(LIMA, "2D", "regular", 1800, 900, 2000),),
                      (recargo,))  # fmt: skip
    r = calcular(funcion(LIMA, "2D", JUEVES), version=techo)
    assert (r.adulto_centimos, r.limite_aplicado) == (2000, "techo")


def test_detalle_precio_de_e09_2_4() -> None:
    r = calcular(funcion(LIMA, "2D", LUNES), ocupacion=Decimal("0.18"), esperada=Decimal("0.22"))
    assert r.detalle() == {
        "version_precios_id": str(V1.id),
        "base_centimos": 1800,
        "piso_centimos": 900,
        "techo_centimos": 2700,
        "reglas": [
            {
                "id": str(LUNES_A_MIERCOLES.id),
                "nombre": "Lunes a miércoles",
                "ajuste_pct": "-30.00",
            },
            {"id": str(BAJA_DEMANDA.id), "nombre": "Baja demanda esperada", "ajuste_pct": "-15.00"},
        ],
        "factor": "0.595",
        "tope_aplicado": False,
        "limite_aplicado": None,
        "ocupacion_actual": "0.18",
        "ocupacion_esperada": "0.22",
        "adulto_centimos": 1050,
    }
    sin_reglas = calcular(funcion(LIMA, "2D", JUEVES)).detalle()
    assert (sin_reglas["factor"], sin_reglas["ocupacion_esperada"]) == ("1.00", None)


def test_reglas_se_ordenan_por_prioridad_e_id() -> None:
    a = d.Regla(UUID(int=2), "a", 5, Decimal(10))
    b = d.Regla(UUID(int=1), "b", 5, Decimal(10))
    c = d.Regla(UUID(int=3), "c", 1, Decimal(10))
    v = replace(V1, reglas=(a, b, c, replace(c, id=UUID(int=4), activa=False)))
    r = calcular(funcion(LIMA, "2D", JUEVES), version=v)
    assert [x.nombre for x in r.reglas_aplicadas] == ["c", "b", "a"]


def test_sin_precio_base_es_precio_invalido() -> None:
    with pytest.raises(ErrorDeNegocio) as e:
        calcular(funcion(CUSCO, "2D", JUEVES), clase="prime")
    assert e.value.codigo == "PRECIO_INVALIDO"
    assert e.value.datos["errores"][0]["campo"] == "precios_base"


def test_tipo_que_queda_en_cero_es_precio_invalido() -> None:
    v = replace(V1, precios_base=(d.PrecioBase(LIMA, "2D", "regular", 50, 50, 50),))
    regalo = d.TipoEntrada("promo", Decimal("80"))
    with pytest.raises(ErrorDeNegocio) as e:
        calcular(funcion(LIMA, "2D", JUEVES), version=v, tipos=(regalo,))
    assert e.value.codigo == "PRECIO_INVALIDO"
    # Un tipo inactivo no se calcula ni puede fallar.
    r = calcular(funcion(LIMA, "2D", JUEVES), version=v, tipos=(replace(regalo, activo=False),))
    assert r.precios == {}


# --- E09 §2.2: condiciones --------------------------------------------------------------------
def aplica(condiciones: dict[str, Any], **kw: Any) -> bool:
    fn = kw.pop("fn", funcion(LIMA, "2D", JUEVES, 17))
    c = d.Condiciones.desde_json(condiciones)
    return c.se_cumplen(fn, kw.get("clase", "regular"), kw.get("actual", BAJA), kw.get("esperada"))


def test_condicion_nula_no_restringe() -> None:
    assert aplica({})
    assert aplica({k: None for k in d.CONDICIONES})
    assert d.Condiciones.desde_json(None) == d.Condiciones()


def test_dia_y_hora_en_lima() -> None:
    # 2026-11-20 03:00 UTC es jueves 19 a las 22:00 en Lima.
    noche = d.FuncionPrecio(LIMA, "2D", datetime(2026, 11, 20, 3, 0, tzinfo=UTC))
    assert aplica({"dias_semana": [4]}, fn=noche)
    assert not aplica({"dias_semana": [5]}, fn=noche)
    assert aplica({"hora_desde": "22:00"}, fn=noche)
    assert not aplica({"hora_desde": "22:01"}, fn=noche)
    assert aplica({"hora_hasta": "22:01"}, fn=noche)
    assert not aplica({"hora_hasta": "22:00"}, fn=noche)  # hora_hasta excluida


def test_ocupacion_actual_inclusiva() -> None:
    assert aplica({"ocupacion_actual_min": 0.8}, actual=Decimal("0.80"))
    assert not aplica({"ocupacion_actual_min": 0.8}, actual=Decimal("0.79"))
    assert aplica({"ocupacion_actual_max": 0.3}, actual=Decimal("0.30"))
    assert not aplica({"ocupacion_actual_max": 0.3}, actual=Decimal("0.31"))


def test_ocupacion_esperada_sin_pronostico_no_aplica() -> None:
    assert not aplica({"ocupacion_esperada_max": 0.3}, esperada=None)
    assert not aplica({"ocupacion_esperada_min": 0.1}, esperada=None)
    assert aplica({"ocupacion_esperada_max": 0.3}, esperada=Decimal("0.30"))
    assert not aplica({"ocupacion_esperada_max": 0.3}, esperada=Decimal("0.31"))
    assert aplica({"ocupacion_esperada_min": "0.1"}, esperada=Decimal("0.1"))
    assert not aplica({"ocupacion_esperada_min": "0.1"}, esperada=Decimal("0.09"))


def test_sede_formato_y_clase() -> None:
    assert aplica({"sede_ids": [str(LIMA)]})
    assert not aplica({"sede_ids": [str(CUSCO)]})
    assert aplica({"sede_ids": [LIMA]})
    assert aplica({"formatos": ["2D"]})
    assert not aplica({"formatos": ["3D"]})
    assert aplica({"clases_precio": ["regular"]})
    assert not aplica({"clases_precio": ["prime"]})


@pytest.mark.parametrize(
    ("crudo", "clave"),
    [
        ({"dias_semana": [0]}, "dias_semana"),
        ({"dias_semana": [8]}, "dias_semana"),
        ({"dias_semana": [True]}, "dias_semana"),
        ({"dias_semana": "1"}, "dias_semana"),
        ({"hora_desde": "7:00"}, "hora_desde"),
        ({"hora_hasta": "24:00"}, "hora_hasta"),
        ({"hora_desde": 1800}, "hora_desde"),
        ({"hora_desde": "20:00", "hora_hasta": "18:00"}, "hora_desde"),
        ({"ocupacion_actual_min": 1.2}, "ocupacion_actual_min"),
        ({"ocupacion_actual_max": -0.1}, "ocupacion_actual_max"),
        ({"ocupacion_actual_min": "mucho"}, "ocupacion_actual_min"),
        ({"ocupacion_actual_min": "NaN"}, "ocupacion_actual_min"),
        ({"ocupacion_actual_min": True}, "ocupacion_actual_min"),
        ({"ocupacion_actual_min": [0.1]}, "ocupacion_actual_min"),
        ({"ocupacion_actual_min": 0.9, "ocupacion_actual_max": 0.1}, "ocupacion_actual_min"),
        ({"ocupacion_esperada_min": 0.5, "ocupacion_esperada_max": 0.4}, "ocupacion_esperada_min"),
        ({"sede_ids": ["no-es-uuid"]}, "sede_ids"),
        ({"sede_ids": "x"}, "sede_ids"),
        ({"formatos": ["4D"]}, "formatos"),
        ({"formatos": "2D"}, "formatos"),
        ({"clases_precio": ["vip"]}, "clases_precio"),
        ({"clases_precio": [1]}, "clases_precio"),
        ({"dia": [1]}, "dia"),
    ],
)
def test_condiciones_con_formato_invalido(crudo: dict[str, Any], clave: str) -> None:
    with pytest.raises(d.CondicionesInvalidas) as e:
        d.Condiciones.desde_json(crudo)
    assert clave in [c for c, _ in e.value.errores]
    errores = d.errores_de_condiciones(crudo, "reglas[0].condiciones")
    assert f"reglas[0].condiciones.{clave}" in [x["campo"] for x in errores]


def test_condiciones_que_no_son_objeto() -> None:
    with pytest.raises(d.CondicionesInvalidas):
        d.Condiciones.desde_json([1, 2])  # type: ignore[arg-type]
    assert d.errores_de_condiciones({"dias_semana": [1]}, "c") == []


def test_condiciones_ida_y_vuelta() -> None:
    crudo = {
        "dias_semana": [3, 1],
        "hora_desde": "18:00",
        "hora_hasta": "23:30",
        "ocupacion_actual_min": 0.8,
        "ocupacion_actual_max": None,
        "ocupacion_esperada_min": None,
        "ocupacion_esperada_max": "0.30",
        "sede_ids": [str(LIMA)],
        "formatos": ["2D"],
        "clases_precio": ["regular", "prime"],
    }
    salida = d.Condiciones.desde_json(crudo).a_json()
    assert salida == {
        **crudo,
        "dias_semana": [1, 3],
        "ocupacion_actual_min": "0.80",
        "clases_precio": ["prime", "regular"],
    }
    assert d.Condiciones.desde_json(salida) == d.Condiciones.desde_json(crudo)


def test_la_ocupacion_no_arrastra_el_error_del_float() -> None:
    c = d.Condiciones.desde_json({"ocupacion_actual_min": 0.1})
    assert c.ocupacion_actual_min == Decimal("0.1")


# --- E09 §2.1: ocupacion actual ---------------------------------------------------------------
def test_ocupacion_actual() -> None:
    assert d.ocupacion_actual(100, 20, 150, 0) == Decimal("0.8")
    assert d.ocupacion_actual(10, 0, 150, 50) == Decimal("0.1")
    assert d.ocupacion_actual(0, 0, 150, 150) == 1
    assert d.ocupacion_actual(200, 0, 150, 0) == 1


# --- E09 §2.5: validacion ---------------------------------------------------------------------
SALAS = {LIMA: ["regular", "3d", "prime"], CUSCO: ["regular", "3d"]}


def campos(version: d.Version, requeridas: Any = None, tipos: Any = TIPOS) -> list[str]:
    req = d.combinaciones_requeridas(SALAS) if requeridas is None else requeridas
    return [e["campo"] for e in d.errores_de_version(version, req, tipos)]


def test_la_version_1_es_valida() -> None:
    assert campos(V1) == []
    d.validar_version(V1, d.combinaciones_requeridas(SALAS), TIPOS)


def test_combinaciones_requeridas() -> None:
    otra = UUID(int=5)
    assert d.combinaciones_requeridas({LIMA: ["3d"], CUSCO: ["prime"], otra: []}) == {
        (LIMA, "2D", "regular"),
        (LIMA, "3D", "regular"),
        (CUSCO, "2D", "prime"),
    }


def _con_base(**cambios: int) -> d.Version:
    pb = replace(PRECIOS_BASE[0], **cambios)  # type: ignore[arg-type]  # solo campos de centimos
    return replace(V1, precios_base=(pb, *PRECIOS_BASE[1:]))


@pytest.mark.parametrize(
    ("cambios", "esperados"),
    [
        ({"monto_centimos": 1830}, ["precios_base[0].monto"]),
        ({"piso_centimos": 910}, ["precios_base[0].piso"]),
        ({"techo_centimos": 2710}, ["precios_base[0].techo"]),
        ({"piso_centimos": 0}, ["precios_base[0].piso", "precios_base[0].piso"]),
        ({"piso_centimos": 1900}, ["precios_base[0].monto"]),
        ({"techo_centimos": 1750}, ["precios_base[0].monto"]),
    ],
)
def test_montos_invalidos(cambios: dict[str, int], esperados: list[str]) -> None:
    errores = campos(_con_base(**cambios))
    for campo in esperados:
        assert campo in errores
    if cambios.get("piso_centimos") == 0:
        # Piso 0: bajo el minimo y, con cualquier descuento, precio 0 (cuatro tipos activos).
        assert errores.count("precios_base[0].piso") == 1 + len(TIPOS)


def test_falta_una_combinacion() -> None:
    v = replace(V1, precios_base=PRECIOS_BASE[:2])
    errores = d.errores_de_version(v, d.combinaciones_requeridas(SALAS), TIPOS)
    faltan = [e for e in errores if e["campo"] == "precios_base"]
    assert len(faltan) == 3  # Lima prime, Cusco 2D y 3D
    assert all("Falta el precio base" in e["mensaje"] for e in faltan)


def test_combinacion_repetida_o_desconocida() -> None:
    repetida = replace(V1, precios_base=(*PRECIOS_BASE, PRECIOS_BASE[0]))
    assert "precios_base[5]" in campos(repetida)
    rara = replace(V1, precios_base=(replace(PRECIOS_BASE[0], formato="4D", clase_precio="vip"),))
    assert {"precios_base[0].formato", "precios_base[0].clase_precio"} <= set(campos(rara, set()))


@pytest.mark.parametrize(
    ("ajuste", "valido"),
    [("-100", False), ("-150", False), ("0", False), ("200.01", False), ("-99.99", True),
     ("200", True)],
)  # fmt: skip
def test_rango_del_ajuste(ajuste: str, valido: bool) -> None:
    v = replace(V1, reglas=(replace(LUNES_A_MIERCOLES, ajuste_pct=Decimal(ajuste)),))
    assert (campos(v) == []) is valido
    if not valido:
        assert campos(v) == ["reglas[0].ajuste_pct"]


def test_piso_050_con_descuento_de_80_queda_en_cero() -> None:
    """CA-RF-GER-03-2: 0,50 × 0,2 = 0,10 → 0,00."""
    v = _con_base(piso_centimos=50)
    promo = d.TipoEntrada("promo_grande", Decimal("80"))
    assert campos(v, tipos=(*TIPOS, promo)) == ["precios_base[0].piso"]
    assert campos(v, tipos=(*TIPOS, replace(promo, activo=False))) == []
    with pytest.raises(ErrorDeNegocio) as e:
        d.validar_version(v, d.combinaciones_requeridas(SALAS), (*TIPOS, promo))
    assert e.value.codigo == "PRECIO_INVALIDO"
    assert e.value.datos["errores"][0]["campo"] == "precios_base[0].piso"


def test_validar_incluye_los_errores_de_condiciones() -> None:
    previos = d.errores_de_condiciones({"dias_semana": [9]}, "reglas[0].condiciones")
    with pytest.raises(ErrorDeNegocio) as e:
        d.validar_version(V1, d.combinaciones_requeridas(SALAS), TIPOS, previos)
    assert e.value.datos["errores"] == previos


# --- E09 §2.6: cambio grande ------------------------------------------------------------------
UMBRAL = Decimal(30)


def test_sin_cambios_ni_anterior() -> None:
    assert d.cambios_grandes(V1, V1, UMBRAL) == []
    assert d.cambios_grandes(V1, None, UMBRAL) == []


@pytest.mark.parametrize(
    ("monto", "grande"),
    [(2000, False), (2340, False), (2350, True), (1260, False), (1250, True)],
)
def test_cambio_de_precio_base(monto: int, grande: bool) -> None:
    """18,00 → 23,40 es +30 % justo (no supera); 23,50 sí. 12,60 es −30 % justo."""
    borrador = _con_base(monto_centimos=monto, techo_centimos=5000, piso_centimos=900)
    cambios = d.cambios_grandes(borrador, V1, UMBRAL)
    assert bool(cambios) is grande
    if grande:
        (c,) = cambios
        assert (c.tipo, c.clave, c.regla_id) == ("precio_base", PRECIOS_BASE[0].clave, None)
        assert c.a_json()["tipo"] == "precio_base"


def test_cambio_pct_con_signo() -> None:
    (c,) = d.cambios_grandes(_con_base(monto_centimos=900), V1, UMBRAL)
    assert c.a_json() == {
        "tipo": "precio_base",
        "nombre": f"2D regular de la sede {LIMA}",
        "cambio_pct": "-50.00",
    }


def test_precio_base_sin_anterior_no_se_compara() -> None:
    nueva = d.PrecioBase(UUID(int=5), "2D", "regular", 9000, 900, 9000)
    borrador = replace(V1, precios_base=(*PRECIOS_BASE, nueva))
    assert d.cambios_grandes(borrador, V1, UMBRAL) == []


def test_reglas_nuevas_cambiadas_eliminadas_e_inactivas() -> None:
    nueva = d.Regla(UUID(int=50), "Recargo de prueba", 99, Decimal(50))
    pequena = d.Regla(UUID(int=51), "Pequeña", 99, Decimal(30))
    cambiada = replace(LUNES_A_MIERCOLES, ajuste_pct=Decimal(-61))  # 31 puntos
    sin_baja = tuple(r for r in V1.reglas if r is not BAJA_DEMANDA)
    inactiva = replace(ALTA_OCUPACION, activa=False)  # +10 → 0: 10 puntos, no es grande
    reglas = tuple(
        cambiada if r is LUNES_A_MIERCOLES else inactiva if r is ALTA_OCUPACION else r
        for r in sin_baja
    )
    borrador = replace(V1, reglas=(*reglas, nueva, pequena))
    cambios = {c.nombre: c for c in d.cambios_grandes(borrador, V1, Decimal(14))}
    assert set(cambios) == {"Recargo de prueba", "Lunes a miércoles", "Baja demanda esperada",
                            "Pequeña"}  # fmt: skip
    assert cambios["Recargo de prueba"].a_json()["cambio_pct"] == "50.00"
    assert cambios["Lunes a miércoles"].cambio_pct == Decimal(-31)
    assert cambios["Baja demanda esperada"].cambio_pct == Decimal(15)  # eliminada: −15 → 0
    assert cambios["Baja demanda esperada"].regla_id == BAJA_DEMANDA.id
    con_30 = {c.nombre for c in d.cambios_grandes(borrador, V1, UMBRAL)}
    assert con_30 == {"Recargo de prueba", "Lunes a miércoles"}  # 30 justo no supera


def test_desactivar_una_regla_grande_es_cambio_grande() -> None:
    fuerte = d.Regla(UUID(int=60), "Fuerte", 1, Decimal(-45))
    anterior = replace(V1, reglas=(fuerte,))
    borrador = replace(V1, reglas=(replace(fuerte, activa=False),))
    (c,) = d.cambios_grandes(borrador, anterior, UMBRAL)
    assert c.cambio_pct == Decimal(45)


def test_texto_decimal() -> None:
    assert d._texto_decimal(Decimal("0.5")) == "0.50"
    assert d._texto_decimal(Decimal("10")) == "10.00"
    assert d._texto_decimal(Decimal("1.2650")) == "1.265"
