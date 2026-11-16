"""Cancelacion y reprogramacion de funciones (E07 §6, §12; E09 §8; RN-29).

`opcion` (E07 §6, `GET /yo/opciones-cancelacion`) no tiene forma fijada en E07: se
supone que trae al menos las columnas de `opcion_cancelacion` (E06 §7):
`{id, compra_id, funcion_id, funcion_sugerida_id, estado, monto, vence_en, …}`.
"""

from __future__ import annotations

from typing import Any

import httpx

from kc import compras
from kc.apoyo import Apoyo
from kc.http import Usuario, esperar_estado, hasta, items

OPERACIONES = {"LOL": "operaciones.lol@prueba.kuntur", "CUS": "operaciones.cus@prueba.kuntur"}
PLAZO_ELECCION_H = 48  # E02 §10 `cancelacion_plazo_eleccion_h`
TIPOS_NOTIF_CANCELADA = {"funcion_cancelada", "funcion.cancelada"}  # plantilla o evento (duda 30)


def operaciones(apoyo: Apoyo, sede: str = "LOL") -> Usuario:
    return apoyo.personal(OPERACIONES[sede])


# --- operaciones (E07 §12) ---------------------------------------------------------------
def cancelar(ope: Usuario, funcion_id: str, motivo: str = "Falla del proyector de la sala") -> httpx.Response:
    return ope.post(f"/admin/funciones/{funcion_id}/cancelacion", json={"motivo": motivo})


def cancelar_ok(ope: Usuario, funcion_id: str, motivo: str = "Falla del proyector de la sala") -> dict[str, Any]:
    """`202 {funcion_id, estado: "cancelada", compras_afectadas}` (E07 §12)."""
    cuerpo = esperar_estado(cancelar(ope, funcion_id, motivo), 202)
    assert cuerpo.get("estado") == "cancelada" and str(cuerpo.get("funcion_id")) == str(funcion_id), cuerpo
    return cuerpo


def reprogramar(
    ope: Usuario, funcion_id: str, inicia_en: str, sala_id: str | None = None, motivo: str = "Cambio de horario"
) -> httpx.Response:
    cuerpo: dict[str, Any] = {"inicia_en": inicia_en, "motivo": motivo}
    if sala_id:
        cuerpo["sala_id"] = sala_id
    return ope.post(f"/admin/funciones/{funcion_id}/reprogramacion", json=cuerpo)


def reprogramar_ok(ope: Usuario, funcion_id: str, inicia_en: str, sala_id: str | None = None) -> dict[str, Any]:
    cuerpo = esperar_estado(reprogramar(ope, funcion_id, inicia_en, sala_id), 201)
    return cuerpo.get("funcion", cuerpo)


def procesar(apoyo: Apoyo) -> None:
    """Los suscriptores de `funcion.cancelada` corren en segundo plano (E07 §12): se
    fuerza el despacho del outbox para no esperar el ciclo del `worker`."""
    compras.forzar(apoyo, "despachar_outbox")


# --- comprador (E07 §6) ------------------------------------------------------------------
def opciones(u: Usuario) -> list[dict[str, Any]]:
    return items(esperar_estado(u.get("/yo/opciones-cancelacion"), 200))


def opcion_de(u: Usuario, compra_id: str) -> dict[str, Any] | None:
    return next((o for o in opciones(u) if str(o.get("compra_id")) == str(compra_id)), None)


def esperar_opcion(apoyo: Apoyo, u: Usuario, compra_id: str, maximo_s: float = 30) -> dict[str, Any]:
    """CA-RF-OPE-02-1: en ≤ 30 s cada comprador tiene su opcion."""

    def lista() -> dict[str, Any] | None:
        procesar(apoyo)
        return opcion_de(u, compra_id)

    return hasta(lista, maximo_s, cada_s=1, mensaje=f"opcion de cancelacion de la compra {compra_id}")


def elegir(u: Usuario, opcion_id: str, cuerpo: dict[str, Any]) -> httpx.Response:
    return u.post(f"/opciones-cancelacion/{opcion_id}/eleccion", json=cuerpo)


def elegir_reembolso(u: Usuario, opcion_id: str) -> httpx.Response:
    return elegir(u, opcion_id, {"eleccion": "reembolso"})


def elegir_cambio(u: Usuario, opcion_id: str, funcion_destino_id: str, asiento_ids: list[str]) -> httpx.Response:
    return elegir(u, opcion_id, {"eleccion": "cambio", "funcion_destino_id": funcion_destino_id, "asiento_ids": asiento_ids})


def _opcion(cuerpo: Any) -> dict[str, Any]:
    return cuerpo.get("opcion", cuerpo) if isinstance(cuerpo, dict) else cuerpo


def elegir_ok(r: httpx.Response) -> dict[str, Any]:
    return _opcion(esperar_estado(r, 200))


# --- notificaciones ----------------------------------------------------------------------
def notificaciones_cancelada(u: Usuario) -> list[dict[str, Any]]:
    cuerpo = esperar_estado(u.get("/yo/notificaciones", params={"limite": 200}), 200)
    return [n for n in items(cuerpo) if n.get("tipo") in TIPOS_NOTIF_CANCELADA]


def reembolsos(u: Usuario, compra_id: str, motivo: str | None = None) -> list[dict[str, Any]]:
    rs = compras.obtener(u, compra_id).get("reembolsos", [])
    return [r for r in rs if motivo is None or r.get("motivo") == motivo]
