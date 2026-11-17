"""Reglas y limites de E09 §13 sin E/S: que se cuenta, en que ventana y que se decide.

Dos relojes (E03 §7.4, duda 81 de la verificadora, duda 277):

- Los **limites de peticiones** (por cuenta, por correo, por origen, por ruta) y el contador de
  accesos fallidos de R1 viven en Redis con el reloj **real**: miden el ritmo de un cliente, no el
  tiempo de negocio, y una prueba que adelanta el reloj no debe vaciarlos ni llenarlos.
- La **verificacion** de R2 a R6 lee PostgreSQL con el reloj de **negocio** (``:ahora``), igual que
  ``bloqueo.hasta`` y la deduplicacion de alertas: son hechos guardados (``*_en``).

Los algoritmos de las cubetas y las ventanas estan aqui en Python para las pruebas unitarias y
para el contador en memoria; en Redis corren los mismos en Lua (``limites.py``).
"""

import math
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

# --- limites de peticiones (E09 §13) ----------------------------------------------------------


@dataclass(frozen=True)
class Ventana:
    """A lo sumo ``maximo`` peticiones en **cualquier** intervalo de ``segundos`` (ventana
    deslizante exacta: un limite "N cada T" no deja pasar 2N alrededor del cambio de minuto)."""

    maximo: int
    segundos: int


@dataclass(frozen=True)
class Cubeta:
    """Cubeta de fichas: ``ritmo`` por segundo y ``rafaga`` de capacidad."""

    ritmo: float
    rafaga: int


RAFAGA_CUENTA = 10  # E09 §13: "limite_cuenta_por_seg peticiones/s, rafaga 10"

# Alcances de ``verificar_limite`` (E03 §5). "cuenta" es la cubeta de las rutas que modifican; su
# ritmo es el parametro ``limite_cuenta_por_seg``.
VENTANAS: dict[str, Ventana] = {
    "apartar": Ventana(10, 60),  # POST /apartados: 10 por cuenta por minuto
    "turno": Ventana(6, 60),  # POST /filas/*/turnos: 6 por cuenta por minuto
    "codigo_correo": Ventana(3, 600),  # POST /autenticacion/codigos: 3 por correo cada 10 min
    "codigo_origen": Ventana(10, 3600),  # ... y 10 por origen cada hora
}
ALCANCES: frozenset[str] = frozenset({*VENTANAS, "cuenta"})


@dataclass(frozen=True)
class Decision:
    permitida: bool
    reintentar_seg: int = 0  # para Retry-After; >= 1 si no se permite


def segundos_de_espera(milisegundos: float) -> int:
    """Retry-After en segundos enteros, hacia arriba y nunca 0 (un 0 invita a reintentar ya)."""
    return max(1, math.ceil(milisegundos / 1000))


def decidir_ventana(usos_ms: list[float], ahora_ms: float, ventana: Ventana) -> Decision:
    """``usos_ms``: los instantes ya admitidos. Solo una peticion admitida ocupa la ventana: la
    rechazada no la alarga (si no, un cliente que reintenta seguido no saldria nunca)."""
    vigentes = sorted(u for u in usos_ms if u > ahora_ms - ventana.segundos * 1000)
    if len(vigentes) < ventana.maximo:
        return Decision(True)
    libera_en = vigentes[-ventana.maximo] + ventana.segundos * 1000
    return Decision(False, segundos_de_espera(libera_en - ahora_ms))


@dataclass(frozen=True)
class EstadoCubeta:
    fichas: float
    t_ms: float


def decidir_cubeta(
    estado: EstadoCubeta | None, ahora_ms: float, cubeta: Cubeta
) -> tuple[Decision, EstadoCubeta]:
    """Sin estado previo la cubeta esta llena. Un reloj que retrocede (otra replica) no resta."""
    if estado is None:
        fichas = float(cubeta.rafaga)
    else:
        transcurrido = max(0.0, ahora_ms - estado.t_ms) / 1000
        fichas = min(float(cubeta.rafaga), estado.fichas + transcurrido * cubeta.ritmo)
    if fichas >= 1:
        return Decision(True), EstadoCubeta(fichas - 1, ahora_ms)
    falta_ms = (1 - fichas) * 1000 / cubeta.ritmo
    return Decision(False, segundos_de_espera(falta_ms)), EstadoCubeta(fichas, ahora_ms)


# --- reglas R1 a R6 ---------------------------------------------------------------------------

Regla = Literal[
    "acceso_fallido",
    "pagos_rechazados",
    "velocidad_compras",
    "acaparamiento",
    "tarjetas_distintas",
    "reventa_intensiva",
]

VENTANA_ACCESO = timedelta(minutes=15)  # R1
VENTANA_RECHAZOS = timedelta(minutes=30)  # R2
VENTANA_COMPRAS = timedelta(hours=1)  # R3
MAX_ENTRADAS_POR_FUNCION = 10  # R4: "mas de 10 entradas vivas"
VENTANA_MEDIOS = timedelta(hours=1)  # R5
MIN_MEDIOS_RECHAZADOS = 3  # R5: "3 o mas"
VENTANA_OFERTAS = timedelta(days=7)  # R6
MAX_OFERTAS = 8  # R6: "mas de 8"


def r1_bloquea(fallos_en_ventana: int, max_intentos: int) -> bool:
    return fallos_en_ventana >= max_intentos


def r2_bloquea(rechazos_en_ventana: int, para_bloqueo: int) -> bool:
    return rechazos_en_ventana >= para_bloqueo


def r3_alerta(completadas_en_hora: int, max_por_hora: int) -> bool:
    return completadas_en_hora > max_por_hora


def r4_alerta(entradas_vivas: int) -> bool:
    return entradas_vivas > MAX_ENTRADAS_POR_FUNCION


def r5_alerta(medios_rechazados: int) -> bool:
    return medios_rechazados >= MIN_MEDIOS_RECHAZADOS


def r6_alerta(ofertas_en_7_dias: int) -> bool:
    return ofertas_en_7_dias > MAX_OFERTAS


# Deduplicacion de alertas (duda 278): una misma condicion no crea otra alerta mientras dure su
# ventana. R4 no tiene ventana: una alerta por cuenta y funcion. La alerta revisada tambien cuenta
# (revisarla no reabre la condicion: si sigue, ya se vio).
DEDUPLICAR_DURANTE: dict[str, timedelta | None] = {
    "velocidad_compras": VENTANA_COMPRAS,
    "acaparamiento": None,
    "tarjetas_distintas": VENTANA_MEDIOS,
    "reventa_intensiva": VENTANA_OFERTAS,
}


def normalizar_correo(correo: str) -> str:
    """El indice ciego distingue mayusculas: se normaliza antes (E10 §6, ``IndiceCiego``)."""
    return correo.strip().lower()
