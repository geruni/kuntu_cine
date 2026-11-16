"""Reventa (E07 §9; E09 §11; E05 §2.5; RN-31 a RN-35).

Formas que el diseno no fija del todo (ver dudas de la sesion de la fase 6):
- `201 oferta` puede venir en la raiz o dentro de `oferta`; se aceptan las dos.
- La nota de credito de RN-35 se reconoce por `tipo = nota_credito`; su
  `comprobante_afectado` (E07 §10) puede ser un id o un objeto con `id`.
"""

from __future__ import annotations

from typing import Any

import httpx

from kc import compras
from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import centimos, completada, obtener
from kc.http import Usuario, describir, esperar_estado, hasta, items

COMISION_PCT = 10  # E02 §10 `reventa_comision_pct`
MAX_OFERTAS_POR_FUNCION = 4  # E02 §10 `reventa_max_ofertas_por_funcion`
COMPROBANTE_BOLETA = {"tipo": "boleta", "dni": None}


def _oferta(cuerpo: Any) -> dict[str, Any]:
    return cuerpo.get("oferta", cuerpo) if isinstance(cuerpo, dict) else cuerpo


def comision_esperada(precio_centimos: int) -> int:
    """`redondear_al_centimo(precio × pct / 100)` (E07 §9) sin float: mitad hacia arriba."""
    return (precio_centimos * COMISION_PCT + 50) // 100


# --- vendedor ---------------------------------------------------------------------------
def publicar(u: Usuario, entrada_id: str, precio: str) -> httpx.Response:
    return u.post("/reventas", json={"entrada_id": entrada_id, "precio": precio})


def publicar_ok(u: Usuario, entrada_id: str, precio: str) -> dict[str, Any]:
    return _oferta(esperar_estado(publicar(u, entrada_id, precio), 201))


def retirar(u: Usuario, oferta_id: str) -> httpx.Response:
    return u.delete(f"/reventas/{oferta_id}")


def mias(u: Usuario) -> list[dict[str, Any]]:
    return items(esperar_estado(u.get("/yo/reventas"), 200))


def mia(u: Usuario, oferta_id: str) -> dict[str, Any]:
    o = next((o for o in mias(u) if str(o["id"]) == str(oferta_id)), None)
    assert o is not None, f"la oferta {oferta_id} no esta en GET /yo/reventas"
    return o


def de_funcion(u: Usuario, funcion_id: str) -> list[dict[str, Any]]:
    return items(esperar_estado(u.get(f"/funciones/{funcion_id}/reventas"), 200))


def ids_de_funcion(u: Usuario, funcion_id: str) -> set[str]:
    return {str(o["id"]) for o in de_funcion(u, funcion_id)}


# --- comprador ---------------------------------------------------------------------------
def comprar(u: Usuario, oferta_id: str, comprobante: dict[str, Any] | None = None) -> httpx.Response:
    return u.post(f"/reventas/{oferta_id}/compras", json={"comprobante": comprobante or COMPROBANTE_BOLETA})


def comprar_ok(u: Usuario, oferta_id: str) -> dict[str, Any]:
    c = compras.compra_de(r := comprar(u, oferta_id))
    assert r.status_code == 201, f"se esperaba 201{describir(r)}"
    assert c.get("origen") == "reventa" and c.get("estado") == "iniciada", c
    return c


def comprar_y_pagar(u: Usuario, oferta_id: str) -> dict[str, Any]:
    """Reserva la oferta (`201 compra` de origen `reventa`) y la paga con Yape (E09 §11.2:
    el pago sigue §5.1 sin cambios). Devuelve la compra `completada`."""
    c = comprar_ok(u, oferta_id)
    r, _ = compras.pagar(u, c["id"])
    final = esperar_estado(r, 200)
    final = final.get("compra", final)
    assert final["estado"] == "completada", f"la compra de reventa no se completo{describir(r)}"
    return final


# --- preparar ----------------------------------------------------------------------------
def vendedor_con_entradas(
    apoyo: Apoyo, funcion_id: str, etiquetas: list[str], tipos: list[str] | None = None, prefijo: str = "vende"
) -> tuple[Usuario, dict[str, Any], list[dict[str, Any]]]:
    """Cliente nuevo con pase y una compra `completada` (V03 §2). Devuelve
    (cliente, compra, entradas en el orden de `etiquetas`)."""
    (u,) = con_pase(apoyo, funcion_id, prefijo=prefijo)
    c = completada(apoyo, u, funcion_id, etiquetas, tipos)
    por = {e["asiento_etiqueta"]: e for e in c["entradas"]}
    return u, c, [por[e] for e in etiquetas]


def comprador(apoyo: Apoyo, funcion_id: str, prefijo: str = "comprador") -> Usuario:
    (u,) = con_pase(apoyo, funcion_id, prefijo=prefijo)
    return u


# --- despues de la venta (E09 §11.3) -----------------------------------------------------
def entrada_de(u: Usuario, compra_id: str, entrada_id: str) -> dict[str, Any]:
    c = obtener(u, compra_id)
    e = next((e for e in c.get("entradas", []) if str(e["id"]) == str(entrada_id)), None)
    assert e is not None, f"la entrada {entrada_id} no esta en la compra {compra_id}: {c.get('entradas')}"
    return e


def pago_al_vendedor(u: Usuario, compra_id: str) -> list[dict[str, Any]]:
    return [r for r in obtener(u, compra_id).get("reembolsos", []) if r.get("motivo") == "pago_a_vendedor_reventa"]


def esperar_pago_al_vendedor(apoyo: Apoyo, vendedor: Usuario, compra_id: str, maximo_s: float = 60) -> dict[str, Any]:
    """El reembolso `pago_a_vendedor_reventa` llega a `completado` (V03 §6: 60 s con la
    pasarela sana). Se fuerza `procesar_reembolsos` como en la fase 3."""

    def listo() -> dict[str, Any] | None:
        compras.forzar(apoyo, "procesar_reembolsos")
        compras.forzar(apoyo, "despachar_outbox")
        pagos = pago_al_vendedor(vendedor, compra_id)
        return next((p for p in pagos if p.get("estado") == "completado"), None)

    return hasta(listo, maximo_s, cada_s=1, mensaje="pago al vendedor completado")


def comprobantes(u: Usuario, compra_id: str) -> list[dict[str, Any]]:
    return items(esperar_estado(u.get(f"/compras/{compra_id}/comprobantes"), 200))


def comprobante(u: Usuario, comprobante_id: str) -> dict[str, Any]:
    return esperar_estado(u.get(f"/comprobantes/{comprobante_id}"), 200)


def afectado_id(comp: dict[str, Any]) -> str | None:
    valor = comp.get("comprobante_afectado", comp.get("comprobante_afectado_id"))
    if isinstance(valor, dict):
        valor = valor.get("id")
    return str(valor) if valor else None


def esperar_comprobante(
    apoyo: Apoyo, u: Usuario, compra_id: str, tipo: str, maximo_s: float = 30
) -> dict[str, Any]:
    """Un comprobante `emitido` del `tipo` dado en la compra (V03 §6: 30 s)."""

    def listo() -> dict[str, Any] | None:
        compras.forzar(apoyo, "despachar_outbox")
        compras.forzar(apoyo, "emitir_comprobantes")
        return next(
            (c for c in comprobantes(u, compra_id) if c.get("tipo") == tipo and c.get("estado") == "emitido"), None
        )

    return hasta(listo, maximo_s, cada_s=1, mensaje=f"{tipo} emitida en la compra {compra_id}")


def a_centimos(valor: str) -> int:
    return centimos(valor)
