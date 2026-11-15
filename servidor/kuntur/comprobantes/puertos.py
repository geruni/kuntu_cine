"""Puerto ``ProveedorComprobantes`` (E02 §4, E03 §6).

Reglas para todo adaptador (E03 §6): ninguna excepcion de la libreria sale del adaptador (se
traduce a ``ErrorDeProveedor(reintentable)``); tiempos limite de 3 s (conexion) y 10 s
(respuesta); el adaptador no escribe en la base. El documento es idempotente por ``(serie,
numero)``: reenviar el mismo numero devuelve el mismo resultado (E08 §5.5).
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, Protocol

TIEMPO_CONEXION_S = 3.0
TIEMPO_RESPUESTA_S = 10.0

TipoComprobante = Literal["boleta", "factura", "nota_credito"]
EstadoEmision = Literal["aceptado", "rechazado"]


@dataclass(frozen=True)
class Linea:
    descripcion: str
    cantidad: int
    precio_centimos: int


@dataclass(frozen=True)
class DocumentoAfectado:
    tipo: Literal["boleta", "factura"]
    serie: str
    numero: int


@dataclass(frozen=True)
class DocumentoFiscal:
    """El documento de E08 §5.5. ``receptor_doc_numero`` va en claro solo en memoria."""

    tipo: TipoComprobante
    serie: str
    numero: int
    fecha_emision: date
    total_centimos: int
    base_imponible_centimos: int
    igv_centimos: int
    es_gratuita: bool
    lineas: list[Linea]
    receptor_doc_tipo: str | None = None
    receptor_doc_numero: str | None = field(default=None, repr=False)
    receptor_nombre: str | None = field(default=None, repr=False)
    documento_afectado: DocumentoAfectado | None = None
    clave_idempotencia: str = ""


@dataclass(frozen=True)
class ResultadoEmision:
    estado: EstadoEmision
    referencia: str | None
    hash: str | None
    motivo: str | None
    respuesta: dict[str, Any] = field(default_factory=dict)


class ProveedorComprobantes(Protocol):
    async def emitir(self, documento: DocumentoFiscal) -> ResultadoEmision: ...

    async def consultar(self, serie: str, numero: int) -> ResultadoEmision | None: ...
