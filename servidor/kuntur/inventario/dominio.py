"""Reglas puras de seleccion de asientos (E09 §3; RN-10, RN-11, S-13, S-14).

Sin base de datos: el plano de la sala, los estados y la seleccion llegan por parametro.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

ESTADOS = ("libre", "apartado", "vendido", "bloqueado")  # E02 §6
SILLA = "silla_ruedas"
ACOMPANANTE = "acompanante"
TIPO_SILLA = "discapacidad"  # E07 §6.1: una silla de ruedas solo admite este tipo


@dataclass(frozen=True)
class Asiento:
    id: UUID
    fila: str
    numero: int
    etiqueta: str
    tipo: str
    clase_precio: str
    columna: int
    pareja_asiento_id: UUID | None = None


def restringidos(seleccion: Iterable[UUID], plano: Mapping[UUID, Asiento]) -> list[UUID]:
    """S-14: un ``acompanante`` exige que su pareja este en la misma seleccion."""
    elegidos = set(seleccion)
    return [
        i
        for i in elegidos
        if plano[i].tipo == ACOMPANANTE and plano[i].pareja_asiento_id not in elegidos
    ]


def segmentos(plano: Iterable[Asiento]) -> list[list[Asiento]]:
    """Asientos de una fila con ``columna`` consecutiva; un hueco es un pasillo (E09 §3.1)."""
    por_fila: dict[str, list[Asiento]] = {}
    for a in plano:
        por_fila.setdefault(a.fila, []).append(a)
    resultado: list[list[Asiento]] = []
    for fila in sorted(por_fila):
        actual: list[Asiento] = []
        for a in sorted(por_fila[fila], key=lambda x: x.columna):
            if actual and a.columna != actual[-1].columna + 1:
                resultado.append(actual)
                actual = []
            actual.append(a)
        if actual:
            resultado.append(actual)
    return resultado


def _tramos_libres(segmento: Sequence[Asiento], ocupados: set[UUID]) -> list[int]:
    """Largo de cada tramo de asientos libres contiguos del segmento."""
    largos, largo = [], 0
    for a in segmento:
        if a.id in ocupados:
            if largo:
                largos.append(largo)
            largo = 0
        else:
            largo += 1
    if largo:
        largos.append(largo)
    return largos


def aislados(
    plano: Sequence[Asiento], no_libres: Iterable[UUID], seleccion: Iterable[UUID]
) -> list[Asiento]:
    """RN-11 y S-13: los asientos que la seleccion dejaria solos, si no hay otra combinacion.

    ``no_libres``: los asientos que ya no estan ``libre`` (estado previo a la seleccion). Devuelve
    una lista vacia si se permite.
    """
    previos = set(no_libres)
    elegidos = set(seleccion)
    ocupados = previos | elegidos
    todos = segmentos(plano)
    solos_por_segmento: list[tuple[int, list[Asiento]]] = []
    for seg in todos:
        k = sum(1 for a in seg if a.id in elegidos)
        if not k:
            continue
        solos = []
        for i, a in enumerate(seg):
            if a.id in ocupados:
                continue
            vecinos = [seg[j] for j in (i - 1, i + 1) if 0 <= j < len(seg)]
            # Un borde cuenta como ocupado; al menos un vecino debe ser de la seleccion.
            rodeado = all(v.id in ocupados for v in vecinos)
            if rodeado and any(v.id in elegidos for v in vecinos):
                solos.append(a)
        if solos:
            solos_por_segmento.append((k, solos))
    if not solos_por_segmento:
        return []
    # Excepcion "no existe otra combinacion" (S-13), con el estado previo a la seleccion.
    tramos = [largo for seg in todos for largo in _tramos_libres(seg, previos)]
    resultado: list[Asiento] = []
    for k, solos in solos_por_segmento:
        if any(largo == k or largo >= k + 2 for largo in tramos):
            resultado.extend(solos)
    return resultado


def tipos_permitidos(tipo_asiento: str, codigos: Sequence[str]) -> list[str]:
    """E07 §6.1: una ``silla_ruedas`` solo admite ``discapacidad``; las demas, todos los tipos."""
    if tipo_asiento == SILLA:
        return [c for c in codigos if c == TIPO_SILLA]
    return list(codigos)
