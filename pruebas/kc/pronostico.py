"""Pronostico (E07 §14; E09 §15; E06 §12; RF-OPE-04, RNF-DAT-01).

- Semana de cine: jueves a miercoles (E09 §15.3). `semana_inicio` = el jueves.
- `GET /admin/pronosticos/corridas` · `POST …` (`202`), `…/funciones`, `…/dulceria`.
- `metricas` (E06 §12): "MAPE y WAPE del modelo y de la linea base, por pliegue". La forma
  JSON no esta fijada (duda): `metricas_mape` busca, por nombre de clave, el MAPE del modelo y
  el de la linea base en cada pliegue.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from kc.flujos import LIMA
from kc.http import Usuario, esperar_estado, items

GERENTE = "gerente1@prueba.kuntur"  # pronostico.ver en todas las sedes (E10 §4)
OPERACIONES = {"LOL": "operaciones.lol@prueba.kuntur", "CUS": "operaciones.cus@prueba.kuntur"}
PLIEGUES = 6  # E09 §15.2
UMBRAL_BAJA_DEMANDA = Decimal("0.30")  # regla "Baja demanda esperada" de la version 1 (V03 §3.4)


def jueves_de_la_semana_siguiente(ahora: datetime) -> date:
    """Jueves que abre la semana de cine siguiente a la de `ahora` (en hora de Lima)."""
    hoy = ahora.astimezone(LIMA).date()
    inicio_actual = hoy - timedelta(days=(hoy.weekday() - 3) % 7)  # jueves de esta semana de cine
    return inicio_actual + timedelta(days=7)


def corridas(u: Usuario) -> list[dict[str, Any]]:
    return items(esperar_estado(u.get("/admin/pronosticos/corridas"), 200))


def lanzar(u: Usuario, semana_inicio: date) -> Any:
    return u.post("/admin/pronosticos/corridas", json={"semana_inicio": semana_inicio.isoformat()})


def funciones(u: Usuario, semana_inicio: date, sede_id: str) -> dict[str, Any]:
    return esperar_estado(
        u.get("/admin/pronosticos/funciones", params={"semana_inicio": semana_inicio.isoformat(), "sede_id": sede_id}), 200
    )


def dulceria(u: Usuario, semana_inicio: date, sede_id: str) -> dict[str, Any]:
    return esperar_estado(
        u.get("/admin/pronosticos/dulceria", params={"semana_inicio": semana_inicio.isoformat(), "sede_id": sede_id}), 200
    )


def numero(valor: Any) -> Decimal:
    """Metricas y ocupaciones: texto o numero JSON → Decimal (sin float para comparar)."""
    return Decimal(str(valor))


def _mape_en(d: dict[str, Any], quien: tuple[str, ...]) -> Decimal | None:
    """MAPE de `quien` en un pliegue: una clave con 'mape' y alguno de `quien`, o un
    sub-objeto de `quien` con una clave 'mape'."""
    for k, v in d.items():
        kl = k.lower()
        if "mape" in kl and any(q in kl for q in quien) and not isinstance(v, (dict, list)):
            return numero(v)
    for k, v in d.items():
        if isinstance(v, dict) and any(q in k.lower() for q in quien):
            for k2, v2 in v.items():
                if k2.lower() == "mape" or k2.lower().startswith("mape"):
                    return numero(v2)
    return None


MODELO = ("modelo",)
LINEA_BASE = ("linea_base", "lineabase", "base")


def pliegues(metricas: Any) -> list[dict[str, Any]]:
    """La lista de pliegues: la primera lista de objetos que aparezca en `metricas`."""
    if isinstance(metricas, list):
        return [p for p in metricas if isinstance(p, dict)]
    if isinstance(metricas, dict):
        for clave in ("pliegues", "folds", "por_pliegue"):
            if isinstance(metricas.get(clave), list):
                return [p for p in metricas[clave] if isinstance(p, dict)]
        for v in metricas.values():
            if isinstance(v, list) and v and all(isinstance(p, dict) for p in v):
                return v
    return []


def metricas_mape(corrida: dict[str, Any]) -> list[tuple[Decimal, Decimal]]:
    """(MAPE modelo, MAPE linea base) por pliegue."""
    resultado = []
    for p in pliegues(corrida.get("metricas")):
        m, b = _mape_en(p, MODELO), _mape_en(p, LINEA_BASE)
        assert m is not None and b is not None, (
            f"no se reconoce el MAPE del modelo y de la linea base en el pliegue {p} (duda: forma de `metricas`)"
        )
        resultado.append((m, b))
    return resultado


def promedio(valores: list[Decimal]) -> Decimal:
    return sum(valores, Decimal(0)) / len(valores)
