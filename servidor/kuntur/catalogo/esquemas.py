"""Modelos de entrada de la administracion del catalogo (E07 §12)."""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from kuntur.plataforma.esquemas import EsquemaEntrada

Clasificacion = Literal["APT", "M14", "M18"]
TipoSala = Literal["regular", "3d", "prime"]
TipoAsiento = Literal["regular", "prime", "silla_ruedas", "acompanante"]


class PedidoSede(EsquemaEntrada):
    codigo: str = Field(pattern=r"^[A-Z]{3}$")
    nombre: str = Field(min_length=1, max_length=100)
    ciudad: str = Field(min_length=1, max_length=100)
    zona_precio: Literal["lima", "provincia"]
    direccion: str = Field(min_length=1, max_length=200)
    activa: bool | None = None


class CambioSede(EsquemaEntrada):
    codigo: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    ciudad: str | None = Field(default=None, min_length=1, max_length=100)
    zona_precio: Literal["lima", "provincia"] | None = None
    direccion: str | None = Field(default=None, min_length=1, max_length=200)
    activa: bool | None = None


class PedidoPelicula(EsquemaEntrada):
    titulo: str = Field(min_length=1, max_length=200)
    sinopsis: str = Field(min_length=1, max_length=4000)
    duracion_min: int = Field(ge=30, le=300)
    clasificacion: Clasificacion
    generos: list[str] = Field(default_factory=list, max_length=10)
    poster_url: str = Field(min_length=1, max_length=500)
    estreno_en: date
    popularidad_estimada: Decimal = Field(default=Decimal("0.50"), ge=0, le=1, decimal_places=2)


class CambioPelicula(EsquemaEntrada):
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    sinopsis: str | None = Field(default=None, min_length=1, max_length=4000)
    duracion_min: int | None = Field(default=None, ge=30, le=300)
    clasificacion: Clasificacion | None = None
    generos: list[str] | None = Field(default=None, max_length=10)
    poster_url: str | None = Field(default=None, min_length=1, max_length=500)
    estreno_en: date | None = None
    popularidad_estimada: Decimal | None = Field(default=None, ge=0, le=1, decimal_places=2)
    activa: bool | None = None


class PedidoSala(EsquemaEntrada):
    sede_id: UUID
    numero: int = Field(ge=1, le=99)
    tipo: TipoSala


class CambioSala(EsquemaEntrada):
    numero: int | None = Field(default=None, ge=1, le=99)
    tipo: TipoSala | None = None
    activa: bool | None = None


class AsientoPedido(EsquemaEntrada):
    fila: str = Field(pattern=r"^[A-Z]$")
    numero: int = Field(ge=1, le=99)
    columna: int = Field(ge=1, le=99)
    tipo: TipoAsiento
    pareja: str | None = Field(default=None, pattern=r"^[A-Z]-\d{1,2}$")


class PedidoAsientos(EsquemaEntrada):
    asientos: list[AsientoPedido] = Field(min_length=1, max_length=600)


class PedidoFuncion(EsquemaEntrada):
    pelicula_id: UUID
    sala_id: UUID
    inicia_en: AwareDatetime
    formato: Literal["2D", "3D"]
    idioma: Literal["doblada", "subtitulada"]
    venta_desde: AwareDatetime | None = None


class CambioFuncion(EsquemaEntrada):
    pelicula_id: UUID | None = None
    sala_id: UUID | None = None
    inicia_en: AwareDatetime | None = None
    formato: Literal["2D", "3D"] | None = None
    idioma: Literal["doblada", "subtitulada"] | None = None
    venta_desde: AwareDatetime | None = None


class PedidoCancelacion(EsquemaEntrada):
    motivo: str = Field(min_length=1, max_length=500)


class PedidoReprogramacion(EsquemaEntrada):
    inicia_en: AwareDatetime
    sala_id: UUID | None = None
    motivo: str = Field(min_length=1, max_length=500)
