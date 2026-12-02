"""Punto de quiebre de la prueba de estrés (V01 §4.6) a partir de una corrida con `--estres`.

    uv run python -m generador.estres <carpeta>

Por escalón (ventana de `escalon_cada` s del régimen): llegadas por minuto, compras
completadas por minuto, peticiones por segundo, p95 de apartar, porcentaje de errores y CPU de
cada contenedor (`docker_stats.jsonl`). Punto de quiebre: primer escalón con p95 de apartar
> 600 ms **o** errores > 1 %. Escribe `estres.json` y `estres.md` en la carpeta; el informe
final (`docs/evidencias/carga/estres.md`) lo redacta la implementadora con esto, la evidencia
de `pg_stat_activity` y el retraso del bucle de eventos (que no se ven desde fuera).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from generador.analisis import ERRORES, leer, percentil

META_APARTAR_P95_MS = 300.0  # RNF-REN-02
QUIEBRE_APARTAR_P95_MS = 2 * META_APARTAR_P95_MS
QUIEBRE_ERRORES_PCT = 1.0
RUTA_APARTAR = "POST /apartados"


def _cpu(valor: str) -> float:
    try:
        return float(valor.strip().rstrip("%"))
    except ValueError:
        return 0.0


def analizar(carpeta: Path) -> dict[str, Any]:
    conf = json.loads((carpeta / "configuracion.json").read_text())
    args = conf["argumentos"]
    cada = float(args.get("escalon_cada") or 0)
    if cada <= 0:
        raise SystemExit("la corrida no es de estres (falta --estres o --escalon-cada)")
    paso = float(args.get("escalon_paso") or 250)
    base = float(args["tasa"])
    t0, rampa, duracion = (float(x) for x in (carpeta / "bruto" / "t0.txt").read_text().split()[:3])
    ini = t0 + rampa

    pet = leer(carpeta, "peticiones")
    rec = leer(carpeta, "recorridos")
    stats: list[dict[str, Any]] = []
    ds = carpeta / "bruto" / "docker_stats.jsonl"
    if ds.exists():
        stats = [json.loads(l) for l in ds.read_text().splitlines() if l.strip()]

    escalones: list[dict[str, Any]] = []
    n = int(duracion // cada)
    for k in range(n):
        a, b = ini + k * cada, ini + (k + 1) * cada
        fs = [p for p in pet if a <= float(p["t"]) < b]
        if not fs:
            continue
        clases = Counter(p["clase"] for p in fs)
        errores = sum(clases[c] for c in ERRORES)
        ms = [float(p["ms"]) for p in fs if p["ruta"] == RUTA_APARTAR and p["clase"] in ("ok", "409_asiento", "4xx")]
        completadas = sum(1 for r in rec if r["resultado"] == "completada" and a <= float(r["fin"]) < b)
        cpu: dict[str, list[float]] = defaultdict(list)
        for s in stats:
            if a <= float(s["t"]) < b:
                cpu[s.get("Name", "?")].append(_cpu(s.get("CPUPerc", "0")))
        p95 = percentil(ms, 95)
        errores_pct = 100 * errores / len(fs)
        escalones.append({
            "escalon": k, "llegadas_por_min": base + paso * k,
            "compras_completadas_por_min": round(completadas * 60 / cada, 1),
            "peticiones_por_s": round(len(fs) / cada, 1),
            "apartar_p95_ms": None if p95 is None else round(p95, 1),
            "errores_pct": round(errores_pct, 3),
            "cpu_media_pct": {c: round(sum(v) / len(v), 1) for c, v in sorted(cpu.items()) if v},
            "quiebre": bool((p95 is not None and p95 > QUIEBRE_APARTAR_P95_MS) or errores_pct > QUIEBRE_ERRORES_PCT),
        })
    quiebre = next((e for e in escalones if e["quiebre"]), None)
    sostenidos = [e for e in escalones if not e["quiebre"]]
    maximo = sostenidos[-1] if sostenidos else None
    resultado = {
        "criterio_de_quiebre": f"p95 de apartar > {QUIEBRE_APARTAR_P95_MS:.0f} ms o errores > {QUIEBRE_ERRORES_PCT} %",
        "escalones": escalones,
        "punto_de_quiebre": quiebre,
        "capacidad_maxima_sostenida": maximo,
        "margen_sobre_la_meta_x": round(maximo["llegadas_por_min"] / 500, 2) if maximo else None,
        "primer_componente_saturado (CPU media mas alta en el escalon de quiebre)":
            max((quiebre or {}).get("cpu_media_pct", {}).items(), key=lambda x: x[1], default=None),
    }
    (carpeta / "estres.json").write_text(json.dumps(resultado, indent=2, ensure_ascii=False))
    lineas = ["# Estres por escalon (V01 §4.6)", "", f"Quiebre: {resultado['criterio_de_quiebre']}.", "",
              "| Escalon | Llegadas/min | Compras/min | Peticiones/s | p95 apartar (ms) | Errores % | Quiebre |",
              "|---|---|---|---|---|---|---|"]
    for e in escalones:
        lineas.append(f"| {e['escalon']} | {e['llegadas_por_min']:.0f} | {e['compras_completadas_por_min']} | "
                      f"{e['peticiones_por_s']} | {e['apartar_p95_ms']} | {e['errores_pct']} | {'si' if e['quiebre'] else ''} |")
    lineas += ["", f"Capacidad maxima sostenida: {maximo['llegadas_por_min'] if maximo else '-'} llegadas/min; "
               f"margen x{resultado['margen_sobre_la_meta_x']}.",
               f"Primer componente saturado (por CPU): {resultado['primer_componente_saturado (CPU media mas alta en el escalon de quiebre)']}."]
    (carpeta / "estres.md").write_text("\n".join(lineas) + "\n")
    return resultado


def main(argv: list[str] | None = None) -> None:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        raise SystemExit("uso: python -m generador.estres <carpeta de la corrida>")
    r = analizar(Path(argv[0]))
    print(json.dumps({k: v for k, v in r.items() if k != "escalones"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
