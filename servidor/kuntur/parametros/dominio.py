"""Validacion de un valor de parametro (RF-GER-16). Sin base de datos."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Parametro:
    clave: str
    valor: int
    minimo: Decimal | None
    maximo: Decimal | None
    descripcion: str


def motivo_invalido(valor: Any, minimo: Decimal | None, maximo: Decimal | None) -> str | None:
    """Por que ``valor`` no sirve, o ``None``. Todos los parametros de E02 §10 son enteros."""
    if isinstance(valor, bool) or not isinstance(valor, int):
        return "Debe ser un numero entero"
    if minimo is not None and valor < minimo:
        return f"Debe ser mayor o igual que {minimo}"
    if maximo is not None and valor > maximo:
        return f"Debe ser menor o igual que {maximo}"
    return None


# E02 §10. Son los mismos de la migracion 0002; una prueba de integracion compara ambos.
VALORES_E02: dict[str, int] = {
    "apartado_duracion_seg": 480,
    "pago_gracia_seg": 120,
    "pago_max_intentos": 3,
    "max_asientos_por_compra": 10,
    "preventa_max_asientos_por_cuenta": 6,
    "publicidad_min": 15,
    "limpieza_min": 20,
    "taquilla_venta_hasta_min": 20,
    "cambio_precio_umbral_aprobacion_pct": 30,
    "cortesia_cupo_pct": 5,
    "cortesia_umbral_masiva": 20,
    "boleta_monto_dni_centimos": 70000,
    "yape_max_cargo_centimos": 200000,
    "reembolso_plazo_min": 120,
    "cancelacion_plazo_eleccion_h": 48,
    "reventa_comision_pct": 10,
    "reventa_max_ofertas_por_funcion": 4,
    "ingreso_abre_min_antes": 30,
    "ingreso_cierra_min_despues": 30,
    "aforo_alerta_pct": 90,
    "pase_duracion_seg": 600,
    "fila_max_activos": 2000,
    "fila_ritmo_general_por_min": 500,
    "fila_sondeo_seg": 6,
    "acceso_max_intentos": 5,
    "acceso_bloqueo_min": 15,
    "pago_rechazos_para_bloqueo": 3,
    "pago_bloqueo_min": 30,
    "antifraude_max_compras_hora": 5,
    "limite_cuenta_por_seg": 5,
    "reclamo_plazo_dias_habiles": 15,
    "cuenta_inactividad_dias": 1095,
}
