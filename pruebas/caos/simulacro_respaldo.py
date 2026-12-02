"""Verificación del simulacro de recuperación (E11 §7, V01 §10, CA-RNF-FIA-04-1).

Este guion **no destruye nada**: lo hace la persona, siguiendo `pruebas/guiones/simulacro-respaldo.md`
(destruir el volumen de `db` y correr `infra/postgres/restaurar.sh`, que son de T-056).
Solo toma la foto de antes y comprueba lo de después:

    cd pruebas
    uv run python -m caos.simulacro_respaldo antes   --salida ../docs/evidencias/respaldo/<fecha>
    #   ... la persona anota t, destruye el volumen, restaura con --hasta "<t>" ...
    uv run python -m caos.simulacro_respaldo despues --salida ../docs/evidencias/respaldo/<fecha> \
        --t "<t en ISO 8601>" --inicio "<hora en que se destruyo el volumen, ISO 8601>"

`antes`: guarda `antes.json` con la hora, el número de compras `completada` y, de cada una, su
`id` y `completada_en` (SQL de solo lectura, como `make invariantes`).

`despues`: comprueba (E11 §7 paso 4) que el sistema responde `GET /salud/listo`, que toda
compra `completada` hasta `t − 5 min` existe y sigue `completada` (pérdida máxima de la PC:
5 min) y que no hay invariantes violados (`make invariantes` y `GET /api/prueba/invariantes`).
Calcula el tiempo total (desde `--inicio` hasta ahora; meta < 60 min) y la pérdida real (la
compra `completada` más reciente que falta, respecto de `t`; meta ≤ 15 min). Escribe
`simulacro.json` y `simulacro.md` con "Tiempo total: N min" y "Pérdida: N min", que es lo
que lee `aceptacion/test_fase8_documentos.py`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from kc import config
from kc.sql import filas


def _completadas() -> list[tuple[str, str]]:
    return [(f[0], f[1]) for f in filas(
        "SELECT id::text, to_char(completada_en AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"') "
        "FROM compra WHERE estado = 'completada' ORDER BY completada_en")]


def antes(carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    datos = {"t_foto": datetime.now(UTC).isoformat(), "commit": subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=config.RAIZ_REPO, capture_output=True, text=True).stdout.strip(),
        "completadas": _completadas()}
    (carpeta / "antes.json").write_text(json.dumps(datos, indent=2))
    print(f"{len(datos['completadas'])} compras completadas a las {datos['t_foto']}; anote t y siga el guion")


def despues(carpeta: Path, t: datetime, inicio: datetime) -> None:
    previo = json.loads((carpeta / "antes.json").read_text())
    ahora = datetime.now(UTC)
    r = httpx.get(f"{config.API}/salud/listo", verify=config.verificar_tls(), timeout=10)
    hoy = {i for i, _ in _completadas()}
    limite = t - timedelta(minutes=5)
    debian = [(i, c) for i, c in previo["completadas"] if datetime.fromisoformat(c.replace("Z", "+00:00")) <= limite]
    faltan = [i for i, _ in debian if i not in hoy]
    perdidas = [datetime.fromisoformat(c.replace("Z", "+00:00")) for i, c in previo["completadas"] if i not in hoy]
    perdida_min = max(((t - min(perdidas)).total_seconds() / 60, 0.0)) if perdidas else 0.0
    make = subprocess.run(["make", "invariantes"], cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=300)
    with httpx.Client(base_url=config.PRUEBA, verify=config.verificar_tls(), timeout=120,
                      headers={"X-KC-Clave-Prueba": config.clave_prueba()}) as apoyo:
        inv = apoyo.get("/invariantes").json()
    total_min = (ahora - inicio).total_seconds() / 60
    resultado = {
        "t": t.isoformat(), "inicio_destruccion": inicio.isoformat(), "fin_verificacion": ahora.isoformat(),
        "salud_listo": r.status_code,
        "completadas_hasta_t_menos_5_min": len(debian), "faltan": faltan[:20], "n_faltan": len(faltan),
        "perdida_min": round(perdida_min, 1), "tiempo_total_min": round(total_min, 1),
        "make_invariantes": make.returncode == 0, "invariantes_api": inv.get("ok"),
        "cumple": r.status_code == 200 and not faltan and make.returncode == 0 and inv.get("ok") is True
                  and total_min < 60 and perdida_min <= 15,
    }
    (carpeta / "simulacro.json").write_text(json.dumps(resultado, indent=2))
    (carpeta / "simulacro.md").write_text(
        "# Simulacro de recuperacion (E11 §7, CA-RNF-FIA-04-1)\n\n"
        f"- t: {t.isoformat()}\n- Destruccion del volumen: {inicio.isoformat()}\n"
        f"- Tiempo total: {total_min:.1f} min (meta < 60)\n"
        f"- Perdida: {perdida_min:.1f} min (meta <= 15; PC: <= 5)\n"
        f"- Compras completadas hasta t - 5 min: {len(debian)}; faltan: {len(faltan)}\n"
        f"- `GET /salud/listo`: {r.status_code}\n- `make invariantes`: {'pasa' if make.returncode == 0 else 'FALLA'}\n"
        f"- Invariantes por la API de apoyo: {inv.get('ok')}\n- Resultado: {'cumple' if resultado['cumple'] else 'NO cumple'}\n\n"
        "Para restaurar se uso `infra/postgres/restaurar.sh --hasta \"<t>\"` (anotar aqui la salida y los pasos).\n")
    print(json.dumps(resultado, indent=2))


def main() -> None:
    p = argparse.ArgumentParser(prog="caos.simulacro_respaldo", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paso", choices=["antes", "despues"])
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--t", help="instante t de E11 §7 paso 1 (ISO 8601)")
    p.add_argument("--inicio", help="cuando se destruyo el volumen (ISO 8601)")
    a = p.parse_args()
    if a.paso == "antes":
        antes(a.salida)
        return
    if not (a.t and a.inicio):
        p.error("despues necesita --t y --inicio")
    despues(a.salida, datetime.fromisoformat(a.t).astimezone(UTC), datetime.fromisoformat(a.inicio).astimezone(UTC))


if __name__ == "__main__":
    time.tzset()
    main()
