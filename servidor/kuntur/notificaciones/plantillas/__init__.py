"""Plantillas de correo (E08 §2 regla 4): HTML y texto plano, en español, sin datos sensibles."""

import html
from dataclasses import dataclass
from importlib import resources
from string import Template

ASUNTOS = {"codigo_acceso": "Tu código de acceso a Kuntur Cines"}


@dataclass(frozen=True)
class CorreoArmado:
    asunto: str
    html: str
    texto: str


def armar(nombre: str, **valores: str) -> CorreoArmado:
    carpeta = resources.files(__package__)
    texto = Template((carpeta / f"{nombre}.txt").read_text(encoding="utf-8"))
    pagina = Template((carpeta / f"{nombre}.html").read_text(encoding="utf-8"))
    escapados = {k: html.escape(v) for k, v in valores.items()}
    return CorreoArmado(
        asunto=ASUNTOS[nombre],
        html=pagina.substitute(escapados),
        texto=texto.substitute(valores),
    )
