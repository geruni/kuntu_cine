"""Finanzas (E07 §14; E09 §5.7, §5.8; RF-FIN-01 a 03).

- Conciliacion: `POST /admin/conciliacion/ejecuciones {fecha}` (202) o el trabajo
  `conciliacion_diaria` (V03 §2, "espera a que termine"); diferencias y su resolucion.
- Reembolsos manuales **[idem]**: el reintento usa la **misma** `Idempotency-Key`.
- Reportes CSV: UTF-8 con BOM y separador `;` (E07 §14). Las columnas no estan fijadas
  (duda nueva): se buscan por nombre y el dinero se lee con `Decimal`, nunca `float`.
"""

from __future__ import annotations

import csv
import io
import uuid
from decimal import Decimal
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.compras import forzar
from kc.http import Usuario, esperar_estado, hasta, items

FINANZAS = "finanzas@prueba.kuntur"
TIPOS_DIFERENCIA = ("pago_sin_compra", "compra_sin_pago", "monto_distinto",
                    "reembolso_sin_registro", "reembolso_no_ejecutado")  # E06 §7
TIPOS_NOTIF_DIFERENCIA = {"conciliacion.diferencia_detectada", "diferencia_conciliacion", "conciliacion_diferencia"}
BOM = "\ufeff"


def finanzas(apoyo: Apoyo) -> Usuario:
    return apoyo.personal(FINANZAS)


# --- dinero ----------------------------------------------------------------------------
def soles(valor: Any) -> Decimal:
    """Dinero de la API o del CSV a `Decimal`. E07 §1 fija `"18.50"`; en un CSV con `;`
    tambien se acepta la coma decimal (`18,50`), que es lo que espera una hoja de calculo
    en es-PE. Nunca pasa por `float`."""
    texto = str(valor).strip().replace("S/", "").replace(" ", "")
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")
    return Decimal(texto)


# --- conciliacion ------------------------------------------------------------------------
def diferencias(fin: Usuario, estado: str | None = None) -> list[dict[str, Any]]:
    params = {"estado": estado} if estado else {}
    return items(esperar_estado(fin.get("/admin/conciliacion/diferencias", params=params), 200))


def diferencias_de(fin: Usuario, referencia: str) -> list[dict[str, Any]]:
    """Las diferencias de un cargo (por `referencia_pasarela`, E06 §7)."""
    return [d for d in diferencias(fin) if str(d.get("referencia_pasarela")) == referencia]


def ejecutar(fin: Usuario, fecha: str) -> httpx.Response:
    return fin.post("/admin/conciliacion/ejecuciones", json={"fecha": fecha})


def resolver(fin: Usuario, diferencia_id: str, resolucion: str) -> httpx.Response:
    return fin.post(f"/admin/conciliacion/diferencias/{diferencia_id}/resolucion", json={"resolucion": resolucion})


def conciliacion_diaria(apoyo: Apoyo) -> None:
    """Trabajo de hora fija (E02 §9). `POST /api/prueba/trabajos/{nombre}` espera a que termine."""
    apoyo.trabajo("conciliacion_diaria")
    forzar(apoyo, "despachar_outbox")


def cargo_desconocido(sim: Any, monto_centimos: int = 3750) -> dict[str, Any]:
    """Cargo aprobado que el sistema no conoce (E08 §5.4, CB-24)."""
    return sim.crear_cargo(monto_centimos, f"EXTERNO-{uuid.uuid4().hex[:8]}")


def esperar_reembolso_del_cargo(apoyo: Apoyo, sim: Any, cargo_id: str, monto: int, maximo_s: float = 60) -> None:
    def listo() -> bool:
        forzar(apoyo, "procesar_reembolsos")
        actual = next(c for c in sim.cargos() if c["id"] == cargo_id)
        return actual.get("reembolsado_centimos") == monto

    hasta(listo, maximo_s, cada_s=2, mensaje=f"cargo {cargo_id} reembolsado por completo")


# --- reembolsos manuales (E07 §14 [idem], RF-FIN-02) ---------------------------------------
def reembolso_manual(
    fin: Usuario,
    compra_id: str,
    motivo_texto: str | None,
    entrada_ids: list[str] | None = None,
    monto: str | None = None,
    clave: str | None = None,
) -> tuple[httpx.Response, str]:
    """Devuelve (respuesta, clave). Para reintentar, pasar la **misma** `clave` (E03 §7.5)."""
    clave = clave or str(uuid.uuid4())
    cuerpo: dict[str, Any] = {"compra_id": compra_id}
    if motivo_texto is not None:
        cuerpo["motivo_texto"] = motivo_texto
    if entrada_ids is not None:
        cuerpo["entrada_ids"] = entrada_ids
    if monto is not None:
        cuerpo["monto"] = monto
    r = fin.post("/admin/reembolsos-manuales", json=cuerpo, headers={"Idempotency-Key": clave})
    return r, clave


def reembolso_de(r: httpx.Response | dict[str, Any]) -> dict[str, Any]:
    # Acepta la respuesta o el cuerpo ya leido por `esperar_estado` (duda 308 de la implementadora).
    cuerpo = r if isinstance(r, dict) else r.json()
    return cuerpo.get("reembolso", cuerpo) if isinstance(cuerpo, dict) else cuerpo


def reembolsos(fin: Usuario, **filtros: str) -> list[dict[str, Any]]:
    return items(esperar_estado(fin.get("/admin/reembolsos", params=filtros), 200))


# --- reportes CSV (E07 §14, RF-FIN-03) ------------------------------------------------------
class Reporte:
    """Un CSV descargado: texto crudo, encabezado y filas (`dict` por fila)."""

    def __init__(self, r: httpx.Response) -> None:
        self.respuesta = r
        self.bytes = r.content
        self.texto = r.content.decode("utf-8")  # UTF-8 (falla si no lo es)
        cuerpo = self.texto[1:] if self.texto.startswith(BOM) else self.texto
        lector = csv.reader(io.StringIO(cuerpo, newline=""), delimiter=";")
        filas = [f for f in lector if f]
        assert filas, f"CSV vacio, sin encabezado: {self.texto[:200]!r}"
        self.encabezado = [c.strip().lower() for c in filas[0]]
        self.filas = [dict(zip(self.encabezado, f, strict=False)) for f in filas[1:]]
        self.celdas = [c for f in filas[1:] for c in f]

    def tiene_bom(self) -> bool:
        return self.bytes.startswith(BOM.encode("utf-8"))

    def columna(self, *candidatas: str) -> str:
        """Primera columna cuyo nombre es una de `candidatas` o, si no, la que las contiene."""
        for c in candidatas:
            if c in self.encabezado:
                return c
        for c in candidatas:
            for col in self.encabezado:
                if c in col:
                    return col
        raise AssertionError(f"el CSV no tiene una columna {candidatas}: {self.encabezado} (duda: columnas no fijadas)")

    def filas_con(self, valor: str) -> list[dict[str, str]]:
        """Filas que tienen una celda igual a `valor` (un codigo de compra, un id)."""
        return [f for f in self.filas if any(str(v).strip() == valor for v in f.values())]


def reporte(fin: Usuario, tipo: str, **params: str) -> httpx.Response:
    return fin.get(f"/admin/reportes/{tipo}.csv", params=params)


def reporte_ok(fin: Usuario, tipo: str, **params: str) -> Reporte:
    r = reporte(fin, tipo, **params)
    assert r.status_code == 200, f"{tipo}.csv -> {r.status_code} {r.text[:300]} traza {r.headers.get('X-Traza-Id')}"
    assert r.headers.get("content-type", "").startswith("text/csv"), r.headers.get("content-type")
    return Reporte(r)
