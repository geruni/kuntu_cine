"""Versiones de precios, tipos de entrada y aprobaciones (E07 §13; E09 §2)."""

from __future__ import annotations

import copy
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.flujos import ahora_prueba, iso
from kc.http import Usuario, codigo, describir, esperar_estado, hasta

GERENTE1 = "gerente1@prueba.kuntur"
GERENTE2 = "gerente2@prueba.kuntur"
SEDES_LIMA = ("LOL", "SMG", "SUR")  # V03 §3.1, zona `lima`
CONDICIONES_VACIAS: dict[str, Any] = {
    "dias_semana": None, "hora_desde": None, "hora_hasta": None,
    "ocupacion_actual_min": None, "ocupacion_actual_max": None,
    "ocupacion_esperada_min": None, "ocupacion_esperada_max": None,
    "sede_ids": None, "formatos": None, "clases_precio": None,
}


def soles(texto: str) -> Decimal:
    return Decimal(texto)


def redondear_050(soles_: Decimal) -> str:
    """E09 §1 regla 2, para calcular en la prueba el valor esperado."""
    centimos = soles_ * 100
    return f"{(int((centimos / 50).quantize(Decimal(1), ROUND_HALF_UP)) * 50) / Decimal(100):.2f}"


# --- versiones ---------------------------------------------------------------
def borrador(ger: Usuario, basada_en_id: str | None = None, nota: str = "Prueba de aceptacion") -> dict[str, Any]:
    cuerpo: dict[str, Any] = {"nota": nota}
    if basada_en_id:
        cuerpo["basada_en_id"] = basada_en_id
    v = esperar_estado(ger.post("/admin/versiones-precios", json=cuerpo), 201)
    v = v.get("version", v)
    assert v["estado"] == "borrador", v
    return v


def obtener(ger: Usuario, version_id: str) -> dict[str, Any]:
    v = esperar_estado(ger.get(f"/admin/versiones-precios/{version_id}"), 200)
    return v.get("version", v)


def guardar(ger: Usuario, version: dict[str, Any]) -> httpx.Response:
    """`PUT` con la version completa (E07 §13)."""
    return ger.put(f"/admin/versiones-precios/{version['id']}", json=version)


def guardar_ok(ger: Usuario, version: dict[str, Any]) -> dict[str, Any]:
    v = esperar_estado(guardar(ger, version), 200)
    return v.get("version", v) if isinstance(v, dict) else obtener(ger, version["id"])


def fijar_base(
    apoyo: Apoyo,
    version: dict[str, Any],
    sedes: tuple[str, ...],
    formato: str = "2D",
    clase: str = "regular",
    monto: str | None = None,
    piso: str | None = None,
    techo: str | None = None,
) -> dict[str, Any]:
    """Cambia en `version` (en memoria) los precios base de esas sedes."""
    ids = {apoyo.sede_id(s) for s in sedes}
    tocados = 0
    for pb in version["precios_base"]:
        if str(pb["sede_id"]) in ids and pb["formato"] == formato and pb["clase_precio"] == clase:
            if monto is not None:
                pb["monto"] = monto
            if piso is not None:
                pb["piso"] = piso
            if techo is not None:
                pb["techo"] = techo
            tocados += 1
    assert tocados == len(ids), f"la version no trae {formato}-{clase} para {sedes}: {version['precios_base']}"
    return version


def regla(nombre: str, ajuste_pct: str, prioridad: int = 50, **condiciones: Any) -> dict[str, Any]:
    c = copy.deepcopy(CONDICIONES_VACIAS)
    c.update(condiciones)
    return {"nombre": nombre, "prioridad": prioridad, "ajuste_pct": ajuste_pct, "activa": True, "condiciones": c}


def regla_por_nombre(version: dict[str, Any], prefijo: str) -> dict[str, Any]:
    for r in version["reglas"]:
        if r["nombre"].lower().startswith(prefijo.lower()):
            return r
    raise AssertionError(f"la version no tiene la regla '{prefijo}…': {[r['nombre'] for r in version['reglas']]}")


def publicar(
    ger: Usuario, version_id: str, vigente_desde: str, vigente_hasta: str | None = None
) -> httpx.Response:
    cuerpo: dict[str, Any] = {"vigente_desde": vigente_desde}
    if vigente_hasta:
        cuerpo["vigente_hasta"] = vigente_hasta
    return ger.post(f"/admin/versiones-precios/{version_id}/publicacion", json=cuerpo)


def en(apoyo: Apoyo, segundos: int = 1) -> str:
    """Instante del reloj de prueba `segundos` despues de ahora."""
    return iso(ahora_prueba(apoyo) + timedelta(seconds=segundos))


def aprobar(apoyo: Apoyo, solicitud_id: str, aprobador: str = GERENTE2) -> httpx.Response:
    return apoyo.personal(aprobador).post(f"/admin/aprobaciones/{solicitud_id}/aprobacion", json={})


def publicar_vigente(
    apoyo: Apoyo, ger: Usuario, version: dict[str, Any], segundos: int = 1
) -> dict[str, Any]:
    """Guarda, publica con vigencia en `segundos` y, si exige aprobacion,
    la aprueba `gerente2`. Devuelve el cuerpo de la publicacion."""
    guardar_ok(ger, version)
    r = publicar(ger, version["id"], en(apoyo, segundos))
    if r.status_code == 202 and codigo(r) == "REQUIERE_APROBACION":
        cuerpo = r.json()
        esperar_estado(aprobar(apoyo, str(cuerpo["solicitud_aprobacion_id"])), 200)
        return cuerpo
    return esperar_estado(r, 200)


# --- lo que ve el cliente -------------------------------------------------------
def precios_publicos(funcion_id: str, clase: str = "regular") -> dict[str, str]:
    detalle = esperar_estado(Usuario().get(f"/funciones/{funcion_id}"), 200)
    return dict(detalle["precios"][clase])


def esperar_precio(
    funcion_id: str, tipo: str, esperado: str, clase: str = "regular", maximo_s: float = 20
) -> None:
    """`GET /funciones/{id}` tiene cache de 10 s (E07 §4): se consulta hasta
    ver el precio nuevo, con un maximo que cubre esa cache."""
    hasta(
        lambda: precios_publicos(funcion_id, clase).get(tipo) == esperado,
        maximo_s,
        cada_s=1,
        mensaje=f"{tipo} {clase} de {funcion_id} = {esperado} (hay {precios_publicos(funcion_id, clase)})",
    )


def precio_errores(r: httpx.Response) -> list[Any]:
    try:
        return list((r.json().get("datos") or {}).get("errores") or [])
    except ValueError:
        return []


def describir_corto(r: httpx.Response) -> str:
    return describir(r)
