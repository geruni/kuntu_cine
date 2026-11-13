"""Fase 1, T-013: CA-RNF-USA-04-1 (tipo Doc).

Comprueba que el informe de evaluacion heuristica existe con el formato de
E12 §9 y que se confirmo en git antes que las pantallas que evalua. Para la
fecha solo se consulta el historial de git (nombres de ruta y fechas), sin
leer el codigo de web/src.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata

import pytest

from kc.config import RAIZ_REPO

pytestmark = pytest.mark.fase1

INFORME = RAIZ_REPO / "docs" / "evidencias" / "usabilidad" / "heuristica.md"


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _primer_commit(*rutas: str) -> int | None:
    salida = subprocess.run(
        ["git", "log", "--reverse", "--format=%ct", "--", *rutas],
        cwd=RAIZ_REPO, capture_output=True, text=True, check=True,
    ).stdout.split()
    return int(salida[0]) if salida else None


def test_CA_RNF_USA_04_1_existe_el_informe_heuristico_con_severidades() -> None:
    assert INFORME.exists(), f"falta {INFORME.relative_to(RAIZ_REPO)} (E12 §9)"
    texto = _sin_tildes(INFORME.read_text(encoding="utf-8"))
    for columna in ("pantalla", "heuristica", "descripcion", "severidad", "correccion"):
        assert columna in texto, f"el informe no tiene la columna '{columna}' (E12 §9)"
    filas = [l for l in texto.splitlines() if l.startswith("|") and not set(l) <= set("|-: ")]
    assert len(filas) >= 2, "el informe no tiene hallazgos"
    assert re.search(r"\|\s*[0-4]\s*\|", texto), "ningun hallazgo tiene severidad de 0 a 4"


def test_CA_RNF_USA_04_1_el_informe_es_anterior_a_las_pantallas() -> None:
    informe = _primer_commit(str(INFORME.relative_to(RAIZ_REPO)))
    assert informe is not None, "el informe no esta confirmado en git"
    pantallas = _primer_commit("web/src/areas/cliente", "web/src/areas/taquilla", "web/src/areas/puerta")
    if pantallas is not None:
        assert informe <= pantallas, "el informe heuristico se confirmo despues de las pantallas"
