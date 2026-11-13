"""Reglas de seleccion de asientos (E09 §3; RN-11, S-13, S-14) sobre la sala regular de V03 §3.2."""

from uuid import UUID, uuid5

from kuntur.catalogo.dominio import distribucion
from kuntur.inventario import dominio

RAIZ = UUID("00000000-0000-0000-0000-000000000000")


def _sala(tipo: str = "regular") -> dict[str, dominio.Asiento]:
    planos = distribucion(tipo)
    ids = {(a.fila, a.numero): uuid5(RAIZ, a.etiqueta) for a in planos}
    return {
        a.etiqueta: dominio.Asiento(
            ids[(a.fila, a.numero)],
            a.fila,
            a.numero,
            a.etiqueta,
            a.tipo,
            a.clase_precio,
            a.columna,
            None if a.pareja is None else ids[(a.fila, a.pareja)],
        )
        for a in planos
    }


SALA = _sala()
PLANO = list(SALA.values())


def _ids(*etiquetas: str) -> list[UUID]:
    return [SALA[e].id for e in etiquetas]


def _aislados(ocupadas: list[str], elegidas: list[str]) -> list[str]:
    return sorted(a.etiqueta for a in dominio.aislados(PLANO, _ids(*ocupadas), _ids(*elegidas)))


def test_segmentos_de_la_sala_regular() -> None:
    fila_a = [s for s in dominio.segmentos(PLANO) if s[0].fila == "A"]
    assert [[a.numero for a in s] for s in fila_a] == [
        [1, 2, 3, 4],
        [5, 6, 7, 8, 9, 10, 11],
        [12, 13, 14, 15],
    ]


def test_restringidos() -> None:
    por_id = {a.id: a for a in PLANO}
    assert dominio.restringidos(_ids("J-2"), por_id) == _ids("J-2")
    assert dominio.restringidos(_ids("J-14", "J-13"), por_id) == _ids("J-14")
    assert dominio.restringidos(_ids("J-1", "J-2"), por_id) == []
    assert dominio.restringidos(_ids("J-1"), por_id) == []  # la silla sola si se puede


def test_rn_11_un_asiento_solo() -> None:
    assert _aislados(["F-8"], ["F-5", "F-6"]) == ["F-7"]
    assert _aislados(["F-8"], ["F-6", "F-7"]) == ["F-5"]
    assert _aislados(["F-8"], ["F-5", "F-6", "F-7"]) == []
    # Un borde de segmento cuenta como ocupado (E09 §3.1).
    assert _aislados([], ["E-1", "E-2", "E-3"]) == ["E-4"]
    assert _aislados([], ["B-4"]) == []
    assert _aislados([], ["G-5"]) == []
    # El vecino que lo deja solo debe ser de la seleccion.
    assert _aislados(["C-1", "C-3"], ["C-8"]) == []


def test_s_13_sin_otra_combinacion_se_permite() -> None:
    todas = [a.etiqueta for a in PLANO]
    libres = {"A-2", "A-3", "A-4"}
    ocupadas = [e for e in todas if e not in libres]
    # Solo hay un tramo libre de 3: apartar 2 deja uno solo, pero no hay tramo de 2 ni de 4+.
    assert _aislados(ocupadas, ["A-2", "A-3"]) == []
    # Con un tramo de 2 en otra fila, ya hay alternativa.
    otra = [e for e in ocupadas if e not in ("B-2", "B-3")]
    assert _aislados(otra, ["A-2", "A-3"]) == ["A-4"]


def test_tipos_permitidos() -> None:
    codigos = ["adulto", "nino", "discapacidad"]
    assert dominio.tipos_permitidos("silla_ruedas", codigos) == ["discapacidad"]
    assert dominio.tipos_permitidos("acompanante", codigos) == codigos
    assert dominio.tipos_permitidos("regular", codigos) == codigos
