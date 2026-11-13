"""Fase 2, T-019: sugerencia de asientos (E09 §14). Criterios CA-RF-CLI-04-1 y 2.

Las propiedades se verifican con la definicion de E09 §3.1 (segmento,
asiento aislado), no con la heuristica exacta, que puede afinarse.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids, mapa, ocupar_filas
from kc.http import Usuario, esperar_estado

pytestmark = pytest.mark.fase2

TIPOS_SUGERIBLES = {"regular", "prime"}


def _sugerir(u: Usuario, fid: str, cantidad: int, preferencia: str, presupuesto: str | None = None) -> dict[str, Any]:
    cuerpo: dict[str, Any] = {"cantidad": cantidad, "preferencia": preferencia}
    if presupuesto is not None:
        cuerpo["presupuesto"] = presupuesto
    return esperar_estado(u.post(f"/funciones/{fid}/sugerencias", json=cuerpo), 200)


def _segmentos(m: dict[str, Any]) -> dict[str, list[list[dict[str, Any]]]]:
    """Fila → segmentos (listas de asientos con `columna` consecutiva)."""
    por_fila: dict[str, list[dict[str, Any]]] = {}
    for a in m["asientos"]:
        por_fila.setdefault(a["fila"], []).append(a)
    resultado = {}
    for fila, asientos in por_fila.items():
        asientos.sort(key=lambda a: a["columna"])
        segs: list[list[dict[str, Any]]] = [[asientos[0]]]
        for a in asientos[1:]:
            if a["columna"] == segs[-1][-1]["columna"] + 1:
                segs[-1].append(a)
            else:
                segs.append([a])
        resultado[fila] = segs
    return resultado


def _verificar_bloque(m: dict[str, Any], elegidos: list[str]) -> list[list[dict[str, Any]]]:
    """Comprueba E09 §14 y devuelve los bloques (1, o 2 en filas contiguas)."""
    por_id = {str(a["id"]): a for a in m["asientos"]}
    seleccion = [por_id[i] for i in elegidos]
    for a in seleccion:
        assert a["estado"] == "libre", f"sugirio {a['etiqueta']} que esta {a['estado']}"
        assert a["tipo"] in TIPOS_SUGERIBLES, f"sugirio {a['etiqueta']} de tipo {a['tipo']}"

    segs = _segmentos(m)
    bloques: list[list[dict[str, Any]]] = []
    for fila in sorted({a["fila"] for a in seleccion}):
        de_fila = sorted((a for a in seleccion if a["fila"] == fila), key=lambda a: a["columna"])
        seg = next(s for s in segs[fila] if de_fila[0] in s)
        assert all(a in seg for a in de_fila), f"{[a['etiqueta'] for a in de_fila]} cruza un pasillo"
        cols = [a["columna"] for a in de_fila]
        assert cols == list(range(cols[0], cols[0] + len(cols))), f"no contiguos: {[a['etiqueta'] for a in de_fila]}"
        # Ningun asiento libre del segmento queda aislado (E09 §3.1, sin excepcion).
        ocupado = {str(a["id"]) for a in seg if a["estado"] != "libre"} | {str(a["id"]) for a in de_fila}
        for i, a in enumerate(seg):
            if str(a["id"]) in ocupado:
                continue
            izq = seg[i - 1] if i > 0 else None
            der = seg[i + 1] if i + 1 < len(seg) else None
            lados = [v is None or str(v["id"]) in ocupado for v in (izq, der)]
            toca = any(v is not None and v in de_fila for v in (izq, der))
            assert not (all(lados) and toca), f"la sugerencia deja aislado {a['etiqueta']}"
        bloques.append(de_fila)
    assert len(bloques) in (1, 2), f"bloques en {len(bloques)} filas"
    if len(bloques) == 2:
        n = len(seleccion)
        assert sorted(len(b) for b in bloques) == sorted([(n + 1) // 2, n // 2]), bloques
        filas = [b[0]["fila"] for b in bloques]
        orden = sorted(segs)  # A, B, C…
        assert abs(orden.index(filas[0]) - orden.index(filas[1])) == 1, f"filas no contiguas: {filas}"
    return bloques


def _es_borde(m: dict[str, Any], asiento: dict[str, Any]) -> bool:
    for seg in _segmentos(m)[asiento["fila"]]:
        if asiento["id"] in (a["id"] for a in seg):
            return asiento["id"] in (seg[0]["id"], seg[-1]["id"])
    return False


def test_CA_RF_CLI_04_1_sala_vacia_4_al_centro(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    m = mapa(u, fid)
    s = _sugerir(u, fid, 4, "centro")
    assert s["motivo"] is None, s
    assert len(s["asiento_ids"]) == 4, s
    (bloque,) = _verificar_bloque(m, [str(i) for i in s["asiento_ids"]])
    fila = bloque[0]["fila"]
    assert fila in "FGH", f"fila {fila}, se esperaba entre F y H"
    numeros = [a["numero"] for a in bloque]
    assert all(5 <= n <= 11 for n in numeros), f"no es el segmento central: {numeros}"  # V03 §3.2
    adulto = Decimal(m["precios"]["regular"]["adulto"])
    assert Decimal(s["total_adulto"]) == 4 * adulto, (s["total_adulto"], adulto)

    apartar_ok(u, fid, [str(i) for i in s["asiento_ids"]])


def test_CA_RF_CLI_04_2_pasillo_un_extremo_es_borde_de_segmento(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    m = mapa(u, fid)
    for n in (2, 3, 4):
        s = _sugerir(u, fid, n, "pasillo")
        assert s["motivo"] is None and len(s["asiento_ids"]) == n, s
        (bloque,) = _verificar_bloque(m, [str(i) for i in s["asiento_ids"]])
        assert _es_borde(m, bloque[0]) or _es_borde(m, bloque[-1]), (
            f"{[a['etiqueta'] for a in bloque]} no toca el pasillo"
        )


def test_CA_RF_CLI_04_2_presupuesto_insuficiente(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    s = _sugerir(u, fid, 2, "centro", presupuesto="1.00")  # menor que cualquier precio posible
    assert s["motivo"] == "PRESUPUESTO_INSUFICIENTE", s
    assert s["asiento_ids"] == [], s


def test_CA_RF_CLI_04_2_nunca_ocupados_ni_aislantes_en_sala_con_huecos(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    # Asientos sueltos tomados por otros (ninguno deja a otro aislado).
    for etiqueta in ("F-7", "G-5", "H-9", "G-12", "F-1"):
        (otro,) = con_pase(base, fid, prefijo="hueco")
        apartar_ok(otro, fid, ids(fn, [etiqueta]))
    (u,) = con_pase(base, fid)
    m = mapa(u, fid)
    for n in range(1, 7):
        for pref in ("centro", "pasillo"):
            s = _sugerir(u, fid, n, pref)
            assert s["motivo"] is None, (n, pref, s)
            assert len(s["asiento_ids"]) == n, (n, pref, s)
            _verificar_bloque(m, [str(i) for i in s["asiento_ids"]])


def test_CA_RF_CLI_04_2_nunca_silla_de_ruedas_ni_acompanante(base: Apoyo) -> None:
    """Solo queda libre la fila J, la que tiene J-1/J-2 y J-14/J-15 (V03 §3.2)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    ocupar_filas(base, fn, "ABCDEFGHI")
    (u,) = con_pase(base, fid)
    m = mapa(u, fid)
    for n in (2, 3, 4):
        for pref in ("centro", "pasillo"):
            s = _sugerir(u, fid, n, pref)
            if s["motivo"] is not None:
                assert s["motivo"] == "SIN_BLOQUE" and s["asiento_ids"] == [], s
                continue
            _verificar_bloque(m, [str(i) for i in s["asiento_ids"]])


def test_CA_RF_CLI_04_2_sin_bloque_posible(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    ocupar_filas(base, fn, "ABCDEFGHIJ")
    (u,) = con_pase(base, fid)
    s = _sugerir(u, fid, 2, "centro")
    assert s["motivo"] == "SIN_BLOQUE" and s["asiento_ids"] == [], s
