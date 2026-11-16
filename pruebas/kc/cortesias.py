"""Bloqueos de asientos y cortesias (E07 §12, §13, §14; E09 §16; RN-20; S-25).

`cortesia` (E07 §14) no tiene forma fijada: se supone `{id, estado, cantidad, motivo,
entradas: [entrada], …}`, en la raiz o dentro de `cortesia`. El `202` trae
`{codigo: "REQUIERE_APROBACION", solicitud_aprobacion_id, cortesia_id}` (E07 §14).
"""

from __future__ import annotations

from typing import Any

import httpx

from kc import compras
from kc.apoyo import Apoyo
from kc.http import Usuario, esperar_estado, hasta, items
from kc.simulador import Simulador

SUPERVISOR = {"LOL": "supervisor.lol@prueba.kuntur", "CUS": "supervisor.cus@prueba.kuntur"}
GERENTE1 = "gerente1@prueba.kuntur"
GERENTE2 = "gerente2@prueba.kuntur"
CUPO_PCT = 5  # E02 §10 `cortesia_cupo_pct`
UMBRAL_MASIVA = 20  # E02 §10 `cortesia_umbral_masiva`


def cupo(capacidad: int) -> int:
    """`piso(capacidad × cortesia_cupo_pct / 100)` (E09 §16), en enteros."""
    return capacidad * CUPO_PCT // 100


# --- bloqueos (E07 §12) ------------------------------------------------------------------
def bloquear(ope: Usuario, funcion_id: str, asiento_ids: list[str], motivo: str = "Butaca danada") -> httpx.Response:
    return ope.post(f"/admin/funciones/{funcion_id}/bloqueos", json={"asiento_ids": asiento_ids, "motivo": motivo})


def bloquear_ok(ope: Usuario, funcion_id: str, asiento_ids: list[str], motivo: str = "Butaca danada") -> None:
    r = bloquear(ope, funcion_id, asiento_ids, motivo)
    esperar_estado(r, 200, 201, 204)


def desbloquear(ope: Usuario, funcion_id: str, asiento_ids: list[str]) -> httpx.Response:
    return ope.delete(f"/admin/funciones/{funcion_id}/bloqueos", json={"asiento_ids": asiento_ids})


# --- cortesias (E07 §14) -----------------------------------------------------------------
def cuerpo(
    motivo: str, items_: list[tuple[str, list[str]]], destinatario: str | None = None
) -> dict[str, Any]:
    c: dict[str, Any] = {
        "motivo": motivo,
        "items": [{"funcion_id": f, "asiento_ids": a} for f, a in items_],
    }
    if destinatario:
        c["destinatario_correo"] = destinatario
    return c


def pedir(
    u: Usuario, motivo: str, items_: list[tuple[str, list[str]]], destinatario: str | None = None
) -> httpx.Response:
    return u.post("/admin/cortesias", json=cuerpo(motivo, items_, destinatario))


def _cortesia(c: Any) -> dict[str, Any]:
    return c.get("cortesia", c) if isinstance(c, dict) else c


def emitir_ok(
    u: Usuario, motivo: str, items_: list[tuple[str, list[str]]], destinatario: str | None = None
) -> dict[str, Any]:
    """`201 cortesia` `emitida` con sus `entradas` (no masiva)."""
    c = _cortesia(esperar_estado(pedir(u, motivo, items_, destinatario), 201))
    assert c.get("estado") == "emitida", c
    return c


def solicitar_masiva(
    u: Usuario, motivo: str, items_: list[tuple[str, list[str]]], destinatario: str | None = None
) -> dict[str, Any]:
    """Masiva: `202 REQUIERE_APROBACION` con `solicitud_aprobacion_id` y `cortesia_id`."""
    c = esperar_estado(pedir(u, motivo, items_, destinatario), 202)
    assert c.get("codigo") == "REQUIERE_APROBACION" and c.get("solicitud_aprobacion_id") and c.get("cortesia_id"), c
    return c


def listar(u: Usuario, funcion_id: str) -> list[dict[str, Any]]:
    return [_cortesia(c) for c in items(esperar_estado(u.get("/admin/cortesias", params={"funcion_id": funcion_id}), 200))]


def buscar(u: Usuario, funcion_id: str, cortesia_id: str) -> dict[str, Any] | None:
    return next((c for c in listar(u, funcion_id) if str(c.get("id")) == str(cortesia_id)), None)


# --- aprobaciones (E07 §13) --------------------------------------------------------------
def aprobaciones(u: Usuario, estado: str | None = None) -> httpx.Response:
    return u.get("/admin/aprobaciones", params={"estado": estado} if estado else None)


def aprobar(u: Usuario, solicitud_id: str, comentario: str | None = None) -> httpx.Response:
    return u.post(f"/admin/aprobaciones/{solicitud_id}/aprobacion", json={"comentario": comentario} if comentario else {})


def rechazar(u: Usuario, solicitud_id: str, comentario: str = "No corresponde a esta campana") -> httpx.Response:
    return u.post(f"/admin/aprobaciones/{solicitud_id}/rechazo", json={"comentario": comentario})


# --- comprobante gratuito (AV-04, CA-RNF-LEG-02-2) ---------------------------------------
def documentos_gratuitos(sim: Simulador) -> list[dict[str, Any]]:
    return [d for d in sim.documentos() if _doc(d).get("es_gratuita") is True]


def _doc(d: dict[str, Any]) -> dict[str, Any]:
    """`GET /control/documentos` no fija si cada elemento es el documento de E08 §5.5
    o lo envuelve (`documento`, `cuerpo`); se aceptan las tres formas."""
    for clave in ("documento", "cuerpo", "payload"):
        if isinstance(d.get(clave), dict):
            return d[clave]
    return d


def esperar_documento_gratuito(apoyo: Apoyo, sim: Simulador, antes: int, maximo_s: float = 30) -> dict[str, Any]:
    """Un documento gratuito nuevo en el proveedor simulado (V03 §6: 30 s)."""

    def nuevo() -> dict[str, Any] | None:
        compras.forzar(apoyo, "despachar_outbox")
        compras.forzar(apoyo, "emitir_comprobantes")
        docs = documentos_gratuitos(sim)
        return _doc(docs[-1]) if len(docs) > antes else None

    return hasta(nuevo, maximo_s, cada_s=1, mensaje="comprobante gratuito en el proveedor simulado")
