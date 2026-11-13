"""Modelos de entrada de ``precios`` (E07 §13).

Los montos van como texto ``"18.50"`` (E07 §1): un texto con otra forma es ``VALIDACION``; uno con
la forma correcta pero que no cumple RF-GER-03 (no multiplo de 0,50, piso bajo) es
``PRECIO_INVALIDO``, que decide el dominio (E09 §2.5).
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from kuntur.plataforma.dinero import PATRON_TEXTO
from kuntur.plataforma.esquemas import EsquemaEntrada

Monto = Annotated[str, Field(pattern=PATRON_TEXTO.pattern)]
Porcentaje = Annotated[Decimal, Field(max_digits=7, decimal_places=2)]


class PedidoTipoEntrada(EsquemaEntrada):
    codigo: str = Field(pattern=r"^[a-z][a-z_]{2,19}$")
    abreviatura: str = Field(pattern=r"^[A-Z]{2}$")
    nombre: str = Field(min_length=1, max_length=60)
    descuento_pct: Decimal = Field(ge=0, lt=100, max_digits=5, decimal_places=2)
    documento_texto: str | None = Field(default=None, min_length=1, max_length=200)


class CambioTipoEntrada(EsquemaEntrada):
    nombre: str = Field(min_length=1, max_length=60)
    descuento_pct: Decimal = Field(ge=0, lt=100, max_digits=5, decimal_places=2)
    requiere_documento: bool
    documento_texto: str | None = Field(default=None, min_length=1, max_length=200)
    activo: bool


class PedidoBorrador(EsquemaEntrada):
    basada_en_id: UUID | None = None
    nota: str = Field(default="", max_length=500)


class PrecioBaseEntrada(EsquemaEntrada):
    sede_id: UUID
    formato: Literal["2D", "3D"]
    clase_precio: Literal["regular", "prime"]
    monto: Monto
    piso: Monto
    techo: Monto


class ReglaEntrada(EsquemaEntrada):
    id: UUID | None = None  # sin id: regla nueva
    nombre: str = Field(min_length=1, max_length=100)
    prioridad: int = Field(ge=0, le=10_000)
    # El rango (−100, 200] y el 0 los rechaza el dominio con PRECIO_INVALIDO (E09 §2.5.3).
    ajuste_pct: Porcentaje
    activa: bool = True
    condiciones: dict[str, Any] = Field(default_factory=dict)


class VersionEntrada(EsquemaEntrada):
    """``PUT`` con la version completa (E07 §13.1). Los campos de solo lectura que trae el
    ``GET`` se aceptan y se ignoran (duda 11 de la verificadora)."""

    id: UUID | None = None
    numero: int | None = None
    estado: str | None = None
    vigente_desde: Any = None
    vigente_hasta: Any = None
    basada_en_id: UUID | None = None
    creado_en: Any = None
    nota: str = Field(default="", max_length=500)
    tope_descuento_pct: Decimal = Field(ge=0, le=90, max_digits=5, decimal_places=2)
    precios_base: list[PrecioBaseEntrada] = Field(max_length=500)
    reglas: list[ReglaEntrada] = Field(default_factory=list, max_length=100)


class PedidoSimulacion(EsquemaEntrada):
    semana_inicio: date


class PedidoPublicacion(EsquemaEntrada):
    vigente_desde: AwareDatetime
    vigente_hasta: AwareDatetime | None = None
