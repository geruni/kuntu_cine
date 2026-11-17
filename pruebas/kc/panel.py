"""Panel de gerencia (E07 §14; RF-GER-12).

`GET /admin/panel?desde&hasta&sede_id` → `{ventas_por_dia, ocupacion_por_sede,
por_medio_de_pago, por_tipo_entrada, pronostico_vs_real}`. Solo los nombres de las cinco
partes estan fijados; su contenido no (duda). Estas utilidades buscan, por nombre de clave,
la fila de un dia, de una sede, de un medio, de un tipo o de una funcion, y sus valores.
El dinero se compara con `Decimal` (E07 §1: texto con 2 decimales).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from kc.http import Usuario, esperar_estado

GERENTE = "gerente1@prueba.kuntur"  # panel.ver (E10 §4)
PARTES = ("ventas_por_dia", "ocupacion_por_sede", "por_medio_de_pago", "por_tipo_entrada", "pronostico_vs_real")


def panel(u: Usuario, **params: str) -> Any:
    return u.get("/admin/panel", params=params)


def panel_ok(u: Usuario, **params: str) -> dict[str, Any]:
    cuerpo = esperar_estado(panel(u, **params), 200)
    faltan = [p for p in PARTES if p not in cuerpo]
    assert not faltan, f"el panel no trae {faltan}: {list(cuerpo)}"
    return cuerpo


def filas(parte: Any) -> list[dict[str, Any]]:
    """Una parte como lista de filas: acepta lista de objetos u objeto clave → valor."""
    if isinstance(parte, list):
        return [f for f in parte if isinstance(f, dict)]
    if isinstance(parte, dict):
        if isinstance(parte.get("items"), list):
            return parte["items"]
        return [{"clave": k, **(v if isinstance(v, dict) else {"valor": v})} for k, v in parte.items()]
    raise AssertionError(f"parte del panel con forma desconocida: {parte!r}"[:300])


def fila_con(parte: Any, valor: str) -> dict[str, Any] | None:
    """Fila que tiene algun campo (de primer nivel o anidado) igual a `valor`."""
    def contiene(x: Any) -> bool:
        if isinstance(x, dict):
            return any(contiene(v) for v in x.values())
        if isinstance(x, list):
            return any(contiene(v) for v in x)
        return str(x) == valor

    return next((f for f in filas(parte) if contiene(f)), None)


def valor(fila: dict[str, Any], *candidatas: str) -> Any:
    """Primer campo cuyo nombre es (o contiene) una de las candidatas."""
    for c in candidatas:
        if c in fila:
            return fila[c]
    for c in candidatas:
        for k, v in fila.items():
            if c in k.lower() and not isinstance(v, (dict, list)):
                return v
    raise AssertionError(f"la fila del panel no trae {candidatas}: {fila} (duda: forma del panel)")


def dinero(v: Any) -> Decimal:
    return Decimal(str(v))
