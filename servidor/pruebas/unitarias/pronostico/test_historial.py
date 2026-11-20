"""Historial sintetico (E09 §15.1, V03 §3.6): determinista y calibrado para P-04."""

import statistics
from datetime import date
from uuid import NAMESPACE_DNS, uuid5

from semilla import historial as h


def _sedes() -> tuple[h.SedeHistorial, ...]:
    def salas(regulares: int, con_3d: int, prime: int | None) -> tuple[h.Sala, ...]:
        s = [h.Sala(n, "regular", 150) for n in range(1, regulares + 1)]
        s.append(h.Sala(con_3d, "3d", 180))
        if prime is not None:
            s.append(h.Sala(prime, "prime", 60))
        return tuple(s)

    datos = (
        ("LOL", "lima", salas(7, 8, 9)),
        ("SMG", "lima", salas(6, 7, 8)),
        ("SUR", "lima", salas(7, 8, None)),
        ("AQP", "provincia", salas(5, 6, None)),
        ("TRU", "provincia", salas(5, 6, None)),
        ("CUS", "provincia", salas(4, 5, None)),
    )
    return tuple(h.SedeHistorial(uuid5(NAMESPACE_DNS, c), c, z, s) for c, z, s in datos)


def test_104_semanas_cada_sala_5_funciones_por_dia_y_determinista() -> None:
    sedes = _sedes()
    uno = h.generar(sedes)
    h.generar.cache_clear()
    otro = h.generar(sedes)
    assert uno == otro  # semilla 42: mismo historial siempre
    assert len(uno.funciones) == 104 * 7 * 42 * 5
    assert len(uno.dulceria) == 104 * 7 * 6 * len(h.PRODUCTOS)
    assert all(0 <= f[12] <= f[11] for f in uno.funciones)  # CHECK de E06 §12
    assert not any(f[9] for f in uno.funciones)  # sin lista de feriados (duda 315)


def test_calibrado_para_p04() -> None:
    """≈ 22 % de lunes a miercoles; sabados cerca del lleno (los numeros, en avance)."""
    funciones = h.generar(_sedes()).funciones
    por_dia: dict[int, list[float]] = {}
    sabado_noche: list[float] = []
    for f in funciones:
        dia_semana = (3 + f[0] % 7) % 7  # el dia 0 es jueves
        ocupacion = f[12] / f[11]
        por_dia.setdefault(dia_semana, []).append(ocupacion)
        if dia_semana == 5 and f[1].hour >= 19:
            sabado_noche.append(ocupacion)
    lunes_a_miercoles = statistics.mean(por_dia[0] + por_dia[1] + por_dia[2])
    assert 0.20 <= lunes_a_miercoles <= 0.24, lunes_a_miercoles
    assert statistics.mean(por_dia[5]) == max(statistics.mean(v) for v in por_dia.values())
    assert sum(1 for x in sabado_noche if x >= 0.9) / len(sabado_noche) > 0.30


def test_precio_fijo_toda_la_semana() -> None:
    """P-04: el historial se vendio al precio base (V03 §3.4)."""
    assert h.precio("lima", "regular") == 1800
    assert h.precio("lima", "3d") == 2200
    assert h.precio("lima", "prime") == 3500
    assert h.precio("provincia", "3d") == 1900


def test_semanas_de_cine_completas() -> None:
    inicio = h.inicio_del_historial(date(2026, 11, 20))  # viernes
    assert inicio.weekday() == 3
    assert inicio == date(2024, 11, 21)  # 104 semanas antes del jueves 19-11-2026
    assert h.inicio_del_historial(date(2026, 11, 25)) == inicio  # miercoles: misma semana
