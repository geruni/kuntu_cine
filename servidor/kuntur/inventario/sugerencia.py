"""Sugerencia de asientos (E09 §14; RF-CLI-04). Dominio puro: sin base de datos ni reloj.

Heuristica voraz: se puntua cada ventana de ``n`` asientos libres contiguos de un segmento y se
devuelve la mejor; si no hay, el mejor par de medias ventanas en filas contiguas. Los puntajes se
calculan con ``Fraction`` para que los empates sean exactos y el desempate de E09 §14 decida.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Literal
from uuid import UUID

from kuntur.inventario.dominio import Asiento, segmentos

Preferencia = Literal["centro", "pasillo"]
Motivo = Literal["SIN_BLOQUE", "PRESUPUESTO_INSUFICIENTE"]

TIPOS_SUGERIBLES = ("regular", "prime")  # nunca silla de ruedas ni acompanante (E09 §14)
# (w_fila, w_centro, w_pasillo)
PESOS: dict[str, tuple[Fraction, Fraction, Fraction]] = {
    "centro": (Fraction(1, 2), Fraction(1, 2), Fraction(0)),
    "pasillo": (Fraction(2, 5), Fraction(1, 10), Fraction(1, 2)),
}


@dataclass(frozen=True)
class Sugerencia:
    asiento_ids: list[UUID]
    total_adulto_centimos: int | None
    motivo: Motivo | None


@dataclass(frozen=True)
class _Ventana:
    asientos: tuple[Asiento, ...]
    indice_fila: int
    puntaje: Fraction
    distancia_fila: int

    @property
    def columna(self) -> int:
        return self.asientos[0].columna

    @property
    def ultima(self) -> int:
        return self.asientos[-1].columna


def deja_aislado(segmento: Sequence[Asiento], ocupados: Collection[UUID], i: int, j: int) -> bool:
    """¿La ventana ``segmento[i:j]`` deja solo a un vecino libre? (E09 §3.1, **sin** la excepcion
    de S-13). Solo pueden quedar solos los dos asientos pegados a la ventana."""
    for k, otro in ((i - 1, i - 2), (j, j + 1)):
        if not 0 <= k < len(segmento) or segmento[k].id in ocupados:
            continue
        # El vecino libre queda solo si su otro lado es borde u ocupado.
        if not 0 <= otro < len(segmento) or segmento[otro].id in ocupados:
            return True
    return False


def _redondear(x: Decimal) -> int:
    return int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _ventanas(
    plano: Sequence[Asiento],
    no_libres: Collection[UUID],
    n: int,
    preferencia: Preferencia,
    precio_de: Mapping[str, int | None],
    presupuesto: int | None,
) -> list[_Ventana]:
    filas = sorted({a.fila for a in plano})
    total_filas = len(filas)
    ideal = _redondear(Decimal("0.65") * (total_filas - 1))
    columnas = max(a.columna for a in plano)
    centro_sala = Fraction(min(a.columna for a in plano) + columnas, 2)
    w_fila, w_centro, w_pasillo = PESOS[preferencia]
    resultado: list[_Ventana] = []
    for seg in segmentos(plano):
        indice = filas.index(seg[0].fila)
        for i in range(len(seg) - n + 1):
            v = seg[i : i + n]
            if any(
                a.id in no_libres
                or a.tipo not in TIPOS_SUGERIBLES
                or precio_de.get(a.clase_precio) is None
                for a in v
            ):
                continue
            if presupuesto is not None and _total(v, precio_de) > presupuesto:
                continue
            if deja_aislado(seg, no_libres, i, i + n):
                continue
            cercania = 1 - Fraction(abs(indice - ideal), total_filas)
            centro_v = Fraction(v[0].columna + v[-1].columna, 2)
            centralidad = 1 - abs(centro_v - centro_sala) / Fraction(columnas, 2)
            toca = 1 if i == 0 or i + n == len(seg) else 0
            resultado.append(
                _Ventana(
                    tuple(v),
                    indice,
                    w_fila * cercania + w_centro * centralidad + w_pasillo * toca,
                    abs(indice - ideal),
                )
            )
    return resultado


def _total(asientos: Sequence[Asiento], precio_de: Mapping[str, int | None]) -> int:
    return sum(precio_de[a.clase_precio] or 0 for a in asientos)


def _mejor_bloque(ventanas: list[_Ventana]) -> _Ventana | None:
    # Mayor puntaje; empate: fila mas cercana a la ideal, luego menor columna (E09 §14).
    return min(ventanas, key=lambda v: (-v.puntaje, v.distancia_fila, v.columna), default=None)


def _mejor_par(
    grandes: list[_Ventana],
    chicas: list[_Ventana],
    precio_de: Mapping[str, int | None],
    presupuesto: int | None,
) -> list[Asiento] | None:
    """Filas contiguas cuyas columnas se solapan. E09 §14 no define el puntaje del par: se suma
    el de las dos ventanas y se desempata como un bloque (duda anotada en el avance)."""
    mejor: tuple[tuple[Fraction, int, int], list[Asiento]] | None = None
    for a in grandes:
        for b in chicas:
            if abs(a.indice_fila - b.indice_fila) != 1:
                continue
            if a.ultima < b.columna or b.ultima < a.columna:
                continue
            asientos = [*a.asientos, *b.asientos]
            if presupuesto is not None and _total(asientos, precio_de) > presupuesto:
                continue
            clave = (
                -(a.puntaje + b.puntaje),
                min(a.distancia_fila, b.distancia_fila),
                min(a.columna, b.columna),
            )
            if mejor is None or clave < mejor[0]:
                mejor = (clave, asientos)
    return None if mejor is None else mejor[1]


def _buscar(
    plano: Sequence[Asiento],
    no_libres: Collection[UUID],
    n: int,
    preferencia: Preferencia,
    precio_de: Mapping[str, int | None],
    presupuesto: int | None,
) -> list[Asiento] | None:
    def ventanas(k: int) -> list[_Ventana]:
        return _ventanas(plano, no_libres, k, preferencia, precio_de, presupuesto)

    bloque = _mejor_bloque(ventanas(n))
    if bloque is not None:
        return list(bloque.asientos)
    mitad, resto = (n + 1) // 2, n // 2
    if resto == 0:
        return None
    return _mejor_par(ventanas(mitad), ventanas(resto), precio_de, presupuesto)


def sugerir(
    plano: Sequence[Asiento],
    no_libres: Collection[UUID],
    n: int,
    preferencia: Preferencia,
    precio_de: Mapping[str, int | None],
    presupuesto: int | None = None,
) -> Sugerencia:
    """``precio_de``: precio adulto en centimos por clase de precio (``None`` si la clase no tiene
    precio vigente: esos asientos no se pueden apartar y no se sugieren).

    ``PRESUPUESTO_INSUFICIENTE`` si ni ``n`` asientos de la clase mas barata alcanzan, o si hay
    bloque pero ninguno entra en el presupuesto (solo posible con clases mezcladas).
    """

    def vacia_por(motivo: Motivo) -> Sugerencia:
        return Sugerencia([], None, motivo)

    precios = [p for p in precio_de.values() if p is not None]
    if not plano or not precios:
        return vacia_por("SIN_BLOQUE")
    if presupuesto is not None and n * min(precios) > presupuesto:
        return vacia_por("PRESUPUESTO_INSUFICIENTE")
    elegidos = _buscar(plano, no_libres, n, preferencia, precio_de, presupuesto)
    if elegidos is None:
        if presupuesto is not None and _buscar(plano, no_libres, n, preferencia, precio_de, None):
            return vacia_por("PRESUPUESTO_INSUFICIENTE")
        return vacia_por("SIN_BLOQUE")
    elegidos.sort(key=lambda a: (a.fila, a.columna))
    return Sugerencia([a.id for a in elegidos], _total(elegidos, precio_de), None)
