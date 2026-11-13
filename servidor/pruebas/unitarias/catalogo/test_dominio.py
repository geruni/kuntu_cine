"""Reglas puras del catalogo y alias de la semilla (V03 §3.2, §3.6; RN-01, RN-02, RN-04, S-19)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from kuntur.catalogo import dominio
from semilla import catalogo as semilla

LIMA = dominio.ZONA


@pytest.mark.parametrize(
    ("tipo", "total", "filas"), [("regular", 150, 10), ("3d", 180, 12), ("prime", 60, 6)]
)
def test_distribucion_estandar(tipo: str, total: int, filas: int) -> None:
    asientos = dominio.distribucion(tipo)
    assert len(asientos) == total
    assert len({a.fila for a in asientos}) == filas
    assert len({(a.fila, a.numero) for a in asientos}) == total
    assert len({(a.fila, a.columna) for a in asientos}) == total


def test_pasillos_y_parejas_de_la_sala_regular() -> None:
    asientos = {a.etiqueta: a for a in dominio.distribucion("regular")}
    assert [asientos[f"A-{n}"].columna for n in (4, 5, 11, 12)] == [4, 6, 12, 14]
    assert (asientos["J-1"].tipo, asientos["J-1"].pareja) == ("silla_ruedas", 2)
    assert (asientos["J-2"].tipo, asientos["J-2"].pareja) == ("acompanante", 1)
    assert (asientos["J-15"].tipo, asientos["J-15"].pareja) == ("silla_ruedas", 14)
    assert (asientos["J-14"].tipo, asientos["J-14"].pareja) == ("acompanante", 15)
    assert asientos["I-1"].tipo == "regular"


def test_parejas_en_3d_y_prime() -> None:
    tres_d = {a.etiqueta: a for a in dominio.distribucion("3d")}
    assert tres_d["L-1"].tipo == "silla_ruedas" and tres_d["J-1"].tipo == "regular"
    prime = {a.etiqueta: a for a in dominio.distribucion("prime")}
    assert {a.clase_precio for a in prime.values()} == {"prime"}
    assert (prime["F-1"].tipo, prime["F-2"].tipo) == ("silla_ruedas", "acompanante")
    assert prime["A-3"].tipo == "prime"
    assert prime["A-6"].columna == 7


def test_tiempos_rn01_rn02() -> None:
    inicio = datetime(2030, 1, 3, 20, 0, tzinfo=UTC)
    t = dominio.tiempos(inicio, 124, 15, 20)
    assert t.termina_en == inicio + timedelta(minutes=139)
    assert t.ocupa_sala_hasta == inicio + timedelta(minutes=159)


@pytest.mark.parametrize(
    ("hora", "vale"),
    [(time(10, 59), False), (time(11, 0), True), (time(23, 30), True), (time(23, 31), False)],
)
def test_horario_de_11_a_23_30_en_lima(hora: time, vale: bool) -> None:
    assert dominio.horario_valido(datetime.combine(date(2030, 1, 3), hora, tzinfo=LIMA)) is vale


@pytest.mark.parametrize(
    ("dia", "martes"),
    [
        (date(2026, 11, 19), date(2026, 11, 17)),  # jueves: abre su semana
        (date(2026, 11, 25), date(2026, 11, 17)),  # miercoles: misma semana
        (date(2026, 11, 26), date(2026, 11, 24)),  # jueves siguiente
        (date(2026, 11, 23), date(2026, 11, 17)),  # lunes
    ],
)
def test_venta_desde_por_defecto_s19(dia: date, martes: date) -> None:
    inicio = datetime.combine(dia, time(20), tzinfo=LIMA)
    assert dominio.venta_desde_por_defecto(inicio) == datetime.combine(
        martes, time(10), tzinfo=LIMA
    )


def test_titulo_de_busqueda() -> None:
    assert dominio.normalizar_titulo("  El ÚLTIMO   quípu ") == "el ultimo quipu"


def test_venta_web_abierta() -> None:
    ahora = datetime(2030, 1, 3, tzinfo=UTC)
    despues = ahora + timedelta(hours=1)
    assert dominio.venta_web_abierta("en_venta", despues, ahora)
    assert dominio.venta_web_abierta("en_preventa", despues, ahora)
    assert not dominio.venta_web_abierta("en_venta", ahora, ahora)
    assert not dominio.venta_web_abierta("programada", despues, ahora)


@pytest.mark.parametrize("dias", range(7))
def test_dia_d_es_jueves_o_viernes_a_dos_dias_o_mas(dias: int) -> None:
    ahora = datetime(2026, 11, 13, 15, 0, tzinfo=LIMA) + timedelta(days=dias)
    d = semilla.dia_d(ahora)
    assert d.weekday() in (3, 4)
    assert 2 <= (d - ahora.date()).days <= 8


def test_alias_de_la_semilla() -> None:
    ahora = datetime(2026, 11, 13, 15, 7, 31, 123456, tzinfo=LIMA)  # viernes
    alias = {a.alias: a for a in semilla.funciones_alias(ahora)}
    assert len(alias) == 15
    normal = alias["fn_normal"]
    assert (normal.sede, normal.sala, normal.pelicula) == ("LOL", 1, "andes")
    assert normal.inicia_en == datetime(2026, 11, 19, 17, 0, tzinfo=LIMA)  # jueves siguiente
    assert alias["fn_lunes"].inicia_en.astimezone(LIMA).weekday() == 0
    assert alias["fn_sabado_noche"].inicia_en.astimezone(LIMA).time() == time(20)
    assert alias["fn_pronto"].inicia_en == datetime(2026, 11, 13, 16, 37, tzinfo=LIMA)
    assert alias["fn_empezada"].estado == "en_curso"
    assert alias["fn_programada"].estado == "programada"
    # Se recalculan igual a partir del mismo momento (GET /semilla).
    assert semilla.funciones_alias(ahora) == list(alias.values())
