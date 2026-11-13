"""Sugerencia de asientos (E09 §14) sobre las salas de V03 §3.2, sin base de datos."""

import dataclasses
from collections.abc import Iterable
from typing import Any
from uuid import UUID

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kuntur.inventario import dominio, servicio, sugerencia
from kuntur.plataforma.errores import ErrorDeNegocio
from pruebas.unitarias.inventario import test_servicio as ts
from pruebas.unitarias.inventario.test_dominio import PLANO, SALA, _sala

PRECIO = {"regular": 1800, "prime": 3000}


def _ids(etiquetas: Iterable[str]) -> list[UUID]:
    return [SALA[e].id for e in etiquetas]


def _etiquetas(ids: Iterable[UUID]) -> list[str]:
    por_id = {a.id: a.etiqueta for a in PLANO}
    return [por_id[i] for i in ids]


def _sugerir(
    n: int,
    preferencia: sugerencia.Preferencia = "centro",
    ocupadas: Iterable[str] = (),
    presupuesto: int | None = None,
    precio_de: dict[str, int | None] | None = None,
) -> sugerencia.Sugerencia:
    return sugerencia.sugerir(
        PLANO, set(_ids(ocupadas)), n, preferencia, precio_de or PRECIO, presupuesto
    )


def _filas(*filas: str) -> list[str]:
    return [a.etiqueta for a in PLANO if a.fila in filas]


def test_sala_vacia_4_al_centro() -> None:
    # Fila ideal: redondear(0,65 × 9) = 6 → G. En el segmento central (5–11) solo 5–8 y 8–11 no
    # dejan a nadie solo; empatan y gana la menor columna.
    s = _sugerir(4)
    assert s.motivo is None
    assert _etiquetas(s.asiento_ids) == ["G-5", "G-6", "G-7", "G-8"]
    assert s.total_adulto_centimos == 4 * 1800


def test_pasillo_toca_un_borde_de_segmento() -> None:
    for n in (1, 2, 3, 4):
        s = _sugerir(n, "pasillo")
        elegidos = [SALA[e] for e in _etiquetas(s.asiento_ids)]
        seg = next(x for x in dominio.segmentos(PLANO) if elegidos[0] in x)
        assert elegidos[0] == seg[0] or elegidos[-1] == seg[-1], (n, elegidos)
        assert {a.fila for a in elegidos} == {"G"}


def test_nunca_deja_aislado_ni_toca_ocupados() -> None:
    ocupadas = ["F-7", "G-5", "H-9", "G-12", "F-1"]
    for n in range(1, 8):
        for pref in ("centro", "pasillo"):
            s = _sugerir(n, pref, ocupadas)
            assert s.motivo is None and len(s.asiento_ids) == n
            assert not set(_etiquetas(s.asiento_ids)) & set(ocupadas)
            _sin_aislados(ocupadas, s.asiento_ids)


def _sin_aislados(ocupadas: list[str], elegidos: list[UUID]) -> None:
    # Con un tramo libre de cualquier largo en la sala, la excepcion de S-13 nunca aplica: lo
    # que devuelve ``aislados`` es exactamente lo que se deja solo.
    assert dominio.aislados(PLANO, _ids(ocupadas), elegidos) == []


def test_nunca_silla_de_ruedas_ni_acompanante() -> None:
    ocupadas = _filas(*"ABCDEFGHI")
    for n in (1, 2, 3, 4):
        s = _sugerir(n, "pasillo", ocupadas)
        assert all(SALA[e].tipo in ("regular", "prime") for e in _etiquetas(s.asiento_ids))
    # J-5/J-6 toca el pasillo y es mas central que J-3/J-4; nunca J-1/J-2 ni J-14/J-15.
    assert _etiquetas(_sugerir(2, "pasillo", ocupadas).asiento_ids) == ["J-5", "J-6"]
    # Con solo la fila J libre a la izquierda: J-3/J-4 (pegado a la pareja libre, no la deja sola).
    resto = [e for e in _filas("J") if SALA[e].numero >= 5]
    assert _etiquetas(_sugerir(2, "pasillo", [*ocupadas, *resto]).asiento_ids) == ["J-3", "J-4"]


def test_sin_bloque() -> None:
    s = _sugerir(2, ocupadas=_filas(*"ABCDEFGHIJ"))
    assert (s.asiento_ids, s.motivo, s.total_adulto_centimos) == ([], "SIN_BLOQUE", None)


def test_partido_en_filas_contiguas() -> None:
    # Solo F-5..F-9 y G-5..G-9 libres: no caben 6 seguidos. 3 + 3 en F y G; en cada fila 7–9 es
    # la ventana mas central que no deja a nadie solo (6–8 dejaria solo al 5).
    libres = {f"{f}-{k}" for f in "FG" for k in range(5, 10)}
    ocupadas = [e for e in _filas(*"ABCDEFGHIJ") if e not in libres]
    s = _sugerir(6, ocupadas=ocupadas)
    assert s.motivo is None
    assert _etiquetas(s.asiento_ids) == ["F-7", "F-8", "F-9", "G-7", "G-8", "G-9"]
    _sin_aislados(ocupadas, s.asiento_ids)
    # Uno suelto entre ocupados no deja a nadie solo; con 2 no hay bloque (uno no se parte en 1+1
    # si las filas no son contiguas).
    solo = [e for e in _filas(*"ABCDEFGHIJ") if e not in ("E-6", "H-6")]
    assert _etiquetas(_sugerir(1, ocupadas=solo).asiento_ids) == ["H-6"]  # H, mas cerca de G
    assert _sugerir(2, ocupadas=solo).motivo == "SIN_BLOQUE"


def test_par_sin_columnas_solapadas_no_vale() -> None:
    libres = {"F-1", "F-2", "G-14", "G-15"}
    ocupadas = [e for e in _filas(*"ABCDEFGHIJ") if e not in libres]
    assert _sugerir(4, ocupadas=ocupadas).motivo == "SIN_BLOQUE"


def test_presupuesto() -> None:
    assert _sugerir(2, presupuesto=3599).motivo == "PRESUPUESTO_INSUFICIENTE"
    s = _sugerir(2, presupuesto=3600)
    assert s.motivo is None and s.total_adulto_centimos == 3600


def test_presupuesto_con_clases_mezcladas() -> None:
    # Solo quedan asientos de la clase cara: la barata no alcanza a armar el bloque.
    mezcla = {"regular": 1000, "prime": 3000}
    plano = [
        dataclasses.replace(a, clase_precio="prime" if a.fila == "A" else "regular") for a in PLANO
    ]
    ocupadas = set(_ids(e for e in _filas(*"BCDEFGHIJ")))
    s = sugerencia.sugerir(plano, ocupadas, 2, "centro", mezcla, 5000)
    assert s.motivo == "PRESUPUESTO_INSUFICIENTE"
    s = sugerencia.sugerir(plano, ocupadas, 2, "centro", mezcla, 6000)
    assert s.motivo is None and s.total_adulto_centimos == 6000
    # Partido en dos filas: la combinacion que pasa del presupuesto se descarta.
    libres = {"A-5", "A-6", "B-5", "B-6"}
    ocupadas = set(_ids(e for e in _filas(*"ABCDEFGHIJ") if e not in libres))
    assert sugerencia.sugerir(plano, ocupadas, 4, "centro", mezcla, 7999).motivo == (
        "PRESUPUESTO_INSUFICIENTE"
    )
    s = sugerencia.sugerir(plano, ocupadas, 4, "centro", mezcla, 8000)
    assert s.motivo is None and s.total_adulto_centimos == 2 * 3000 + 2 * 1000


def test_sin_precio_no_se_sugiere() -> None:
    assert _sugerir(2, precio_de={"regular": None}).motivo == "SIN_BLOQUE"
    assert sugerencia.sugerir([], set(), 2, "centro", PRECIO).motivo == "SIN_BLOQUE"


def test_sala_prime() -> None:
    sala = list(_sala("prime").values())
    s = sugerencia.sugerir(sala, set(), 2, "centro", PRECIO)
    assert s.motivo is None and s.total_adulto_centimos == 6000


@settings(max_examples=150, deadline=None)
@given(
    ocupadas=st.sets(st.sampled_from(sorted(SALA)), max_size=120),
    n=st.integers(1, 8),
    preferencia=st.sampled_from(["centro", "pasillo"]),
)
def test_propiedades(ocupadas: set[str], n: int, preferencia: Any) -> None:
    s = _sugerir(n, preferencia, ocupadas)
    if s.motivo is not None:
        assert s.asiento_ids == []
        return
    elegidos = [SALA[e] for e in _etiquetas(s.asiento_ids)]
    assert len(elegidos) == n and not {a.etiqueta for a in elegidos} & ocupadas
    assert all(a.tipo in ("regular", "prime") for a in elegidos)
    segs = dominio.segmentos(PLANO)
    no_libres = set(_ids(ocupadas)) | set(s.asiento_ids)
    filas = sorted({a.fila for a in elegidos})
    assert len(filas) in (1, 2)
    for fila in filas:
        bloque = [a for a in elegidos if a.fila == fila]
        seg = next(x for x in segs if bloque[0] in x)
        i = seg.index(bloque[0])
        assert seg[i : i + len(bloque)] == bloque  # contiguos y en un solo segmento
        assert not sugerencia.deja_aislado(seg, set(_ids(ocupadas)), i, i + len(bloque))
        for k, a in enumerate(seg):  # E09 §3.1 sin excepcion; el borde cuenta como ocupado
            if a.id in no_libres:
                continue
            lados = [seg[j] for j in (k - 1, k + 1) if 0 <= j < len(seg)]
            rodeado = all(v.id in no_libres for v in lados)
            assert not (rodeado and any(v in bloque for v in lados)), a.etiqueta


# --- servicio ---------------------------------------------------------------------------


async def test_servicio(mem: ts.Memoria) -> None:
    r = await servicio.sugerir(SESION, ts.FUNCION, 4, "centro", None, ts.AHORA)
    assert r["motivo"] is None and r["total_adulto"] == "72.00"
    assert _etiquetas(UUID(i) for i in r["asiento_ids"]) == ["G-5", "G-6", "G-7", "G-8"]
    # No aparta: pedir dos veces da lo mismo y el estado no cambia.
    otra = await servicio.sugerir(SESION, ts.FUNCION, 4, "centro", None, ts.AHORA)
    assert otra == r and all(e.estado == "libre" for e in mem.estados.values())
    sin = await servicio.sugerir(SESION, ts.FUNCION, 2, "centro", 100, ts.AHORA)
    assert sin == {"asiento_ids": [], "motivo": "PRESUPUESTO_INSUFICIENTE"}
    for n in (0, 11):
        with pytest.raises(ErrorDeNegocio) as e:
            await servicio.sugerir(SESION, ts.FUNCION, n, "centro", None, ts.AHORA)
        assert e.value.codigo == "LIMITE_ASIENTOS"
    # Un asiento sin fila en asiento_funcion no se sugiere.
    del mem.estados[SALA["G-5"].id]
    r = await servicio.sugerir(SESION, ts.FUNCION, 2, "centro", None, ts.AHORA)
    assert "G-5" not in _etiquetas(UUID(i) for i in r["asiento_ids"])


mem = ts.mem
SESION: Any = ts.Sesion()
