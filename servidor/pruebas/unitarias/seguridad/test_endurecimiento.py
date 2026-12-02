"""Correcciones de T-054 que no viven en el codigo Python: imagenes y excepciones de gitleaks."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize("dockerfile", ["servidor/Dockerfile", "simulador/Dockerfile"])
def test_la_imagen_aplica_parches_y_no_lleva_pip(dockerfile: str) -> None:
    """trivy encontro urllib3, msgpack y setuptools vulnerables **dentro** del pip de la imagen
    base, y parches de Debian sin aplicar. Las dependencias las instala uv: pip sobra. Ambas
    cosas deben pasar antes de instalar la app y antes de dejar de ser root."""
    texto = (RAIZ / dockerfile).read_text(encoding="utf-8")
    parches = texto.find("apt-get upgrade")
    sin_pip = texto.find("pip uninstall -y")
    assert parches != -1, "falta apt-get upgrade (parches de Debian publicados)"
    assert sin_pip != -1, "la imagen conserva pip y sus librerias vendidas"
    assert "rm -rf /var/lib/apt/lists" in texto
    assert max(parches, sin_pip) < texto.find("uv sync") < texto.find("USER ")


def test_cada_huella_de_gitleaksignore_lleva_su_razon() -> None:
    """E10 §10 y CA-RNF-SEG-06-1: una excepcion de gitleaks sin razon es un secreto escondido."""
    lineas = (RAIZ / ".gitleaksignore").read_text(encoding="utf-8").splitlines()
    huellas = [i for i, x in enumerate(lineas) if x.strip() and not x.startswith("#")]
    assert huellas
    for i in huellas:
        assert re.fullmatch(r"[0-9a-f]{40}:[^:]+:[a-z0-9-]+:\d+", lineas[i]), lineas[i]
        assert lineas[i - 1].startswith("#") and len(lineas[i - 1]) > 20, (
            f"huella sin razon: {lineas[i]}"
        )
