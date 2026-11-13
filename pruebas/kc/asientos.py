"""Mapa, pases y apartados (E07 §4.2, §6; E09 §3-4)."""

from __future__ import annotations

from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.http import Usuario, esperar_estado

SEGMENTOS_REGULAR = [(1, 4), (5, 11), (12, 15)]  # V03 §3.2: numeros de asiento por segmento
FILAS_REGULAR = "ABCDEFGHIJ"


def ambito(funcion_id: str) -> str:
    detalle = esperar_estado(Usuario().get(f"/funciones/{funcion_id}"), 200)
    return str(detalle.get("ambito_fila") or "general")


def con_pase(apoyo: Apoyo, funcion_id: str, cantidad: int = 1, prefijo: str = "ap") -> list[Usuario]:
    """Clientes nuevos con pase directo para el ambito de la funcion (V03 §2 `pases`)."""
    import uuid

    correos = [f"{prefijo}-{uuid.uuid4().hex[:10]}@prueba.kuntur" for _ in range(cantidad)]
    usuarios = apoyo.sesiones(correos=correos)
    apoyo.pases(ambito(funcion_id), [str(u.datos["cuenta_id"]) for u in usuarios])
    return usuarios


def mapa(u: Usuario, funcion_id: str) -> dict[str, Any]:
    return esperar_estado(u.get(f"/funciones/{funcion_id}/mapa"), 200)


def por_etiqueta(m: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {a["etiqueta"]: a for a in m["asientos"]}


def estados(u: Usuario, funcion_id: str, etiquetas: list[str]) -> dict[str, str]:
    p = por_etiqueta(mapa(u, funcion_id))
    return {e: p[e]["estado"] for e in etiquetas}


def ids(fn: dict[str, Any], etiquetas: list[str]) -> list[str]:
    """Ids desde la respuesta de `POST /api/prueba/funciones` o desde un mapa."""
    tabla = fn.get("por_etiqueta") or por_etiqueta(fn)
    return [str(tabla[e]["id"]) for e in etiquetas]


def apartar(u: Usuario, funcion_id: str, asiento_ids: list[str]) -> httpx.Response:
    return u.post("/apartados", json={"funcion_id": funcion_id, "asiento_ids": asiento_ids})


def apartar_ok(u: Usuario, funcion_id: str, asiento_ids: list[str]) -> dict[str, Any]:
    cuerpo = esperar_estado(apartar(u, funcion_id, asiento_ids), 201)
    return cuerpo.get("apartado", cuerpo)


def etiquetas_segmento(fila: str, segmento: int) -> list[str]:
    desde, hasta = SEGMENTOS_REGULAR[segmento]
    return [f"{fila}-{n}" for n in range(desde, hasta + 1)]


def ocupar_filas(apoyo: Apoyo, fn: dict[str, Any], filas: str) -> list[dict[str, Any]]:
    """Aparta filas completas de una sala regular con clientes distintos.
    Se apartan segmentos enteros (4 + 4 con un cliente, 7 con otro), asi
    ninguna seleccion deja un asiento aislado (RN-11) ni pasa de 10 (RN-10)."""
    fid = str(fn["funcion_id"])
    usuarios = con_pase(apoyo, fid, 2 * len(filas), prefijo="relleno")
    hechos = []
    for i, fila in enumerate(filas):
        laterales = etiquetas_segmento(fila, 0) + etiquetas_segmento(fila, 2)
        centro = etiquetas_segmento(fila, 1)
        hechos.append(apartar_ok(usuarios[2 * i], fid, ids(fn, laterales)))
        hechos.append(apartar_ok(usuarios[2 * i + 1], fid, ids(fn, centro)))
    return hechos
