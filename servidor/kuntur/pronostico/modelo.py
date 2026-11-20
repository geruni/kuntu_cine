"""Entrenamiento, validacion temporal y prediccion (E09 §15.2 y §15.3 pasos 1 a 3).

Solo corre en el ``worker``: pandas y scikit-learn vienen en el extra ``pronostico`` (E03 §2,
ADR-14). Ningun modulo lo importa al cargarse; ``servicio`` lo importa dentro de la funcion que
entrena, y la API nunca llega ahi.

- **Validacion de origen movil, sin fuga** (riesgo de T-049 en G01): para cada una de las ultimas
  6 semanas del historial se entrena con las filas de semanas **estrictamente anteriores** y se
  evalua en esa semana. La linea base (4 semanas previas) y la tasa de dulceria (8 semanas previas)
  tambien miran solo hacia atras. El modelo final, el que predice la semana siguiente, usa todo el
  historial: todo el historial es anterior a la semana que predice.
- **MAPE** sobre funciones con al menos 5 entradas reales; **WAPE** sobre todas (E09 §15.2), las dos
  sobre entradas y como **fraccion** (0,21 = 21 %).
- **Determinista:** ``random_state`` fijo y sin parada temprana (con mas de 10 000 filas,
  ``early_stopping="auto"`` apartaria un 10 % al azar y cortaria antes de las 300 iteraciones).
- **Memoria:** entrenar es una funcion pura de los datos (mismos datos, mismo modelo, mismas
  metricas). Se guarda el ultimo entrenamiento con la huella SHA-256 de lo que ve el modelo (sin
  fechas absolutas): una corrida con el mismo historial solo predice. El reinicio del escenario
  ``base`` pide una corrida en cada archivo de pruebas y el historial es siempre el mismo.
"""

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from kuntur.pronostico import dominio

VARIABLES = (
    "dia_semana",
    "hora",
    "sede",
    "sala_tipo",
    "formato",
    "genero",
    "semanas_desde_estreno",
    "popularidad",
    "es_feriado",
    "precio_relativo",
    "capacidad",
)  # E09 §15.2
CATEGORICAS = ("sede", "sala_tipo", "formato", "genero")
CLAVES_LINEA_BASE = ["sede", "dia_semana", "franja", "sala_tipo"]  # E09 §15.2
GRUPO_PRECIO = ["sede", "sala_tipo", "formato"]
# Cambia si cambia la forma de entrenar o de medir: la memoria no reutiliza lo de otra version.
VERSION = "t049-1"

_COLUMNAS_HISTORIAL = [
    "fecha",
    "hora",
    "sede",
    "sala_tipo",
    "formato",
    "genero",
    "semanas_desde_estreno",
    "popularidad",
    "es_feriado",
    "precio",
    "capacidad",
    "entradas",
]
_COLUMNAS_DULCERIA = ["fecha", "sede", "producto", "unidades", "asistentes"]


def _regresor() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=dominio.ITERACIONES,
        learning_rate=dominio.TASA_APRENDIZAJE,
        random_state=dominio.SEMILLA,
        early_stopping=False,
        categorical_features=[v in CATEGORICAS for v in VARIABLES],
    )


def _hora(t: Any) -> float:
    return float(t.hour + t.minute / 60)


def _semana_de_cine(fechas: pd.Series) -> pd.Series:
    """El jueves que abre la semana de cine de cada fecha."""
    return fechas - pd.to_timedelta((fechas.dt.weekday - dominio.JUEVES) % 7, unit="D")


# --- preparacion ---------------------------------------------------------------------------


@dataclass
class _Tablas:
    h: pd.DataFrame
    d: pd.DataFrame
    origen: pd.Timestamp  # jueves de la semana 0
    categorias: dict[str, list[str]]
    medianas: pd.Series  # precio mediano por GRUPO_PRECIO


def _tablas(datos: dominio.Datos) -> _Tablas:
    h = pd.DataFrame.from_records(list(datos.historial), columns=_COLUMNAS_HISTORIAL)
    if h.empty:
        raise ValueError("no hay historial para entrenar")
    h["fecha"] = pd.to_datetime(h["fecha"])
    inicio = _semana_de_cine(h["fecha"])
    origen = inicio.min()
    h["semana"] = ((inicio - origen).dt.days // 7).astype(int)
    h["dia_semana"] = h["fecha"].dt.weekday
    h["franja"] = h["hora"].map(dominio.franja)
    h["hora"] = h["hora"].map(_hora)
    for c in ("sede", "sala_tipo", "formato", "genero"):
        h[c] = h[c].astype(str)
    h["popularidad"] = h["popularidad"].astype(float)
    h["es_feriado"] = h["es_feriado"].astype(float)
    h["capacidad"] = h["capacidad"].astype(float)
    h["entradas"] = h["entradas"].astype(float)
    h["ocupacion"] = h["entradas"] / h["capacidad"]
    medianas = h.groupby(GRUPO_PRECIO)["precio"].median()
    h["precio_relativo"] = h["precio"] / h.join(medianas.rename("m"), on=GRUPO_PRECIO)["m"]

    d = pd.DataFrame.from_records(list(datos.dulceria), columns=_COLUMNAS_DULCERIA)
    if not d.empty:
        d["fecha"] = pd.to_datetime(d["fecha"])
        d["semana"] = ((_semana_de_cine(d["fecha"]) - origen).dt.days // 7).astype(int)
        d["dia_semana"] = d["fecha"].dt.weekday
        d["sede"] = d["sede"].astype(str)
        d["producto"] = d["producto"].astype(str)
        d["unidades"] = d["unidades"].astype(float)
        d["asistentes"] = d["asistentes"].astype(float)
    categorias = {c: sorted(h[c].unique().tolist()) for c in CATEGORICAS}
    return _Tablas(h, d, origen, categorias, medianas)


def _matriz(df: pd.DataFrame, categorias: dict[str, list[str]]) -> np.ndarray:
    """Las variables en el orden de ``VARIABLES``; una categoria que el modelo no vio queda como
    faltante (``NaN``), que el modelo sabe tratar."""
    columnas = []
    for v in VARIABLES:
        if v in CATEGORICAS:
            codigos = pd.Categorical(df[v], categories=categorias[v]).codes.astype(float)
            codigos[codigos < 0] = np.nan
            columnas.append(codigos)
        else:
            columnas.append(df[v].astype(float).to_numpy())
    return np.column_stack(columnas)


def _huella(t: _Tablas, x: np.ndarray, y: np.ndarray) -> str:
    """Lo que determina el entrenamiento y las metricas, sin fechas absolutas."""
    s = hashlib.sha256()
    parametros = [
        VERSION,
        dominio.ITERACIONES,
        dominio.TASA_APRENDIZAJE,
        dominio.SEMILLA,
        dominio.PLIEGUES,
        dominio.SEMANAS_LINEA_BASE,
        dominio.MINIMO_ENTRADAS_MAPE,
        dominio.SEMANAS_TASA_DULCERIA,
        dominio.DIAS_LINEA_BASE_DULCERIA,
        t.categorias,
    ]
    s.update(json.dumps(parametros, sort_keys=True).encode())
    for arreglo in (x, y, t.h["semana"].to_numpy(), t.h["franja"].to_numpy()):
        s.update(np.ascontiguousarray(arreglo).tobytes())
    if not t.d.empty:
        for c in ("semana", "dia_semana", "unidades", "asistentes"):
            s.update(np.ascontiguousarray(t.d[c].to_numpy()).tobytes())
        s.update("|".join(t.d["sede"] + ":" + t.d["producto"]).encode())
    return s.hexdigest()


# --- metricas --------------------------------------------------------------------------------


def _mape(pred: np.ndarray, real: np.ndarray) -> float | None:
    m = real >= dominio.MINIMO_ENTRADAS_MAPE
    if not m.any():
        return None
    return float(np.mean(np.abs(pred[m] - real[m]) / real[m]))


def _wape(pred: np.ndarray, real: np.ndarray) -> float | None:
    total = float(real.sum())
    if total <= 0:
        return None
    return float(np.abs(pred - real).sum() / total)


def _linea_base(h: pd.DataFrame, semana: int) -> np.ndarray:
    """Promedio de la ocupacion de las 4 semanas previas, misma sede, dia, franja y tipo de sala.
    Sin esa combinacion en las 4 semanas, el promedio de esas 4 semanas."""
    previas = h[(h["semana"] >= semana - dominio.SEMANAS_LINEA_BASE) & (h["semana"] < semana)]
    evaluada = h[h["semana"] == semana]
    medias = previas.groupby(CLAVES_LINEA_BASE)["ocupacion"].mean().rename("lb")
    respaldo = float(previas["ocupacion"].mean()) if len(previas) else 0.0
    linea_base: np.ndarray = (
        evaluada.join(medias, on=CLAVES_LINEA_BASE)["lb"].fillna(respaldo).to_numpy()
    )
    return linea_base


def _tasas(d: pd.DataFrame, hasta_semana: int) -> pd.Series:
    """Unidades / asistentes de las 8 semanas anteriores a ``hasta_semana``, por sede y producto
    (suma de unidades sobre suma de asistentes: un dia con pocos asistentes no pesa igual)."""
    previas = d[(d["semana"] >= hasta_semana - dominio.SEMANAS_TASA_DULCERIA)
                & (d["semana"] < hasta_semana)]  # fmt: skip
    sumas = previas.groupby(["sede", "producto"])[["unidades", "asistentes"]].sum()
    return (sumas["unidades"] / sumas["asistentes"].where(sumas["asistentes"] > 0)).fillna(0.0)


def _dulceria_pliegue(
    d: pd.DataFrame, evaluada: pd.DataFrame, pred_entradas: np.ndarray, semana: int
) -> tuple[float | None, float | None]:
    """WAPE de la dulceria de la semana: asistentes pronosticados × tasa, frente al promedio de los
    4 mismos dias de la semana previos (E09 §15.3 paso 3)."""
    if d.empty:
        return None, None
    asist = (
        evaluada.assign(pred=pred_entradas)
        .groupby(["sede", "fecha"])["pred"]
        .sum()
        .rename("asist_pred")
    )
    dw = d[d["semana"] == semana]
    dw = dw.join(asist, on=["sede", "fecha"]).join(
        _tasas(d, semana).rename("tasa"), on=["sede", "producto"]
    )
    previas = d[(d["semana"] >= semana - dominio.DIAS_LINEA_BASE_DULCERIA) & (d["semana"] < semana)]
    base = previas.groupby(["sede", "producto", "dia_semana"])["unidades"].mean().rename("lb")
    dw = dw.join(base, on=["sede", "producto", "dia_semana"])
    real = dw["unidades"].to_numpy()
    modelo = (dw["asist_pred"].fillna(0.0) * dw["tasa"].fillna(0.0)).to_numpy()
    return _wape(modelo, real), _wape(dw["lb"].fillna(0.0).to_numpy(), real)


def _promedio(valores: list[float | None]) -> float | None:
    presentes = [v for v in valores if v is not None]
    return sum(presentes) / len(presentes) if presentes else None


def _r(valor: float | None) -> float | None:
    return None if valor is None else round(valor, 4)


# --- entrenamiento ---------------------------------------------------------------------------


@dataclass
class _Entrenado:
    modelo: HistGradientBoostingRegressor
    pliegues: list[dict[str, Any]]  # con "semana" como indice relativo
    resumen: dict[str, Any]
    supera: bool


def _validar_y_entrenar(t: _Tablas, x: np.ndarray, y: np.ndarray) -> _Entrenado:
    semanas = np.sort(t.h["semana"].unique())
    if len(semanas) <= dominio.PLIEGUES:
        raise ValueError("historial demasiado corto para 6 pliegues")
    entradas = t.h["entradas"].to_numpy()
    capacidad = t.h["capacidad"].to_numpy()
    pliegues: list[dict[str, Any]] = []
    for semana in semanas[-dominio.PLIEGUES :]:
        entrenar = (t.h["semana"] < semana).to_numpy()  # nunca la semana evaluada ni posteriores
        evaluar = (t.h["semana"] == semana).to_numpy()
        modelo = _regresor().fit(x[entrenar], y[entrenar])
        pred = np.clip(modelo.predict(x[evaluar]), 0.0, 1.0) * capacidad[evaluar]
        base = np.clip(_linea_base(t.h, int(semana)), 0.0, 1.0) * capacidad[evaluar]
        real = entradas[evaluar]
        dulce_modelo, dulce_base = _dulceria_pliegue(t.d, t.h[evaluar], pred, int(semana))
        pliegues.append(
            {
                "semana": int(semana),
                "funciones": int(evaluar.sum()),
                "funciones_mape": int((real >= dominio.MINIMO_ENTRADAS_MAPE).sum()),
                "mape_modelo": _r(_mape(pred, real)),
                "mape_linea_base": _r(_mape(base, real)),
                "wape_modelo": _r(_wape(pred, real)),
                "wape_linea_base": _r(_wape(base, real)),
                "dulceria_wape_modelo": _r(dulce_modelo),
                "dulceria_wape_linea_base": _r(dulce_base),
            }
        )
    resumen = {
        k: _r(_promedio([p[k] for p in pliegues]))
        for k in ("mape_modelo", "mape_linea_base", "wape_modelo", "wape_linea_base",
                  "dulceria_wape_modelo", "dulceria_wape_linea_base")
    }  # fmt: skip
    m, b = resumen["mape_modelo"], resumen["mape_linea_base"]
    supera = m is not None and b is not None and m < b  # RNF-DAT-01
    final = _regresor().fit(x, y)
    return _Entrenado(final, pliegues, resumen, supera)


_memoria: dict[str, _Entrenado] = {}
_cerrojo = threading.Lock()


def _entrenado(t: _Tablas, usar_memoria: bool) -> tuple[_Entrenado, bool]:
    x = _matriz(t.h, t.categorias)
    y = t.h["ocupacion"].to_numpy()
    huella = _huella(t, x, y)
    with _cerrojo:
        if usar_memoria and huella in _memoria:
            return _memoria[huella], True
        entrenado = _validar_y_entrenar(t, x, y)
        if usar_memoria:
            _memoria.clear()  # solo el ultimo: el historial cambia poco
            _memoria[huella] = entrenado
        return entrenado, False


# --- prediccion ------------------------------------------------------------------------------


def _futuras(t: _Tablas, futuras: list[dominio.FuncionFutura]) -> pd.DataFrame:
    f = pd.DataFrame(
        {
            "id": [x.id for x in futuras],
            "fecha": pd.to_datetime([x.fecha for x in futuras]),
            "dia_semana": [x.fecha.weekday() for x in futuras],
            "hora": [_hora(x.hora) for x in futuras],
            "sede": [str(x.sede_id) for x in futuras],
            "sala_tipo": [x.sala_tipo for x in futuras],
            "formato": [x.formato for x in futuras],
            "genero": [x.genero for x in futuras],
            "semanas_desde_estreno": [x.semanas_desde_estreno for x in futuras],
            "popularidad": [x.popularidad for x in futuras],
            "es_feriado": [1.0 if x.es_feriado else 0.0 for x in futuras],
            "precio": [np.nan if x.precio_centimos is None else x.precio_centimos for x in futuras],
            "capacidad": [x.capacidad for x in futuras],
        }
    )
    mediana = f.join(t.medianas.rename("m"), on=GRUPO_PRECIO)["m"]
    f["precio_relativo"] = f["precio"] / mediana  # sin precio o grupo nuevo: faltante
    return f


def _dulceria_semana(
    t: _Tablas, datos: dominio.Datos, entradas_por_funcion: dict[UUID, float]
) -> list[tuple[UUID, UUID, date, Any]]:
    """Por sede, producto y dia de la semana pronosticada: asistentes esperados × tasa de las 8
    ultimas semanas del historial (E09 §15.3 paso 3)."""
    asistentes: dict[tuple[str, date], float] = {}
    for x in datos.futuras:
        clave = (str(x.sede_id), x.fecha)
        asistentes[clave] = asistentes.get(clave, 0.0) + entradas_por_funcion.get(x.id, 0.0)
    tasas = _tasas(t.d, int(t.d["semana"].max()) + 1).to_dict() if not t.d.empty else {}
    filas = []
    for sede in datos.sedes:
        for producto in datos.productos:
            tasa = float(tasas.get((str(sede), str(producto)), 0.0))
            for i in range(7):
                dia = datos.semana_inicio + timedelta(days=i)
                unidades = asistentes.get((str(sede), dia), 0.0) * tasa
                filas.append((sede, producto, dia, dominio.unidades_guardadas(unidades)))
    return filas


def entrenar_y_predecir(datos: dominio.Datos, *, usar_memoria: bool = True) -> dominio.Resultado:
    """Pasos 1 a 3 de E09 §15.3. Corre en un hilo aparte (``asyncio.to_thread``)."""
    t = _tablas(datos)
    entrenado, de_memoria = _entrenado(t, usar_memoria)
    funciones: list[tuple[UUID, Any, Any]] = []
    entradas_por_funcion: dict[UUID, float] = {}
    futuras = list(datos.futuras)
    if futuras:
        f = _futuras(t, futuras)
        prediccion = entrenado.modelo.predict(_matriz(f, t.categorias))
        for x, valor in zip(futuras, prediccion, strict=True):
            ocupacion = dominio.ocupacion_guardada(float(valor))
            entradas = dominio.entradas_esperadas(ocupacion, x.capacidad)
            funciones.append((x.id, ocupacion, entradas))
            entradas_por_funcion[x.id] = float(entradas)
    dulceria = _dulceria_semana(t, datos, entradas_por_funcion)
    origen = t.origen.date()
    metricas = {
        "unidad": "fraccion",
        "pliegues": [
            {**p, "semana": (origen + timedelta(weeks=p["semana"])).isoformat()}
            for p in entrenado.pliegues
        ],
        **entrenado.resumen,
        "modelo": {
            "nombre": dominio.MODELO,
            "iteraciones": dominio.ITERACIONES,
            "tasa_aprendizaje": dominio.TASA_APRENDIZAJE,
            "semilla": dominio.SEMILLA,
            "variables": list(VARIABLES),
            "reutilizado": de_memoria,
        },
        "historial": {
            "funciones": len(t.h),
            "desde": t.h["fecha"].min().date().isoformat(),
            "hasta": t.h["fecha"].max().date().isoformat(),
        },
        "funciones_pronosticadas": len(funciones),
    }
    return dominio.Resultado(metricas, entrenado.supera, funciones, dulceria)
