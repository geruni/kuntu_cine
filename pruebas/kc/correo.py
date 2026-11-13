"""Mailpit (V03 §1, §4 "Leer un correo")."""

from __future__ import annotations

from typing import Any

import httpx

from kc import config
from kc.http import esperar_estado, hasta


def _cliente() -> httpx.Client:
    return httpx.Client(base_url=f"{config.MAILPIT}/api/v1", timeout=20.0)


def mensajes_a(correo: str) -> list[dict[str, Any]]:
    with _cliente() as c:
        cuerpo = esperar_estado(c.get("/search", params={"query": f'to:"{correo}"', "limit": 200}), 200)
    return list(cuerpo.get("messages") or [])


def detalle(mensaje_id: str) -> dict[str, Any]:
    with _cliente() as c:
        return esperar_estado(c.get(f"/message/{mensaje_id}"), 200)


def con_pdf(mensaje: dict[str, Any]) -> bool:
    adjuntos = detalle(mensaje["ID"]).get("Attachments") or []
    return any(
        str(a.get("ContentType", "")).startswith("application/pdf") or str(a.get("FileName", "")).lower().endswith(".pdf")
        for a in adjuntos
    )


def esperar_mensajes(correo: str, cantidad: int, maximo_s: float = 30) -> list[dict[str, Any]]:
    """Al menos `cantidad` correos para `correo` en `maximo_s` (V03 §6: 30 s)."""
    return hasta(
        lambda: (m if len(m := mensajes_a(correo)) >= cantidad else None),
        maximo_s,
        cada_s=1,
        mensaje=f"{cantidad} correos para {correo}",
    )
