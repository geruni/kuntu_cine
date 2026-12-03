"""Genera ``infra/observabilidad/grafana/reglas.yaml`` (alertas de Grafana) desde ``reglas.yml``.

    python guiones/reglas_grafana.py

E11 §6.5 define siete alertas y la prueba las busca en ``GET /api/v1/rules`` de **Prometheus**
(``reglas.yml``). El correo a ``admin_ti`` lo manda Grafana, que no recibe las alertas de Prometheus
(su Alertmanager responde 400 al POST de la API v2 en la version de la imagen; duda 376). Por eso
Grafana evalua las **mismas** expresiones: este guion las copia tal cual, para que haya una sola
fuente y no dos condiciones que se separen con el tiempo.
"""

import re
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "infra" / "observabilidad" / "reglas.yml"
DESTINO = RAIZ / "infra" / "observabilidad" / "grafana" / "reglas.yaml"
PROM = {"type": "prometheus", "uid": "prometheus"}
EXPRESION = {"type": "__expr__", "uid": "__expr__"}

CABECERA = """\
# GENERADO por guiones/reglas_grafana.py desde infra/observabilidad/reglas.yml: no se edita a mano.
# Las mismas siete alertas de E11 §6.5, evaluadas por Grafana para que su contacto `admin_ti`
# (grafana/alertas.yaml) mande el correo. Cada una consulta la condicion completa en Prometheus:
# si no hay serie, la condicion no se cumple (noDataState: OK); si la hay, su valor es > 0.
"""


def regla(r: dict[str, Any]) -> dict[str, Any]:
    expr = re.sub(r"\s+", " ", str(r["expr"])).strip()
    return {
        "uid": "kuntur-" + re.sub(r"(?<!^)(?=[A-Z])", "-", r["alert"]).lower(),
        "title": r["alert"],
        "condition": "C",
        "data": [
            {
                "refId": "A",
                "relativeTimeRange": {"from": 600, "to": 0},
                "datasourceUid": "prometheus",
                "model": {"datasource": PROM, "expr": expr, "instant": True, "refId": "A"},
            },
            {
                "refId": "B",
                "datasourceUid": "__expr__",
                "model": {
                    "datasource": EXPRESION,
                    "type": "reduce",
                    "expression": "A",
                    "reducer": "last",
                    "settings": {"mode": "dropNN"},
                    "refId": "B",
                },
            },
            {
                "refId": "C",
                "datasourceUid": "__expr__",
                "model": {
                    "datasource": EXPRESION,
                    "type": "threshold",
                    "expression": "B",
                    "conditions": [{"evaluator": {"type": "gt", "params": [0]}}],
                    "refId": "C",
                },
            },
        ],
        "noDataState": "OK",
        "execErrState": "OK",
        "for": r.get("for", "0s"),
        "annotations": {k: " ".join(str(v).split()) for k, v in r["annotations"].items()},
        "labels": r["labels"],
    }


def main() -> None:
    origen = yaml.safe_load(ORIGEN.read_text(encoding="utf-8"))
    grupos = [
        {
            "orgId": 1,
            "name": g["name"],
            "folder": "Kuntur",
            # El planificador de Grafana ticka cada 10 s: el intervalo debe ser multiplo de eso
            # (15 s, el de Prometheus, hace que Grafana ni arranque).
            "interval": "10s",
            "rules": [regla(r) for r in g["rules"]],
        }
        for g in origen["groups"]
    ]
    texto = yaml.safe_dump(
        {"apiVersion": 1, "groups": grupos}, allow_unicode=True, sort_keys=False, width=100
    )
    DESTINO.write_text(CABECERA + texto, encoding="utf-8")
    print(DESTINO.relative_to(RAIZ))


if __name__ == "__main__":
    main()
