"""Reglas puras de los comprobantes (E09 §17.1, E09 §1.4). Sin base de datos."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from kuntur.plataforma.dinero import separar_igv

# E09 §17.1: serie por tipo; la nota de credito depende del comprobante que afecta.
SERIE = {"boleta": "B001", "factura": "F001"}
SERIE_NOTA = {"boleta": "BC01", "factura": "FC01"}
ESPERA_MAX = timedelta(minutes=5)
AAD_RECEPTOR = "comprobante.receptor_doc_cifrado"  # E10 §6: "<tabla>.<columna>"


def serie_de(tipo: str, tipo_afectado: str | None = None) -> str:
    if tipo == "nota_credito":
        if tipo_afectado not in SERIE_NOTA:
            raise ValueError("una nota de credito afecta a una boleta o una factura")
        return SERIE_NOTA[tipo_afectado]
    return SERIE[tipo]


def clave_compra(compra_id: Any) -> str:
    return f"compra:{compra_id}"


def clave_cortesia(cortesia_id: Any) -> str:
    return f"cortesia:{cortesia_id}"


def clave_reembolso(reembolso_id: Any) -> str:
    return f"reembolso:{reembolso_id}"


def espera(intentos: int) -> timedelta:
    """``min(2^intentos s, 5 min)`` (E09 §17.1)."""
    if intentos >= 9:  # 2^9 = 512 s > 300 s: evita potencias enormes
        return ESPERA_MAX
    return min(timedelta(seconds=2**intentos), ESPERA_MAX)


@dataclass(frozen=True)
class Montos:
    total: int
    base: int
    igv: int


def montos(total_centimos: int) -> Montos:
    base, igv = separar_igv(total_centimos)
    return Montos(total_centimos, base, igv)


def lineas_nota(monto_centimos: int, afectado: str) -> list[dict[str, Any]]:
    return [
        {
            "descripcion": f"Devolucion por anulacion de {afectado}",
            "cantidad": 1,
            "precio_centimos": monto_centimos,
        }
    ]


def enmascarar(numero: str | None) -> str | None:
    """Solo los 3 ultimos digitos a la vista (E07 §10, E10)."""
    if not numero:
        return None
    visibles = 3 if len(numero) > 3 else 1
    return "*" * (len(numero) - visibles) + numero[-visibles:]


def validar_lineas(lineas: Sequence[dict[str, Any]]) -> None:
    if not lineas:
        raise ValueError("el proveedor exige al menos una linea")
    for li in lineas:
        if li["cantidad"] < 1 or li["precio_centimos"] < 0 or not li["descripcion"]:
            raise ValueError("linea invalida")
