"""Resume las mediciones en bruto de una corrida (V01 §4.1 y §12).

    uv run python -m generador.analisis <carpeta de la corrida>

Escribe `resumen.json` y `resumen.md` en la carpeta. Nada se estima: si una
cifra no se pudo medir, sale como `null` / "sin datos".
"""

from __future__ import annotations

import bisect
import csv
import glob
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ERRORES = {"5xx", "tiempo_agotado", "conexion", "429"}  # 429 sin reintento exitoso si cuenta

UMBRALES = {  # V01 §4.1 (p95, p99 en ms)
    "Cartelera y funciones": (["GET /sedes", "GET /cartelera", "GET /peliculas/{id}", "GET /funciones/{id}"], 200, 500),
    "Mapa de asientos": (["GET /funciones/{id}/mapa"], 300, 800),
    "Apartar": (["POST /apartados"], 300, 1000),
    "Confirmar compra (POST …/pagos completo, incluye la pasarela)": (["POST /compras/{id}/pagos"], 1000, 2000),
}


def percentil(valores: list[float], p: float) -> float | None:
    if not valores:
        return None
    v = sorted(valores)
    if p >= 100:
        return v[-1]
    k = (len(v) - 1) * p / 100
    i = math.floor(k)
    j = min(i + 1, len(v) - 1)
    if math.isinf(v[j]) or math.isinf(v[i]):
        return v[j]  # con "no recibidos" (infinito) no se interpola
    return v[i] + (v[j] - v[i]) * (k - i)


def leer(carpeta: Path, nombre: str) -> list[dict[str, str]]:
    filas: list[dict[str, str]] = []
    for ruta in sorted(glob.glob(str(carpeta / "bruto" / f"{nombre}-*.csv"))):
        with open(ruta, newline="") as f:
            filas.extend(csv.DictReader(f))
    return filas


def r1(x: float | None) -> float | None:
    return None if x is None else round(x, 1)


def resumir(carpeta: Path) -> dict[str, Any]:
    t0_txt = (carpeta / "bruto" / "t0.txt").read_text().split()
    t0, rampa, duracion = float(t0_txt[0]), float(t0_txt[1]), float(t0_txt[2])
    v_ini, v_fin = t0 + rampa, t0 + rampa + duracion  # ventana de regimen (15 min)

    pet = leer(carpeta, "peticiones")
    rec = leer(carpeta, "recorridos")
    apa = leer(carpeta, "apartados")
    eve = leer(carpeta, "eventos")
    con = leer(carpeta, "conexiones_sse")
    mue = leer(carpeta, "muestras")
    otros = leer(carpeta, "sse_otros")
    t_fin_corrida = max([float(p["t"]) for p in pet] + [t0])

    # --- por ruta ---------------------------------------------------------------
    def por_ruta(filas: list[dict[str, str]]) -> dict[str, Any]:
        grupos: dict[str, list[dict[str, str]]] = defaultdict(list)
        for f in filas:
            grupos[f["ruta"]].append(f)
        salida = {}
        for ruta, fs in sorted(grupos.items()):
            ms = [float(f["ms"]) for f in fs if f["clase"] in ("ok", "409_asiento", "4xx")]
            clases = Counter(f["clase"] for f in fs)
            errores = sum(clases[c] for c in ERRORES)
            codigos = Counter(f"{f['estado']} {f['codigo']}".strip() for f in fs if f["clase"] not in ("ok",))
            salida[ruta] = {
                "n": len(fs), "p50_ms": r1(percentil(ms, 50)), "p95_ms": r1(percentil(ms, 95)),
                "p99_ms": r1(percentil(ms, 99)), "max_ms": r1(percentil(ms, 100)),
                "errores": errores, "errores_pct": round(100 * errores / len(fs), 3) if fs else None,
                "clases": dict(clases), "respuestas_no_ok": dict(codigos.most_common(8)),
            }
        return salida

    en_ventana = [p for p in pet if v_ini <= float(p["t"]) < v_fin]
    rutas_total = por_ruta(pet)
    rutas_ventana = por_ruta(en_ventana)

    def errores_globales(filas: list[dict[str, str]]) -> dict[str, Any]:
        c = Counter(f["clase"] for f in filas)
        n = len(filas)
        e = sum(c[k] for k in ERRORES)
        return {"peticiones": n, "errores": e, "errores_pct": round(100 * e / n, 3) if n else None,
                "clases": dict(c), "4xx_inesperados": c["4xx"]}

    umbrales = {}
    for nombre, (rutas, u95, u99) in UMBRALES.items():
        ms = [float(f["ms"]) for f in en_ventana if f["ruta"] in rutas and f["clase"] in ("ok", "409_asiento", "4xx")]
        p95, p99 = percentil(ms, 95), percentil(ms, 99)
        umbrales[nombre] = {
            "rutas": rutas, "n": len(ms), "p50_ms": r1(percentil(ms, 50)), "p95_ms": r1(p95), "p99_ms": r1(p99),
            "umbral_p95_ms": u95, "umbral_p99_ms": u99,
            "cumple": None if p95 is None else bool(p95 < u95 and p99 < u99),
        }

    # --- recorridos ---------------------------------------------------------------
    resultados = Counter(r["resultado"].split(":")[0] if r["resultado"].startswith(("error", "sin_asientos", "generador")) else r["resultado"] for r in rec)
    detalle = Counter(r["resultado"] for r in rec if r["resultado"] != "completada")
    llegaron_a_pagar = [r for r in rec if r["medio"]]
    completadas = [r for r in rec if r["compra_estado"] == "completada"]
    compl_ventana = [r for r in completadas if v_ini <= float(r["fin"]) < v_fin]
    pet_por_rec = [int(r["peticiones"]) for r in rec]
    dur_rec = [float(r["fin"]) - float(r["llegada"]) for r in rec if r["resultado"] == "completada"]
    recorridos = {
        "llegadas": len(rec),
        "por_resultado": dict(resultados),
        "detalle_no_completadas": dict(detalle.most_common(15)),
        "llegaron_a_pagar": len(llegaron_a_pagar),
        "completadas": len(completadas),
        "completadas_pct_de_los_que_pagaron": round(100 * len(completadas) / len(llegaron_a_pagar), 2) if llegaron_a_pagar else None,
        "completadas_terminadas_en_los_15_min": len(compl_ventana),
        "compras_por_estado_final": dict(Counter(r["compra_estado"] for r in llegaron_a_pagar)),
        "peticiones_por_recorrido_media": r1(statistics.mean(pet_por_rec)) if pet_por_rec else None,
        "duracion_recorrido_completado_s": {"p50": r1(percentil(dur_rec, 50)), "p95": r1(percentil(dur_rec, 95))},
        "medios": dict(Counter(r["medio"] for r in llegaron_a_pagar)),
    }

    # --- SSE ------------------------------------------------------------------------
    por_segundo: dict[int, int] = defaultdict(int)
    activos: dict[int, int] = defaultdict(int)
    for m in mue:
        s = int(float(m["t"]))
        por_segundo[s] += int(m["sse_abiertas"])
        activos[s] += int(m["usuarios_activos"])
    # un segundo puede quedar sin la muestra de algun proceso: se usan solo los
    # segundos con tantas muestras como procesos
    n_proc = len(glob.glob(str(carpeta / "bruto" / "muestras-*.csv")))
    cuenta: Counter[int] = Counter(int(float(m["t"])) for m in mue)
    seg_ok = sorted(s for s, c in cuenta.items() if c == n_proc)
    sse_ventana = [por_segundo[s] for s in seg_ok if v_ini <= s < v_fin]
    act_ventana = [activos[s] for s in seg_ok if v_ini <= s < v_fin]
    reconexiones = Counter(o["detalle"] for o in otros if o["evento"] == "reconexion")
    cierres = Counter(c["motivo_cierre"] for c in con)
    sse = {
        "simultaneas_max": max(por_segundo.values()) if por_segundo else None,
        "simultaneas_regimen_p50": r1(percentil(sse_ventana, 50)),
        "simultaneas_regimen_min": min(sse_ventana) if sse_ventana else None,
        "simultaneas_regimen_max": max(sse_ventana) if sse_ventana else None,
        "usuarios_activos_regimen_p50": r1(percentil(act_ventana, 50)),
        "usuarios_activos_max": max(activos.values()) if activos else None,
        "conexiones_abiertas_total": len(con),
        "cierres_por_motivo": dict(cierres),
        "reconexiones_por_motivo": dict(reconexiones),
        "resincronizar_por_motivo": dict(Counter(o["detalle"] for o in otros if o["evento"] == "resincronizar")),
        "fin_por_motivo": dict(Counter(o["detalle"] for o in otros if o["evento"] == "fin")),
        "serie_por_10s": [[s - int(t0), por_segundo[s], activos[s]] for s in seg_ok if (s - int(t0)) % 10 == 0],
    }

    # --- latencia de eventos (correlacion por asiento_id y version) ---------------------
    # `asiento_id` es la butaca fisica: se repite en todas las funciones de la
    # sala. La clave es (funcion, asiento); la version es la de asiento_funcion.
    ev_por_asiento: dict[tuple[str, str], list[tuple[float, str, int]]] = defaultdict(list)
    cambios_msg: list[int] = []
    for e in eve:
        if e["estado"] == "apartado":
            try:
                ev_por_asiento[(e["funcion_id"], e["asiento_id"])].append((float(e["t_recibido"]), e["usuario"], int(e["version"] or -1)))
            except ValueError:
                pass
        cambios_msg.append(int(e["cambios_en_mensaje"] or 0))
    for lista in ev_por_asiento.values():
        lista.sort()
    con_por_funcion: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    for c in con:
        con_por_funcion[c["funcion_id"]].append((float(c["t_abierta"]), float(c["t_cerrada"]), c["usuario"]))

    lat_resp: list[float] = []   # desde que el que aparta recibe su 201
    lat_envio: list[float] = []  # desde que el que aparta envia la peticion (cota superior)
    esperados = entregados_2s = entregados = 0
    lat_con_perdidos: list[float] = []
    for a in apa:
        actor, fid, asiento = a["usuario"], a["funcion_id"], a["asiento_id"]
        t_env, t_resp = float(a["t_envio"]), float(a["t_respuesta"])
        lista = ev_por_asiento.get((fid, asiento), [])
        i = bisect.bisect_left(lista, (t_env - 0.05, "", -10))
        version = None
        primero: dict[str, float] = {}
        while i < len(lista) and lista[i][0] <= t_env + 30:
            t_r, u, v = lista[i]
            if version is None:
                version = v
            if v == version and u != actor and u not in primero:
                primero[u] = t_r
            i += 1
        # quien tenia la conexion abierta durante todo [t_resp, t_resp + 2 s] debia recibirlo
        debian = {u for (ta, tc, u) in con_por_funcion.get(fid, []) if u != actor and ta <= t_env and tc >= t_resp + 2}
        for u, t_r in primero.items():
            lat_resp.append(t_r - t_resp)
            lat_envio.append(t_r - t_env)
            entregados += 1
        for u in debian:
            esperados += 1
            if u in primero and primero[u] - t_resp <= 2.0:
                entregados_2s += 1
            lat_con_perdidos.append((primero[u] - t_resp) if u in primero else float("inf"))
    p99_perd = percentil(lat_con_perdidos, 99)
    eventos = {
        "asientos_apartados": len(apa),
        "entregas_medidas": entregados,
        "desde_respuesta_ms": {k: r1(None if (x := percentil(lat_resp, p)) is None else x * 1000) for k, p in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))},
        "desde_envio_ms": {k: r1(None if (x := percentil(lat_envio, p)) is None else x * 1000) for k, p in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))},
        "receptores_esperados": esperados,
        "recibidos_en_2s_pct": round(100 * entregados_2s / esperados, 3) if esperados else None,
        "p99_contando_no_recibidos_ms": None if p99_perd is None else ("infinito" if math.isinf(p99_perd) else r1(p99_perd * 1000)),
        "cambios_por_mensaje": {"max": max(cambios_msg) if cambios_msg else None,
                                "pct_mensajes_con_mas_de_3": round(100 * sum(1 for c in cambios_msg if c > 3) / len(cambios_msg), 3) if cambios_msg else None},
    }

    # --- CPU del generador ---------------------------------------------------------
    cpu_f = carpeta / "bruto" / "cpu_generador.csv"
    cpu: dict[str, Any] = {}
    if cpu_f.exists():
        with open(cpu_f, newline="") as f:
            filas = [x for x in csv.DictReader(f) if v_ini <= float(x["t"]) < v_fin] or list(csv.DictReader(open(cpu_f)))
        porp: dict[str, list[float]] = defaultdict(list)
        pc: dict[str, float] = {}
        for x in filas:
            porp[x["proceso"]].append(float(x["cpu_pct_de_un_nucleo"]))
            pc[x["t"]] = float(x["pc_cpu_pct"])
        cpu = {
            "por_proceso_pct_de_un_nucleo": {k: {"p50": r1(percentil(v, 50)), "p95": r1(percentil(v, 95)), "max": r1(max(v))} for k, v in sorted(porp.items())},
            "segundos_con_algun_proceso_sobre_80": len({x["t"] for x in filas if float(x["cpu_pct_de_un_nucleo"]) > 80}),
            "pc_entera_pct": {"p50": r1(percentil(list(pc.values()), 50)), "p95": r1(percentil(list(pc.values()), 95)), "max": r1(max(pc.values()) if pc else None)},
        }
        cpu["supera_80"] = any(v["p95"] is not None and v["p95"] > 80 for v in cpu["por_proceso_pct_de_un_nucleo"].values())

    # --- docker stats -----------------------------------------------------------------
    docker: dict[str, Any] = {}
    ds = carpeta / "bruto" / "docker_stats.jsonl"
    if ds.exists():
        porc: dict[str, list[float]] = defaultdict(list)
        mem: dict[str, list[float]] = defaultdict(list)
        unidades = {"B": 1, "KiB": 2**10, "MiB": 2**20, "GiB": 2**30, "kB": 1e3, "MB": 1e6, "GB": 1e9}
        for linea in ds.read_text().splitlines():
            d = json.loads(linea)
            if not (v_ini <= d["t"] < v_fin):
                continue
            nombre = d.get("Name", "?")
            try:
                porc[nombre].append(float(d.get("CPUPerc", "0%").rstrip("%")))
            except ValueError:
                pass
            mm = re.match(r"([\d.]+)\s*([A-Za-z]+)", d.get("MemUsage", ""))
            if mm and mm.group(2) in unidades:
                mem[nombre].append(float(mm.group(1)) * unidades[mm.group(2)] / 2**20)
        docker = {
            n: {"cpu_pct_media": r1(statistics.mean(v)), "cpu_pct_p95": r1(percentil(v, 95)), "cpu_pct_max": r1(max(v)),
                "memoria_mib_max": r1(max(mem[n])) if mem.get(n) else None, "muestras": len(v)}
            for n, v in sorted(porc.items())
        }

    dur_v = min(v_fin, t_fin_corrida) - v_ini
    return {
        "ventana": {"t0": t0, "rampa_s": rampa, "regimen_s": duracion, "fin_corrida_s": round(t_fin_corrida - t0, 1)},
        "peticiones_por_s_regimen": round(len(en_ventana) / dur_v, 1) if dur_v > 0 else None,
        "errores_regimen": errores_globales(en_ventana),
        "errores_total": errores_globales(pet),
        "umbrales": umbrales,
        "rutas_regimen": rutas_ventana,
        "rutas_total": rutas_total,
        "recorridos": recorridos,
        "sse": sse,
        "eventos": eventos,
        "cpu_generador": cpu,
        "docker": docker,
    }


def _md(r: dict[str, Any]) -> str:
    def v(x: Any) -> str:
        return "sin datos" if x is None else str(x)

    lineas = ["# Resumen de la corrida", ""]
    e = r["errores_regimen"]
    lineas += [f"- Peticiones/s en régimen: {v(r['peticiones_por_s_regimen'])}",
               f"- Errores en régimen: {e['errores']} de {e['peticiones']} ({v(e['errores_pct'])} %); 4xx inesperados: {e['4xx_inesperados']}",
               "", "## Umbrales (ventana de régimen)", "",
               "| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |", "|---|---|---|---|---|---|---|"]
    for n, u in r["umbrales"].items():
        lineas.append(f"| {n} | {u['n']} | {v(u['p50_ms'])} | {v(u['p95_ms'])} | {v(u['p99_ms'])} | {u['umbral_p95_ms']} / {u['umbral_p99_ms']} | {v(u['cumple'])} |")
    lineas += ["", "## Por ruta (régimen)", "", "| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |", "|---|---|---|---|---|---|---|---|---|"]
    for ruta, x in r["rutas_regimen"].items():
        lineas.append(f"| {ruta} | {x['n']} | {v(x['p50_ms'])} | {v(x['p95_ms'])} | {v(x['p99_ms'])} | {v(x['max_ms'])} | {x['errores']} | {v(x['errores_pct'])} | {x['respuestas_no_ok']} |")
    lineas += ["", "## Recorridos", "", "```json", json.dumps(r["recorridos"], indent=2, ensure_ascii=False), "```",
               "", "## SSE", "", "```json", json.dumps({k: x for k, x in r["sse"].items() if k != "serie_por_10s"}, indent=2, ensure_ascii=False), "```",
               "", "## Latencia de eventos", "", "```json", json.dumps(r["eventos"], indent=2, ensure_ascii=False), "```",
               "", "## CPU del generador", "", "```json", json.dumps(r["cpu_generador"], indent=2, ensure_ascii=False), "```",
               "", "## Contenedores (docker stats, régimen)", "", "| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |", "|---|---|---|---|---|"]
    for n, x in r["docker"].items():
        lineas.append(f"| {n} | {v(x['cpu_pct_media'])} | {v(x['cpu_pct_p95'])} | {v(x['cpu_pct_max'])} | {v(x['memoria_mib_max'])} |")
    return "\n".join(lineas) + "\n"


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    carpeta = Path(args[0]).resolve()
    r = resumir(carpeta)
    (carpeta / "resumen.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    texto = _md(r)
    (carpeta / "resumen.md").write_text(texto)
    print(texto)


if __name__ == "__main__":
    main()
