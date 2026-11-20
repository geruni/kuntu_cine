"""Plantillas de correo (E08 §2 regla 4): HTML y texto plano, en español, sin datos sensibles."""

import html
from dataclasses import dataclass
from importlib import resources
from string import Template

ASUNTOS = {
    "codigo_acceso": "Tu código de acceso a Kuntur Cines",
    "compra_completada": "Tus entradas de Kuntur Cines (compra $codigo)",
    "comprobante_emitido": "Tu comprobante $comprobante de Kuntur Cines",
    "compra_fallida": "No pudimos completar tu compra $codigo",
    "compra_reembolsando": "Te devolveremos el dinero de tu compra $codigo",
    "compra_reembolsada": "Reembolso completado de tu compra $codigo",
    "reembolso_en_taquilla": "Tu reembolso de la compra $codigo te espera en taquilla",
    "aprobacion_pendiente": "Solicitud de aprobación pendiente en Kuntur Cines",
    # Sin "vend" en la de publicada: el asunto de la venta es el unico que lo lleva.
    "reventa_publicada": "Tu entrada de $pelicula está publicada en reventa",
    "reventa_vendida": "Vendiste tu entrada de $pelicula",
    "reventa_expirada": "Tu oferta de reventa de $pelicula terminó",
    "funcion_cancelada": "Se canceló tu función de $pelicula (compra $codigo)",
    "cortesia_emitida": "Tus entradas de cortesía de Kuntur Cines",
    "ancla_auditoria": "Ancla diaria de la auditoría de Kuntur Cines ($fecha)",
    "reclamo_constancia": "Constancia de tu $clase $numero en el Libro de Reclamaciones",
    "reclamo_respuesta": "Respuesta a tu $clase $numero del Libro de Reclamaciones",
}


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
        asunto=Template(ASUNTOS[nombre]).substitute(valores),
        html=pagina.substitute(escapados),
        texto=texto.substitute(valores),
    )
