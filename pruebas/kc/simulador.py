"""Contrato del simulador (E08 §5): tokenizar, inspeccionar cargos, inyectar fallas.

La tokenizacion la haria el navegador con la clave publica de la pasarela
(`KC_PASARELA_CLAVE_PUBLICA`, E02 §12); `/control/*` no pide credenciales en
el entorno de prueba.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any

import httpx

from kc import config
from kc.http import describir, esperar_estado

# E08 §5.1, valores de prueba
TARJETA_APROBADA = "4111111111111111"
TARJETA_FONDOS = "4000000000000002"  # rechazo reintentable
TARJETA_FRAUDE = "4000000000000069"  # rechazo no reintentable
TARJETA_LENTA = "4000000000000119"  # aprobada; responde a los 30 s; aviso normal
TARJETA_500 = "4000000000000127"  # aprobada; responde 500; aviso normal
TARJETA_MUDA = "4000000000000135"  # aprobada; sin respuesta ni aviso
TARJETA_PENDIENTE = "4000000000000143"  # pendiente; se aprueba a los 20 s
YAPE_APROBADO = "123456"
YAPE_INVALIDO = "000000"
YAPE_BLOQUEADO = "999999"


def _lista(cuerpo: Any) -> list[dict[str, Any]]:
    if isinstance(cuerpo, list):
        return cuerpo
    return list(cuerpo.get("items", []))


class Simulador:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=config.SIMULADOR, timeout=30.0)

    # --- tokenizacion (E08 §5.1) ---------------------------------------------
    def tokenizar(self, medio: str, valor: str) -> str:
        clave = config.variable("KC_PASARELA_CLAVE_PUBLICA")
        assert clave, "falta KC_PASARELA_CLAVE_PUBLICA (make preparar)"
        if medio == "yape":
            cuerpo = {"medio": "yape", "celular": "987654321", "codigo": valor}
        else:
            cuerpo = {
                "medio": "tarjeta", "numero": valor, "vencimiento": "12/30",
                "cvv": "123", "titular": "PERSONA DE PRUEBA",
            }
        r = self.http.post("/pasarela/v1/tokens", json=cuerpo, headers={"Authorization": f"Bearer {clave}"})
        return str(esperar_estado(r, 201)["token"])

    # --- control (E08 §5.4) ---------------------------------------------------
    def falla(self, modo: str, alcance: str = "pasarela", **extra: Any) -> None:
        r = self.http.post("/control/fallas", json={"alcance": alcance, "modo": modo, **extra})
        assert r.status_code in (200, 201, 204), describir(r)

    def sin_fallas(self) -> None:
        self.falla("ninguna", "pasarela")
        self.falla("ninguna", "comprobantes")

    def cargos(self) -> list[dict[str, Any]]:
        return _lista(esperar_estado(self.http.get("/control/cargos"), 200))

    def reembolsos(self) -> list[dict[str, Any]]:
        return _lista(esperar_estado(self.http.get("/control/reembolsos"), 200))

    def documentos(self) -> list[dict[str, Any]]:
        return _lista(esperar_estado(self.http.get("/control/documentos"), 200))

    def cargos_de(self, referencia: str) -> list[dict[str, Any]]:
        """Cargos cuya `referencia` es el codigo de la compra (E09 §5.1)."""
        return [c for c in self.cargos() if c.get("referencia") == referencia]

    def reembolsos_de_cargos(self, cargos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ids = {c["id"] for c in cargos}
        return [r for r in self.reembolsos() if r.get("cargo_id") in ids]

    def crear_cargo(self, monto_centimos: int, referencia: str) -> dict[str, Any]:
        r = self.http.post("/control/cargos", json={"monto_centimos": monto_centimos, "referencia": referencia})
        cuerpo = esperar_estado(r, 200, 201)
        return cuerpo.get("cargo", cuerpo)

    def reenviar_aviso(self, cargo_id: str) -> None:
        r = self.http.post("/control/avisos/reenvio", json={"cargo_id": cargo_id})
        assert r.status_code in (200, 201, 202, 204), describir(r)

    def cerrar(self) -> None:
        self.http.close()


# --- avisos (E08 §5.3) ------------------------------------------------------------
def firmar(cuerpo: bytes, secreto: str, t: int | None = None) -> str:
    t = int(time.time()) if t is None else t
    v1 = hmac.new(secreto.encode(), f"{t}.".encode() + cuerpo, hashlib.sha256).hexdigest()
    return f"t={t},v1={v1}"


def cuerpo_aviso(evento_id: str, tipo: str, datos: dict[str, Any]) -> bytes:
    sobre = {"id": evento_id, "tipo": tipo, "creado_en": datos.get("creado_en"), "datos": datos}
    return json.dumps(sobre, separators=(",", ":")).encode()


def enviar_aviso(cuerpo: bytes, firma: str) -> httpx.Response:
    """`POST /api/v1/webhooks/pasarela/simulada`, como lo haria la pasarela
    (sin cookies ni CSRF)."""
    with httpx.Client(base_url=config.API, verify=config.verificar_tls(), timeout=30.0) as c:
        return c.post(
            "/webhooks/pasarela/simulada",
            content=cuerpo,
            headers={"X-Sim-Firma": firma, "Content-Type": "application/json"},
        )
