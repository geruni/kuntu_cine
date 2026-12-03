"""Tablas del informe "antes y despues" (V01 §4.7, T-053) a partir de los `resumen.json` que
escribe `generador.analisis` en cada corrida de 4.1.

    python3 guiones/comparar_carga.py <carpeta antes> <carpeta despues> [<carpeta despues-obs> ...]

Imprime en Markdown: umbrales, por ruta (p50, p95, p99, errores), recorridos, SSE, eventos y CPU
por contenedor (media y p95 en la ventana de regimen). Las etiquetas de columna son el nombre de
cada carpeta sin la fecha.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

# El turno real no existia en "antes" (fila de T-036): alli se pedia el pase por la API de apoyo.
EQUIVALENTES = {"POST /api/prueba/pases (en lugar del turno)": "POST /filas/{ambito}/turnos"}


def cargar(carpeta: str) -> tuple[str, dict[str, Any]]:
    p = Path(carpeta)
    nombre = re.sub(r"^\d{4}-\d{2}-\d{2}-carga-sostenida-?", "", p.name) or p.name
    d = json.loads((p / "resumen.json").read_text(encoding="utf-8"))
    d["rutas_regimen"] = {EQUIVALENTES.get(k, k): v for k, v in d["rutas_regimen"].items()}
    return nombre, d


def n(x: Any, dec: int = 0) -> str:
    if x is None or x == "":
        return "—"
    if isinstance(x, (int, float)):
        s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")
        return s
    return str(x)


def main(carpetas: list[str]) -> None:
    corridas = [cargar(c) for c in carpetas]
    nombres = [c[0] for c in corridas]

    print("### Umbrales de V01 §4.1 (ventana de régimen)\n")
    print(
        "| Grupo | Umbral p95 / p99 | "
        + " | ".join(f"{x}: p50 / p95 / p99 (ms)" for x in nombres)
        + " |"
    )
    print("|---|---|" + "---|" * len(nombres))
    for grupo in corridas[0][1]["umbrales"]:
        fila = []
        umbral = ""
        for _, d in corridas:
            u = d["umbrales"].get(grupo)
            if not u:
                fila.append("—")
                continue
            umbral = f"{u.get('umbral_p95_ms', '')} / {u.get('umbral_p99_ms', '')}"
            marca = "sí" if u.get("cumple") else "no"
            fila.append(
                f"{n(u.get('p50_ms'))} / {n(u.get('p95_ms'))} / {n(u.get('p99_ms'))} ({marca})"
            )
        print(f"| {grupo} | {umbral} | " + " | ".join(fila) + " |")

    print("\n### Errores y caudal (régimen)\n")
    print("| Dato | " + " | ".join(nombres) + " |")
    print("|---|" + "---|" * len(nombres))
    print(
        "| Peticiones/s | "
        + " | ".join(n(d["peticiones_por_s_regimen"], 1) for _, d in corridas)
        + " |"
    )
    print(
        "| Peticiones | "
        + " | ".join(n(d["errores_regimen"]["peticiones"]) for _, d in corridas)
        + " |"
    )
    print(
        "| Errores (5xx, tiempos agotados, conexión) | "
        + " | ".join(
            f"{n(d['errores_regimen']['errores'])} ({n(d['errores_regimen']['errores_pct'], 3)} %)"
            for _, d in corridas
        )
        + " |"
    )
    print(
        "| 4xx inesperados | "
        + " | ".join(n(d["errores_regimen"]["4xx_inesperados"]) for _, d in corridas)
        + " |"
    )

    print("\n### Por ruta (régimen): p50 / p95 / p99 en ms, y errores\n")
    rutas: list[str] = []
    for _, d in corridas:
        for r in d["rutas_regimen"]:
            if r not in rutas:
                rutas.append(r)
    print("| Ruta | " + " | ".join(f"{x}: n · p50 / p95 / p99 · errores" for x in nombres) + " |")
    print("|---|" + "---|" * len(nombres))
    for r in sorted(rutas):
        celdas = []
        for _, d in corridas:
            v = d["rutas_regimen"].get(r)
            if not v:
                celdas.append("—")
                continue
            celdas.append(
                f"{n(v.get('n'))} · "
                + " / ".join(n(v.get(k), 1) for k in ("p50_ms", "p95_ms", "p99_ms"))
                + f" · {n(v.get('errores'))} ({n(v.get('errores_pct'), 2)} %)"
            )
        print(f"| `{r}` | " + " | ".join(celdas) + " |")

    print("\n### Recorridos, SSE y eventos\n")
    print("| Dato | " + " | ".join(nombres) + " |")
    print("|---|" + "---|" * len(nombres))
    filas = [
        ("Llegadas", lambda d: n(d["recorridos"]["llegadas"])),
        ("Llegaron a pagar", lambda d: n(d["recorridos"]["llegaron_a_pagar"])),
        ("Completadas (vistas por el cliente)", lambda d: n(d["recorridos"]["completadas"])),
        (
            "% de los que pagaron",
            lambda d: n(d["recorridos"]["completadas_pct_de_los_que_pagaron"], 2),
        ),
        (
            "Completadas terminadas en los 15 min",
            lambda d: n(d["recorridos"]["completadas_terminadas_en_los_15_min"]),
        ),
        (
            "Peticiones por recorrido (media)",
            lambda d: n(d["recorridos"]["peticiones_por_recorrido_media"], 1),
        ),
        ("SSE simultáneas: máx", lambda d: n(d["sse"]["simultaneas_max"])),
        ("SSE simultáneas: mediana en régimen", lambda d: n(d["sse"]["simultaneas_regimen_p50"])),
        ("SSE: reconexiones", lambda d: n(sum(d["sse"]["reconexiones_por_motivo"].values()))),
        (
            "Evento visible en otros: p50 / p95 / p99 ms",
            lambda d: " / ".join(
                n(d["eventos"]["desde_respuesta_ms"].get(k)) for k in ("p50", "p95", "p99")
            ),
        ),
        (
            "Evento: recibidos en ≤ 2 s",
            lambda d: n(d["eventos"].get("recibidos_en_2s_pct"), 2) + " %",
        ),
        (
            "Evento: p99 contando no recibidos (ms)",
            lambda d: n(d["eventos"].get("p99_contando_no_recibidos_ms")),
        ),
        (
            "CPU del generador: máx por proceso %",
            lambda d: n(
                max(
                    v.get("max", 0)
                    for v in d["cpu_generador"]["por_proceso_pct_de_un_nucleo"].values()
                ),
                0,
            ),
        ),
    ]
    for nombre, f in filas:
        celdas = []
        for _, d in corridas:
            try:
                celdas.append(f(d))
            except (KeyError, TypeError, ValueError):
                celdas.append("—")
        print(f"| {nombre} | " + " | ".join(celdas) + " |")

    print("\n### CPU por contenedor (docker stats, régimen; 100 % = un núcleo): media / p95\n")
    conts: list[str] = []
    for _, d in corridas:
        for c in d["docker"]:
            if c not in conts:
                conts.append(c)
    print("| Contenedor | " + " | ".join(nombres) + " |")
    print("|---|" + "---|" * len(nombres))
    for c in sorted(conts):
        celdas = []
        for _, d in corridas:
            v = d["docker"].get(c)
            celdas.append(
                f"{n(v.get('cpu_pct_media'), 0)} / {n(v.get('cpu_pct_p95'), 0)}" if v else "—"
            )
        print(f"| `{c.removeprefix('kuntur-').removesuffix('-1')}` | " + " | ".join(celdas) + " |")
    print(
        "| **Suma de `api`** | "
        + " | ".join(
            n(sum(v.get("cpu_pct_media", 0) for k, v in d["docker"].items() if "api-" in k), 0)
            for _, d in corridas
        )
        + " |"
    )
    print(
        "| **CPU de `api` por petición (ms)** | "
        + " | ".join(
            n(
                10
                * sum(v.get("cpu_pct_media", 0) for k, v in d["docker"].items() if "api-" in k)
                / d["peticiones_por_s_regimen"],
                2,
            )
            for _, d in corridas
        )
        + " |"
    )


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1:])
