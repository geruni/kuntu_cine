"""Los archivos de ``infra/observabilidad/`` (T-052): alertas de E11 §6.5, tableros de §6.3 y que lo
generado no se separe de su fuente."""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

import yaml  # type: ignore[import-untyped]  # sin types-PyYAML: no se agrega otra dependencia

RAIZ = Path(__file__).resolve().parents[4]
INFRA = RAIZ / "infra" / "observabilidad"

ALERTAS = [
    "ErroresAltos", "QuemaRapidaSLO1", "ComprasAtascadas", "OutboxRetrasado", "PasarelaAbierta",
    "FirmasInvalidas", "WorkerDetenido",
]  # fmt: skip
# E11 §6.2, copiados de la tabla (sin sufijos de Prometheus).
METRICAS = {
    "kc_http_peticiones_total", "kc_http_duracion_seg", "kc_apartar_total", "kc_apartados_activos",
    "kc_compras_total", "kc_compra_duracion_seg", "kc_pagos_total", "kc_pasarela_duracion_seg",
    "kc_cortacircuitos_estado", "kc_reembolsos_total", "kc_conciliacion_diferencias_total",
    "kc_compras_atascadas", "kc_fila_en_espera", "kc_fila_activos", "kc_fila_admitidos_total",
    "kc_vivo_conexiones", "kc_vivo_mensajes_total", "kc_vivo_resincronizaciones_total",
    "kc_outbox_pendientes", "kc_outbox_retraso_seg", "kc_validaciones_total",
    "kc_validacion_duracion_seg", "kc_avisos_firma_invalida_total", "kc_bloqueos_total",
    "kc_accesos_denegados_total", "kc_bd_conexiones_en_uso", "kc_trabajo_duracion_seg",
    "kc_trabajo_errores_total",
}  # fmt: skip


def _guion(nombre: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "guiones" / f"{nombre}.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _reglas() -> list[dict[str, object]]:
    grupos = yaml.safe_load((INFRA / "reglas.yml").read_text(encoding="utf-8"))["groups"]
    return [r for g in grupos for r in g["rules"]]


def test_estan_las_siete_alertas_de_E11_6_5() -> None:
    assert [r["alert"] for r in _reglas()] == ALERTAS


def test_cada_alerta_enlaza_su_primer_paso_de_E11_9() -> None:
    for regla in _reglas():
        anotaciones = regla["annotations"]
        assert isinstance(anotaciones, dict)
        assert anotaciones["primer_paso"].strip(), regla["alert"]
        assert "E11-despliegue-cicd-observabilidad.md" in anotaciones["guia"], regla["alert"]


def test_las_condiciones_son_las_de_E11_6_5() -> None:
    por_nombre = {str(r["alert"]): r for r in _reglas()}
    esperadas = {
        "ErroresAltos": ("5m", ["0.02", "5.."]),
        "ComprasAtascadas": ("5m", ["kc_compras_atascadas > 0"]),
        "OutboxRetrasado": ("2m", ["kc_outbox_retraso_seg > 60"]),
        "PasarelaAbierta": ("2m", ["kc_cortacircuitos_estado == 2"]),
        "FirmasInvalidas": (None, ["kc_avisos_firma_invalida_total[5m]", "> 5"]),
        "WorkerDetenido": (None, ['trabajo="despachar_outbox"', "[1m]"]),
    }
    for nombre, (duracion, fragmentos) in esperadas.items():
        regla = por_nombre[nombre]
        assert regla.get("for") == duracion, nombre
        for fragmento in fragmentos:
            assert fragmento in str(regla["expr"]), (nombre, fragmento)
    quema = str(por_nombre["QuemaRapidaSLO1"]["expr"])
    # 14,4 veces el presupuesto de SLO-1 (0,5 %), en 1 h y en 5 min; el 503 no cuenta.
    assert quema.count("14.4 * 0.005") == 2 and "[1h]" in quema and "[5m]" in quema
    assert 'estado!="503"' in quema


def test_las_reglas_de_grafana_son_las_de_prometheus_sin_derivar() -> None:
    generado = (INFRA / "grafana" / "reglas.yaml").read_text(encoding="utf-8")
    modulo = _guion("reglas_grafana")
    origen = yaml.safe_load((INFRA / "reglas.yml").read_text(encoding="utf-8"))
    esperado = [modulo.regla(r) for g in origen["groups"] for r in g["rules"]]
    actual = [r for g in yaml.safe_load(generado)["groups"] for r in g["rules"]]
    assert actual == esperado, "regenera con: python guiones/reglas_grafana.py"
    assert all(g["interval"] == "10s" for g in yaml.safe_load(generado)["groups"])


def test_los_tableros_estan_al_dia_con_su_generador() -> None:
    modulo = _guion("tableros_grafana")
    for tablero in (
        modulo.compra(),
        modulo.preventa(),
        modulo.salud(),
        modulo.ingreso(),
        modulo.slo(),
    ):
        archivo = INFRA / "tableros" / f"{tablero.uid.removeprefix('kuntur-')}.json"
        assert json.loads(archivo.read_text(encoding="utf-8")) == json.loads(
            json.dumps(tablero.json())
        ), f"regenera con: python guiones/tableros_grafana.py ({archivo.name})"


def test_los_tableros_solo_usan_metricas_de_E11_6_2() -> None:
    usadas: set[str] = set()
    for archivo in (INFRA / "tableros").glob("*.json"):
        for panel in json.loads(archivo.read_text(encoding="utf-8"))["panels"]:
            for destino in panel.get("targets", []):
                usadas |= set(re.findall(r"\bkc_[a-z_]+", destino["expr"]))
    base = {re.sub(r"_(bucket|count|sum)$", "", m) for m in usadas}
    assert base <= METRICAS, base - METRICAS


def test_el_tablero_de_slo_muestra_los_cuatro_objetivos_y_el_presupuesto() -> None:
    texto = (INFRA / "tableros" / "slo.json").read_text(encoding="utf-8")
    for n in ("SLO-1", "SLO-2", "SLO-3", "SLO-4"):
        assert n in texto
    assert "presupuesto de errores consumido" in texto
    # SLO-1: el 503 no cuenta como error; el 500 si (E11 §6.4).
    assert 'estado=~\\"5..\\",estado!=\\"503\\"' in texto


def test_ningun_secreto_en_la_configuracion_de_observabilidad() -> None:
    for archivo in INFRA.rglob("*"):
        if archivo.is_file() and archivo.suffix in {".yml", ".yaml", ".json"}:
            assert "password" not in archivo.read_text(encoding="utf-8").lower().replace(
                "password_file", ""
            ), archivo
