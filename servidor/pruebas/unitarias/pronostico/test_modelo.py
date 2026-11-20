"""Modelo, linea base y validacion temporal (E09 §15.2), con un historial chico (una sede).

El riesgo de T-049 en G01 es la fuga de datos: cada pliegue debe entrenar solo con semanas
anteriores a la que evalua.
"""

from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import NAMESPACE_DNS, UUID, uuid5

import numpy as np
import pytest
from sklearn.ensemble import HistGradientBoostingRegressor

from kuntur.pronostico import dominio, modelo
from semilla import historial as h

HOY = date(2026, 11, 20)
SEDE = h.SedeHistorial(
    uuid5(NAMESPACE_DNS, "LOL"),
    "LOL",
    "lima",
    (h.Sala(1, "regular", 150), h.Sala(2, "regular", 150), h.Sala(8, "3d", 180)),
)
POR_SEMANA = 7 * len(SEDE.salas) * 5


def _datos(cambiar_ultima_semana: bool = False) -> dominio.Datos:
    funciones, dulceria = h.con_fechas(h.generar((SEDE,)), h.inicio_del_historial(HOY))
    historial = [(f[0], f[1], f[2], f[3], f[4], *f[6:]) for f in funciones]  # sin pelicula_ref
    if cambiar_ultima_semana:
        ultima = max(f[0] for f in historial) - timedelta(days=6)
        historial = [(*f[:-1], 0) if f[0] >= ultima else f for f in historial]
        dulceria = [(*d[:3], 0, 0) if d[0] >= ultima else d for d in dulceria]
    semana = dominio.semana_siguiente(datetime(2026, 11, 20, 12, tzinfo=dominio.ZONA))
    futuras = [
        dominio.FuncionFutura(
            id=uuid5(NAMESPACE_DNS, f"f{i}-{hora}"),
            fecha=semana + timedelta(days=i),
            hora=time(hora),
            sede_id=SEDE.id,
            sala_tipo="regular",
            formato="2D",
            genero="drama" if i % 2 else "terror",
            semanas_desde_estreno=i % 3,
            popularidad=0.3 + 0.1 * (i % 4),
            es_feriado=False,
            precio_centimos=1800,
            capacidad=150,
        )
        for i in range(7)
        for hora in (11, 20)
    ]
    productos = [h.producto_id(p.nombre) for p in h.PRODUCTOS]
    return dominio.Datos(historial, dulceria, productos, [SEDE.id], futuras, semana)


class _Espia(HistGradientBoostingRegressor):  # type: ignore[misc]
    """Pocas iteraciones (rapido) y anota con cuantas filas entrena cada ajuste."""

    filas: list[int] = []  # noqa: RUF012

    def fit(self, x: np.ndarray, y: np.ndarray) -> "_Espia":
        _Espia.filas.append(len(x))
        super().fit(x, y)
        return self


@pytest.fixture
def rapido(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    _Espia.filas = []

    def regresor() -> _Espia:
        return _Espia(
            max_iter=20,
            learning_rate=0.1,
            random_state=dominio.SEMILLA,
            early_stopping=False,
            categorical_features=[v in modelo.CATEGORICAS for v in modelo.VARIABLES],
        )

    monkeypatch.setattr(modelo, "_regresor", regresor)
    return _Espia.filas


def test_cada_pliegue_entrena_solo_con_las_semanas_anteriores(rapido: list[int]) -> None:
    r = modelo.entrenar_y_predecir(_datos(), usar_memoria=False)
    # Semanas 0 a 103: los pliegues evaluan 98 a 103 y entrenan con las W anteriores; el modelo
    # final, con las 104.
    assert rapido == [w * POR_SEMANA for w in (98, 99, 100, 101, 102, 103, 104)]
    semanas = [p["semana"] for p in r.metricas["pliegues"]]
    inicio = h.inicio_del_historial(HOY)
    assert semanas == [(inicio + timedelta(weeks=w)).isoformat() for w in range(98, 104)]


def test_sin_fuga_la_ultima_semana_no_cambia_los_pliegues_anteriores(rapido: list[int]) -> None:
    """Si un pliegue (o su linea base, o la tasa de dulceria) mirara hacia adelante, cambiar la
    ultima semana del historial cambiaria sus metricas."""
    antes = modelo.entrenar_y_predecir(_datos(), usar_memoria=False).metricas["pliegues"]
    despues = modelo.entrenar_y_predecir(
        _datos(cambiar_ultima_semana=True), usar_memoria=False
    ).metricas["pliegues"]
    assert antes[:5] == despues[:5]
    assert antes[5] != despues[5]


def test_metricas_y_salida(rapido: list[int]) -> None:
    datos = _datos()
    r = modelo.entrenar_y_predecir(datos, usar_memoria=False)
    m = r.metricas
    assert len(m["pliegues"]) == dominio.PLIEGUES
    for p in m["pliegues"]:
        for clave in ("mape_modelo", "mape_linea_base", "wape_modelo", "wape_linea_base"):
            assert p[clave] is not None and p[clave] >= 0
        assert p["funciones"] == POR_SEMANA and p["funciones_mape"] <= p["funciones"]
    assert r.supera_linea_base == (m["mape_modelo"] < m["mape_linea_base"])
    assert m["modelo"]["iteraciones"] == 300 and m["modelo"]["tasa_aprendizaje"] == 0.06
    assert len(r.funciones) == len(datos.futuras)
    for _, ocupacion, entradas in r.funciones:
        assert Decimal(0) <= ocupacion <= Decimal(1)
        assert ocupacion == ocupacion.quantize(Decimal("0.001"))
        assert entradas == (ocupacion * 150).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    # Dulceria: cada sede, producto y dia de la semana pronosticada.
    assert len(r.dulceria) == len(h.PRODUCTOS) * 7
    assert {d[2] for d in r.dulceria} == {datos.semana_inicio + timedelta(days=i) for i in range(7)}
    assert all(d[3] >= 0 for d in r.dulceria)


def test_reproducible_y_con_memoria() -> None:
    """Misma semilla, mismo historial: mismas metricas y mismas predicciones (con el modelo de
    E09 §15.2 completo). La memoria devuelve lo mismo sin volver a entrenar."""
    datos = _datos()
    uno = modelo.entrenar_y_predecir(datos, usar_memoria=False)
    modelo._memoria.clear()
    primera = modelo.entrenar_y_predecir(datos)  # entrena otra vez, desde cero
    segunda = modelo.entrenar_y_predecir(datos)
    assert uno == primera
    assert primera.metricas["modelo"]["reutilizado"] is False
    assert segunda.metricas["modelo"]["reutilizado"] is True
    sin = {k: v for k, v in uno.metricas.items() if k != "modelo"}
    assert {k: v for k, v in segunda.metricas.items() if k != "modelo"} == sin
    assert segunda.funciones == uno.funciones and segunda.dulceria == uno.dulceria


def test_una_categoria_nueva_o_sin_precio_no_rompe() -> None:
    datos = _datos()
    rara = dominio.FuncionFutura(
        id=UUID(int=1), fecha=datos.semana_inicio, hora=time(17), sede_id=UUID(int=2),
        sala_tipo="imax", formato="4D", genero=None, semanas_desde_estreno=0, popularidad=0.5,
        es_feriado=False, precio_centimos=None, capacidad=100,
    )  # fmt: skip
    otra = dominio.Datos(
        datos.historial, datos.dulceria, datos.productos, datos.sedes, [rara], datos.semana_inicio
    )
    (fila,) = modelo.entrenar_y_predecir(otra).funciones
    assert Decimal(0) <= fila[1] <= Decimal(1)


def test_sin_historial_falla() -> None:
    datos = _datos()
    vacio = dominio.Datos([], [], datos.productos, datos.sedes, [], datos.semana_inicio)
    with pytest.raises(ValueError):
        modelo.entrenar_y_predecir(vacio)
