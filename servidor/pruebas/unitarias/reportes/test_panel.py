"""Partes del panel de gerencia (RF-GER-12, E07 §14) con filas ya agregadas: sin base de datos."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kuntur.pronostico.fachada import Esperado, PronosticoPanel
from kuntur.reportes import panel
from kuntur.reportes.dominio import fraccion


@pytest.mark.parametrize(
    ("parte", "total", "texto"),
    [
        (4, 150, "0.027"),
        (5, 150, "0.033"),
        (1, 2000, "0.001"),  # 0,0005: el empate sube (E09 §1.3)
        (0, 150, "0.000"),
        (150, 150, "1.000"),
        (3, 0, "0.000"),
    ],
)
def test_fraccion_con_3_decimales_y_sin_float(parte: int, total: int, texto: str) -> None:
    assert fraccion(parte, total) == texto


def _funcion(sede: str, capacidad: int, sede_id: object = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        sede_id=sede_id or uuid4(),
        sede_codigo=sede,
        pelicula_titulo="Andes",
        inicia_en=datetime(2026, 11, 21, 22, 0, tzinfo=UTC),
        capacidad=capacidad,
    )


def test_ocupacion_por_sede_suma_vendidas_y_capacidad_de_sus_funciones() -> None:
    lol = uuid4()
    a, b = _funcion("LOL", 150, lol), _funcion("LOL", 100, lol)
    c = _funcion("AQP", 120)
    filas = panel._ocupacion_por_sede([a, b, c], {a.id: 4, c.id: 120})
    assert [f["sede_codigo"] for f in filas] == ["AQP", "LOL"]
    aqp, lima = filas
    assert (aqp["vendidas"], aqp["capacidad"], aqp["ocupacion"]) == (120, 120, "1.000")
    assert lima == {
        "sede_id": str(lol),
        "sede_codigo": "LOL",
        "funciones": 2,
        "capacidad": 250,
        "vendidas": 4,
        "ocupacion": "0.016",
    }


def test_ventas_medios_y_tipos_en_texto_de_E07() -> None:
    dia = SimpleNamespace(fecha=date(2026, 11, 20), compras=3, entradas=7, total_centimos=12650)
    assert panel._ventas_por_dia([dia]) == [
        {"fecha": "2026-11-20", "compras": 3, "entradas": 7, "total": "126.50"}
    ]
    medio = SimpleNamespace(medio="yape", compras=2, total_centimos=9000)
    assert panel._por_medio([medio]) == [{"medio": "yape", "compras": 2, "total": "90.00"}]
    tipo = SimpleNamespace(tipo_entrada="nino", entradas=1, total_centimos=1450)
    assert panel._por_tipo([tipo]) == [{"tipo_entrada": "nino", "entradas": 1, "total": "14.50"}]


def test_pronostico_vs_real_compara_entradas_y_dice_si_supera_la_linea_base() -> None:
    f1, f2, f3 = _funcion("LOL", 150), _funcion("LOL", 150), _funcion("LOL", 150)
    corrida = {"id": "c1", "semana_inicio": "2026-11-26", "supera_linea_base": False}
    otra = {"id": "c0", "semana_inicio": "2026-11-19", "supera_linea_base": True}
    pron = PronosticoPanel(
        por_funcion={
            f1.id: (Esperado(Decimal("0.235"), Decimal("35.3")), "c1"),
            f2.id: (Esperado(Decimal("0.010"), Decimal("1.5")), "c1"),
        },
        corridas={"c1": corrida, "c0": otra},
    )
    parte = panel._pronostico_vs_real([f1, f2, f3], {f1.id: 3}, pron)
    # Solo las funciones con pronostico; solo las corridas que aportan filas.
    assert parte["corridas"] == [corrida]
    uno, dos = parte["items"]
    assert uno["funcion_id"] == str(f1.id)
    assert (uno["entradas_esperadas"], uno["entradas_vendidas"], uno["diferencia"]) == (
        "35.3",
        3,
        "-32.3",
    )
    assert uno["supera_linea_base"] is False and uno["corrida_id"] == "c1"
    assert (dos["entradas_vendidas"], dos["diferencia"]) == (0, "-1.5")
