"""Reglas puras del catalogo: distribucion de asientos, tiempos de una funcion, horario y venta.

Sin base de datos ni reloj implicito: el momento llega por parametro.
"""

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Lima")
TipoSala = Literal["regular", "3d", "prime"]

HORA_MINIMA = time(11, 0)  # requerimientos: funciones entre las 11:00 y las 23:30
HORA_MAXIMA = time(23, 30)
PUBLICACION_DIA = 1  # martes (lunes = 0): S-19
PUBLICACION_HORA = time(10, 0)
JUEVES = 3


@dataclass(frozen=True)
class AsientoPlano:
    fila: str
    numero: int
    columna: int
    tipo: str
    clase_precio: str
    pareja: int | None = None  # numero del asiento pareja, en la misma fila

    @property
    def etiqueta(self) -> str:
        return f"{self.fila}-{self.numero}"


def _columnas(tramos: list[range]) -> list[int]:
    return [c for tramo in tramos for c in tramo]


# V03 §3.2: filas, columnas (los huecos son pasillos) y parejas silla de ruedas ↔ acompanante.
_DISTRIBUCION: dict[str, tuple[str, list[int], str, dict[int, int]]] = {
    "regular": ("ABCDEFGHIJ", _columnas([range(1, 5), range(6, 13), range(14, 18)]), "regular",
                {1: 2, 15: 14}),
    "3d": ("ABCDEFGHIJKL", _columnas([range(1, 5), range(6, 13), range(14, 18)]), "regular",
           {1: 2, 15: 14}),
    "prime": ("ABCDEF", _columnas([range(1, 6), range(7, 12)]), "prime", {1: 2}),
}  # fmt: skip


def distribucion(tipo: str) -> list[AsientoPlano]:
    """La distribucion estandar de una sala de ese tipo (V03 §3.2)."""
    filas, columnas, clase, parejas = _DISTRIBUCION[tipo]
    ultima = filas[-1]
    asientos = []
    for fila in filas:
        for numero, columna in enumerate(columnas, start=1):
            tipo_asiento = "prime" if clase == "prime" else "regular"
            pareja = None
            if fila == ultima and numero in parejas:
                tipo_asiento, pareja = "silla_ruedas", parejas[numero]
            elif fila == ultima and numero in parejas.values():
                tipo_asiento = "acompanante"
                pareja = next(s for s, a in parejas.items() if a == numero)
            asientos.append(AsientoPlano(fila, numero, columna, tipo_asiento, clase, pareja))
    return asientos


def clase_de_sala(tipo_sala: str) -> str:
    """La clase de precio de los asientos de una sala de ese tipo (V03 §3.2)."""
    return "prime" if tipo_sala == "prime" else "regular"


def normalizar_titulo(texto: str) -> str:
    """Minusculas y sin tildes (``titulo_busqueda``, E06 §3; busqueda de E07 §4)."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return " ".join(sin_tildes.lower().split())


@dataclass(frozen=True)
class Tiempos:
    termina_en: datetime
    ocupa_sala_hasta: datetime


def tiempos(
    inicia_en: datetime, duracion_min: int, publicidad_min: int, limpieza_min: int
) -> Tiempos:
    """RN-01: fin = inicio + duracion + publicidad. RN-02: luego la sala se limpia."""
    termina = inicia_en + timedelta(minutes=duracion_min + publicidad_min)
    return Tiempos(termina, termina + timedelta(minutes=limpieza_min))


def horario_valido(inicia_en: datetime) -> bool:
    """Entre las 11:00 y las 23:30, hora de Lima (ambos extremos incluidos)."""
    hora = inicia_en.astimezone(ZONA).timetz().replace(tzinfo=None)
    return HORA_MINIMA <= hora <= HORA_MAXIMA


def inicio_semana_de_cine(dia: date) -> date:
    """El jueves que abre la semana de cine (jueves a miercoles, RN-04) de ese dia."""
    return dia - timedelta(days=(dia.weekday() - JUEVES) % 7)


def venta_desde_por_defecto(inicia_en: datetime) -> datetime:
    """S-19: el martes 10:00 (Lima) anterior a la semana de cine de la funcion."""
    jueves = inicio_semana_de_cine(inicia_en.astimezone(ZONA).date())
    martes = jueves - timedelta(days=JUEVES - PUBLICACION_DIA)
    return datetime.combine(martes, PUBLICACION_HORA, tzinfo=ZONA)


def venta_web_abierta(estado: str, inicia_en: datetime, ahora: datetime) -> bool:
    """E07 §4.1: ``en_venta`` o ``en_preventa`` y antes del inicio."""
    return estado in ("en_venta", "en_preventa") and ahora < inicia_en


def venta_taquilla_abierta(
    estado: str, inicia_en: datetime, ahora: datetime, hasta_min: int
) -> bool:
    """RN-06 (E05 §2.4): taquilla vende en ``en_venta``, ``en_preventa`` y ``en_curso`` hasta
    ``inicia_en + taquilla_venta_hasta_min`` (inclusive)."""
    return estado in ("en_venta", "en_preventa", "en_curso") and ahora <= inicia_en + timedelta(
        minutes=hasta_min
    )
