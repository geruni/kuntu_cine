"""Antifraude y limites (E09 §13; RF-ADM-04; RNF-SEG-09).

Las reglas R1 a R6 se provocan desde fuera, como lo haria un usuario. Las alertas se
leen con `GET /admin/alertas-antifraude` (`antifraude.ver`: finanzas y admin_ti,
E10 §4). Una `alerta` (E07 §14) no tiene forma fijada: se suponen las columnas de
`alerta_antifraude` (E06 §11): `{id, regla, cuenta_id, compra_id, detalle, estado}`.
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from kc import compras
from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids
from kc.http import Usuario, codigo, esperar_estado, hasta, items
from kc.simulador import Simulador

ADMIN = "admin@prueba.kuntur"
FINANZAS = "finanzas@prueba.kuntur"
TIPOS_NOTIF_ALERTA = {"antifraude.alerta_creada", "alerta_antifraude", "antifraude_alerta"}

# E02 §10
ACCESO_MAX_INTENTOS = 5
ACCESO_BLOQUEO_MIN = 15
PAGO_RECHAZOS_PARA_BLOQUEO = 3
PAGO_BLOQUEO_MIN = 30
MAX_COMPRAS_HORA = 5
LIMITE_CUENTA_POR_SEG = 5
APARTADOS_POR_MINUTO = 10  # E09 §13
TURNOS_POR_MINUTO = 6  # E09 §13


# --- alertas -----------------------------------------------------------------------------
def alertas(u: Usuario, estado: str | None = None) -> list[dict[str, Any]]:
    cuerpo = esperar_estado(u.get("/admin/alertas-antifraude", params={"estado": estado} if estado else None), 200)
    return items(cuerpo)


def alertas_de(u: Usuario, cuenta_id: str, regla: str) -> list[dict[str, Any]]:
    return [a for a in alertas(u) if a.get("regla") == regla and str(a.get("cuenta_id")) == str(cuenta_id)]


def esperar_alerta(apoyo: Apoyo, admin: Usuario, cuenta_id: str, regla: str, maximo_s: float = 30) -> dict[str, Any]:
    """Las reglas R3 a R5 se evaluan como suscriptores de eventos (E08 §1.2): se fuerza
    el outbox. El diseno no fija un tiempo maximo; se usa el de un correo (V03 §6)."""

    def hay() -> dict[str, Any] | None:
        compras.forzar(apoyo, "despachar_outbox")
        encontradas = alertas_de(admin, cuenta_id, regla)
        return encontradas[0] if encontradas else None

    return hasta(hay, maximo_s, cada_s=1, mensaje=f"alerta {regla} de la cuenta {cuenta_id}")


def outbox_vacio(apoyo: Apoyo, maximo_s: float = 15) -> None:
    def vacio() -> bool:
        compras.forzar(apoyo, "despachar_outbox")
        cuerpo = esperar_estado(apoyo.http.get("/outbox"), 200)
        return int(cuerpo.get("pendientes", 0)) == 0

    hasta(vacio, maximo_s, cada_s=0.5, mensaje="outbox sin pendientes")


# --- R1: accesos fallidos (E10 §2.1) -----------------------------------------------------
def codigo_incorrecto(correcto: str) -> str:
    return f"{(int(correcto) + 1) % 1_000_000:06d}"


def intentar_codigo(u: Usuario, correo: str, codigo_: str) -> httpx.Response:
    return u.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo_})


# --- R2 y R5: pagos rechazados ------------------------------------------------------------
def compra_iniciada(apoyo: Apoyo, u: Usuario, fn: dict[str, Any], etiquetas: list[str]) -> dict[str, Any]:
    ap = apartar_ok(u, str(fn["funcion_id"]), ids(fn, etiquetas))
    return compras.crear_ok(u, ap)


def pagar_con(u: Usuario, compra_id: str, medio: str, valor: str, sim: Simulador) -> httpx.Response:
    token = sim.tokenizar(medio, valor)
    r, _ = compras.pagar(u, compra_id, medio, token=token)
    return r


# --- limites por cuenta (E09 §13) ---------------------------------------------------------
def sin_ritmo(u: Usuario, origen_por_peticion: bool = False) -> Usuario:
    """Un `Usuario` con la misma sesion que no se frena solo (kc.http). Con
    `origen_por_peticion`, cada peticion sale con otro `X-KC-Origen-Simulado`, para que
    el limite por origen del proxy (E11 §2.2) no tape el limite por cuenta."""
    c = Usuario(u.cookies.get("kc_sesion"), u.cookies.get("kc_csrf"), etiqueta=u.etiqueta, ritmo=False)
    c.datos.update(u.datos)
    if origen_por_peticion:
        original = c.pedir

        def pedir(metodo: str, ruta: str, **kw: Any) -> httpx.Response:
            c.origen = uuid.uuid4().hex
            return original(metodo, ruta, **kw)

        c.pedir = pedir  # type: ignore[method-assign]
    return c


def es_limite(r: httpx.Response) -> bool:
    return r.status_code == 429 and codigo(r) == "LIMITE_DE_PETICIONES"


def cliente_con_pase(apoyo: Apoyo, funcion_id: str, prefijo: str = "fraude") -> Usuario:
    (u,) = con_pase(apoyo, funcion_id, prefijo=prefijo)
    return u
