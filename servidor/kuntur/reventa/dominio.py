"""Reglas puras de la reventa (E09 §11.1; RN-31, RN-32, RN-34). Sin base ni red."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from kuntur.plataforma.dinero import redondear_centimo
from kuntur.plataforma.errores import ErrorDeNegocio

PASO_PRECIO_CENTIMOS = 50  # RN-14: todo precio es multiplo de 0,50

# ``datos.motivo`` de ``NO_REVENDIBLE`` (E07 §9).
MOTIVO_ESTADO = "estado"
MOTIVO_CORTESIA = "cortesia"
MOTIVO_TIPO = "tipo_entrada"
MOTIVO_FUNCION_INICIADA = "funcion_iniciada"
MOTIVO_PRECIO = "precio_mayor_al_pagado"
MOTIVO_MAXIMO = "maximo_ofertas"

# ``oferta_reventa.motivo_cierre`` (E08 §1.2 ``oferta.retirada``: ``{…, motivo}``).
CIERRE_VENDEDOR = "vendedor"
CIERRE_FUNCION_CANCELADA = "funcion_cancelada"
CIERRE_INICIO_FUNCION = "inicio_funcion"
CIERRE_VENDIDA = "vendida"


@dataclass(frozen=True)
class Montos:
    precio: int
    comision: int
    neto: int


def montos(precio_centimos: int, comision_pct: int | Decimal | str) -> Montos:
    """RN-32 (E09 §11.1): ``comision = redondear_centimo(precio × pct / 100)``, ``neto = precio −
    comision``. Con ``Decimal``: 18,00 al 10 % → 1,80 y 16,20."""
    comision = redondear_centimo(Decimal(precio_centimos) * Decimal(str(comision_pct)) / 100)
    return Montos(precio_centimos, comision, precio_centimos - comision)


def no_revendible(motivo: str, detalle: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_REVENDIBLE", detalle, motivo=motivo)


def exigir_revendible(
    *,
    estado: str,
    es_cortesia: bool,
    tipo_revendible: bool,
    venta_web_abierta: bool,
    precio_centimos: int,
    precio_pagado_centimos: int,
    ofertas_publicadas: int,
    max_ofertas: int,
) -> None:
    """Las condiciones de E09 §11.1, en un orden fijo: la primera que falla da el motivo.

    El orden va de lo que es de la entrada (estado, cortesia, tipo) a lo que es de la funcion y
    de la oferta. Una cortesia se mira antes que el tipo: es lo mas especifico (CB-55)."""
    if estado != "vigente":
        raise no_revendible(MOTIVO_ESTADO, "Solo se revende una entrada vigente.")
    if es_cortesia:
        raise no_revendible(MOTIVO_CORTESIA, "Una cortesia no se puede revender.")
    if not tipo_revendible:
        raise no_revendible(MOTIVO_TIPO, "Solo se revenden entradas de tarifa adulto.")
    if not venta_web_abierta:
        raise no_revendible(MOTIVO_FUNCION_INICIADA, "La venta de esta funcion ya cerro.")
    if precio_centimos > precio_pagado_centimos:
        raise no_revendible(MOTIVO_PRECIO, "El precio no puede superar lo que pagaste.")
    if ofertas_publicadas >= max_ofertas:
        raise no_revendible(
            MOTIVO_MAXIMO, f"Ya tienes {max_ofertas} ofertas publicadas en esta funcion."
        )


def exigir_precio_valido(precio_centimos: int) -> None:
    """Forma del precio (no es una regla de RN-31): mayor que 0 y multiplo de 0,50. Lo que no
    cumple es ``VALIDACION``, como cualquier monto mal formado (E09 §1.5)."""
    if precio_centimos <= 0 or precio_centimos % PASO_PRECIO_CENTIMOS != 0:
        raise ErrorDeNegocio(
            "VALIDACION",
            "El precio debe ser mayor que 0 y multiplo de 0.50.",
            errores=[{"campo": "precio", "mensaje": "Mayor que 0 y multiplo de 0.50"}],
        )


def reserva_vigente(reserva_vence_en: datetime | None, ahora: datetime) -> bool:
    """E09 §11.2: hay comprador en curso si la reserva no ha vencido."""
    return reserva_vence_en is not None and reserva_vence_en > ahora
