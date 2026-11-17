"""Puerto ``PasarelaPagos`` (E02 §4, E03 §6).

Reglas para todo adaptador (E03 §6):

1. Ninguna excepcion de la libreria del proveedor sale del adaptador: se traduce a
   ``ErrorDeProveedor(reintentable)``. ``reintentable`` es verdadero solo ante error de conexion,
   tiempo agotado o ``5xx`` (E09 §5.4): son los unicos casos que se reintentan y que cuentan para
   el cortacircuitos.
2. Tiempos limite explicitos: conexion 3 s, respuesta 10 s.
3. Toda operacion que cambia algo lleva ``clave_idempotencia``.
4. El adaptador no escribe en la base de datos.

Los reintentos y el cortacircuitos **no** son del adaptador: los pone ``pagos.servicio.cobrar``
para que valgan igual con cualquier pasarela.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol

EstadoCargo = Literal["aprobado", "rechazado", "pendiente"]
EstadoReembolso = Literal["completado", "pendiente", "rechazado"]
TipoAviso = Literal["cargo.aprobado", "cargo.rechazado", "reembolso.completado"]  # E08 §5.3

TIEMPO_CONEXION_S = 3.0  # E03 §6 regla 2
TIEMPO_RESPUESTA_S = 10.0


@dataclass(frozen=True)
class ResultadoCargo:
    estado: EstadoCargo
    referencia_pasarela: str | None
    clave_idempotencia: str
    monto_centimos: int
    motivo: str | None  # p. ej. 'fondos_insuficientes'
    reintentable: bool
    # Lo necesita el reembolso de un cargo sin compra (E09 §5.7.1: ``medio = cargo.medio``).
    medio: str | None = None


@dataclass(frozen=True)
class ResultadoReembolso:
    """E03 §6 nombra el tipo sin campos; estos son los del reembolso de E08 §5.2."""

    estado: EstadoReembolso
    referencia_pasarela: str | None
    clave_idempotencia: str
    monto_centimos: int
    referencia_cargo: str | None
    motivo: str | None = None


@dataclass(frozen=True)
class AvisoPasarela:
    """Un aviso ya verificado. ``cargo`` o ``reembolso`` segun el ``tipo``."""

    evento_id: str
    tipo: str
    creado_en: datetime | None
    cuerpo: Mapping[str, Any] = field(repr=False)
    cargo: ResultadoCargo | None = None
    reembolso: ResultadoReembolso | None = None


class FirmaInvalida(Exception):
    """La firma o la marca de tiempo del aviso no son validas (RF-SIS-02)."""


class PasarelaPagos(Protocol):
    nombre: str  # 'simulada' | 'mercadopago'

    async def crear_cargo(
        self,
        *,
        clave_idempotencia: str,
        monto_centimos: int,
        medio: str,
        token: str,
        referencia: str,
    ) -> ResultadoCargo: ...

    async def consultar_cargo(self, *, clave_idempotencia: str) -> ResultadoCargo | None: ...

    async def listar_cargos(self, *, desde: datetime, hasta: datetime) -> list[ResultadoCargo]: ...

    async def crear_reembolso(
        self, *, clave_idempotencia: str, referencia_pasarela: str, monto_centimos: int
    ) -> ResultadoReembolso: ...

    async def consultar_reembolso(
        self, *, clave_idempotencia: str
    ) -> ResultadoReembolso | None: ...

    async def listar_reembolsos(
        self, *, desde: datetime, hasta: datetime
    ) -> list[ResultadoReembolso]:
        """E08 §5.2 ``GET /reembolsos?desde=&hasta=``: la conciliacion diaria compara los
        reembolsos en los dos sentidos (E09 §5.7). E03 §6 no lo nombra (duda 304)."""
        ...

    def verificar_aviso(self, *, cabeceras: Mapping[str, str], cuerpo: bytes) -> AvisoPasarela:
        """Lanza ``FirmaInvalida`` si la firma o la marca de tiempo no son validas."""
        ...
