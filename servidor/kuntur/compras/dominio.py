"""Reglas puras de la compra, sin base de datos ni reloj (E07 §6.2–6.3; E09 §5.1–5.2; E05 §2.3).

Todo lo que se decide aqui recibe sus datos ya leidos: asi se prueba sin PostgreSQL.
"""

import json
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from kuntur.plataforma.errores import ErrorDeNegocio

EstadoCompra = Literal[
    "iniciada", "cobrada", "completada", "fallida", "expirada", "reembolsando", "reembolsada"
]
FINALES: frozenset[str] = frozenset({"completada", "reembolsada", "fallida", "expirada"})

# E02 §14: 'KC-' + 8 caracteres de base32 Crockford (sin I, L, O ni U).
ALFABETO_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LARGO_CODIGO = 8
PESOS_RUC = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)

# Motivos de fin de la compra (``compra.motivo_fin``). E02 no los enumera: se usan los de E09
# (``apartado_vencido`` en §4.3, ``falla_post_cobro`` en §5.3) y el motivo del rechazo del pago.
MOTIVO_APARTADO_VENCIDO = "apartado_vencido"
MOTIVO_APARTADO_CANCELADO = "apartado_cancelado"
MOTIVO_FALLA_POST_COBRO = "falla_post_cobro"
# Regularizacion (E09 §17.3) que nadie pago antes de su ``vence_en`` (no tiene apartado).
MOTIVO_VENCIDA = "vencida"
# E09 §8 (a): compra `iniciada` sin intento en proceso de una funcion que se cancelo.
MOTIVO_FUNCION_CANCELADA = "funcion_cancelada"


def nuevo_codigo() -> str:
    """``KC-7H2K9QXM``. 32⁸ ≈ 10¹² combinaciones; la unicidad la garantiza ``compra.codigo``."""
    return "KC-" + "".join(secrets.choice(ALFABETO_CROCKFORD) for _ in range(LARGO_CODIGO))


def ruc_valido(ruc: str) -> bool:
    """11 digitos con el digito verificador de SUNAT (modulo 11) (E07 §6.2)."""
    if len(ruc) != 11 or not ruc.isascii() or not ruc.isdigit():
        return False
    suma = sum(int(d) * p for d, p in zip(ruc[:10], PESOS_RUC, strict=True))
    resto = 11 - suma % 11
    verificador = {10: 0, 11: 1}.get(resto, resto)
    return int(ruc[10]) == verificador


def dni_valido(dni: str) -> bool:
    return len(dni) == 8 and dni.isascii() and dni.isdigit()


# --- comprobante (E07 §6.2, RN-25) ---------------------------------------------------------


@dataclass(frozen=True)
class Comprobante:
    tipo: Literal["boleta", "factura"]
    doc_tipo: Literal["dni", "ruc"] | None
    documento: str | None
    razon_social: str | None


def _invalido(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


def comprobante(
    tipo: str, dni: str | None, ruc: str | None, razon_social: str | None
) -> Comprobante:
    if tipo == "boleta":
        if ruc is not None or razon_social is not None:
            raise _invalido("comprobante", "Una boleta no lleva RUC ni razon social.")
        if dni is None:
            return Comprobante("boleta", None, None, None)
        if not dni_valido(dni):
            raise _invalido("comprobante.dni", "El DNI tiene 8 digitos.")
        return Comprobante("boleta", "dni", dni, None)
    if tipo == "factura":
        if dni is not None:
            raise _invalido("comprobante.dni", "Una factura no lleva DNI.")
        if ruc is None or not ruc_valido(ruc):
            raise _invalido("comprobante.ruc", "RUC invalido: 11 digitos y digito verificador.")
        if not razon_social or not razon_social.strip():
            raise _invalido("comprobante.razon_social", "Falta la razon social.")
        return Comprobante("factura", "ruc", ruc, razon_social.strip())
    raise _invalido("comprobante.tipo", "El comprobante es boleta o factura.")


def exigir_documento(c: Comprobante, total_centimos: int, umbral_dni_centimos: int) -> None:
    """RN-25: una boleta por encima de ``boleta_monto_dni_centimos`` lleva DNI."""
    if c.tipo == "boleta" and c.documento is None and total_centimos > umbral_dni_centimos:
        raise ErrorDeNegocio(
            "DOCUMENTO_REQUERIDO",
            "Una boleta de este monto necesita el DNI del comprador.",
            umbral=umbral_dni_centimos,
        )


# --- items (E07 §6.2, RN-16) ---------------------------------------------------------------


@dataclass(frozen=True)
class AsientoApartado:
    """Lo que el apartado congelo para un asiento (E06 §5)."""

    asiento_id: UUID
    etiqueta: str
    tipo: str
    precio_adulto_centimos: int
    precios_por_tipo: Mapping[str, int]
    tipos_permitidos: Sequence[str]
    detalle_precio: Any


@dataclass(frozen=True)
class Item:
    asiento_id: UUID
    etiqueta: str
    tipo_entrada: str
    precio_centimos: int
    precio_adulto_centimos: int
    detalle_precio: Any


def armar_items(
    asientos: Sequence[AsientoApartado], pedidos: Sequence[tuple[UUID, str]]
) -> list[Item]:
    """Los items deben cubrir **exactamente** los asientos del apartado; cada precio sale de
    ``precios_por_tipo`` del apartado (el cliente no envia precios)."""
    por_id = {a.asiento_id: a for a in asientos}
    ids = [p[0] for p in pedidos]
    if len(set(ids)) != len(ids) or set(ids) != set(por_id):
        raise _invalido("items", "Los items deben cubrir exactamente los asientos del apartado.")
    items = []
    for asiento_id, tipo in pedidos:
        a = por_id[asiento_id]
        if tipo not in a.tipos_permitidos:
            # Un espacio para silla de ruedas solo admite 'discapacidad' (RN-08, E07 §6.1).
            raise ErrorDeNegocio(
                "ASIENTO_RESTRINGIDO",
                f"El asiento {a.etiqueta} no admite el tipo {tipo}.",
                asiento_ids=[str(asiento_id)],
            )
        precio = a.precios_por_tipo.get(tipo)
        if precio is None:
            raise _invalido("items.tipo_entrada", f"No hay precio para el tipo {tipo}.")
        items.append(
            Item(a.asiento_id, a.etiqueta, tipo, precio, a.precio_adulto_centimos, a.detalle_precio)
        )
    return items


def detalle_json(detalle: Any) -> str:
    return detalle if isinstance(detalle, str) else json.dumps(detalle)


# --- pago (E09 §5.1–5.2) -------------------------------------------------------------------


def exigir_pagable(
    *,
    estado: str,
    hay_en_proceso: bool,
    vence_en: datetime,
    ahora: datetime,
    medio: str,
    total_centimos: int,
    yape_max_centimos: int,
) -> None:
    """Las verificaciones de T1 que siguen a la de la clave, en el orden de E09 §5.1. El bloqueo de
    pagos (``PAGOS_BLOQUEADOS``) y el cortacircuitos los pone quien llama."""
    if estado != "iniciada":
        raise ErrorDeNegocio("ESTADO_INVALIDO", f"La compra esta {estado}.")
    if hay_en_proceso:
        raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya hay un pago en proceso.")
    if ahora >= vence_en:
        raise ErrorDeNegocio("APARTADO_VENCIDO")
    if medio == "yape" and total_centimos > yape_max_centimos:
        raise ErrorDeNegocio(
            "MONTO_EXCEDE_LIMITE", "El monto supera el maximo de Yape.", maximo=yape_max_centimos
        )


Destino = Literal["cobrada", "fallida", "expirada"] | None


def destino_tras_resultado(
    *,
    estado_resultado: str,
    reintentable: bool,
    rechazos_tras_este: int,
    max_intentos: int,
    apartado_activo: bool,
) -> Destino:
    """A donde pasa una compra ``iniciada`` cuando se resuelve su intento (E09 §5.2; S-10)."""
    if estado_resultado == "aprobado":
        return "cobrada"
    if not reintentable or rechazos_tras_este >= max_intentos:
        return "fallida"
    if not apartado_activo:
        return "expirada"
    return None


def intentos_restantes(rechazos: int, max_intentos: int) -> int:
    return max(0, max_intentos - rechazos)
