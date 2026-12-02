"""Carga sostenida de V01 §4.1.

Uso (desde pruebas/carga):

    uv run python -m generador --salida ../../docs/evidencias/carga/<fecha>-carga-sostenida-antes
    uv run python -m generador --humo --salida /tmp/humo        # ~20 recorridos en 1 min
    uv run python -m generador --estres --salida ../../docs/evidencias/carga/<fecha>-estres  # V01 §4.6
    uv run python -m generador.estres <carpeta>                 # punto de quiebre por escalon

Por defecto: 500 recorridos/min durante 15 min, con 2 min de rampa antes y
rafagas al doble durante 30 s cada 3 min. Usa el reloj real: no mueve el
reloj de prueba (V01 §3).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import multiprocessing as mp
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import aiohttp
import psutil

from generador import config
from generador.proceso import ejecutar


def tasa(t: float, base_min: float, rampa: float, duracion: float, rafaga_cada: float, rafaga_dur: float,
         escalon_cada: float = 0.0, escalon_paso: float = 0.0) -> float:
    """Llegadas por segundo en el instante t (s desde el inicio). Con `escalon_cada` > 0 (estres,
    V01 §4.6) la base sube `escalon_paso` recorridos/min cada `escalon_cada` s y no hay rafagas."""
    base = base_min / 60.0
    if t < rampa:
        return base * max(t / rampa, 0.02)
    s = t - rampa
    if s >= duracion:
        return 0.0
    if escalon_cada > 0:
        return (base_min + escalon_paso * int(s // escalon_cada)) / 60.0
    if rafaga_cada > 0 and (s % rafaga_cada) >= rafaga_cada - rafaga_dur:
        return 2 * base
    return base


def fase(t: float, rampa: float, rafaga_cada: float, rafaga_dur: float) -> str:
    if t < rampa:
        return "rampa"
    s = t - rampa
    if rafaga_cada > 0 and (s % rafaga_cada) >= rafaga_cada - rafaga_dur:
        return "rafaga"
    return "regimen"


def programar(a: argparse.Namespace) -> list[tuple[float, str]]:
    """Llegadas a ritmo constante (no Poisson: V01 dice "llegada constante")
    integrando la tasa: una llegada cada vez que la integral suma 1."""
    llegadas: list[tuple[float, str]] = []
    total = a.rampa + a.duracion
    paso = 0.01
    acumulado = 0.0
    t = 0.0
    while t < total:
        acumulado += tasa(t, a.tasa, a.rampa, a.duracion, a.rafaga_cada, a.rafaga_dur,
                          a.escalon_cada, a.escalon_paso) * paso
        if acumulado >= 1.0:
            acumulado -= 1.0
            llegadas.append((t, fase(t, a.rampa, a.rafaga_cada, a.rafaga_dur)))
        t += paso
    return llegadas


async def pedir_sesiones(n: int, desde: int) -> list[dict[str, Any]]:
    """`POST /api/prueba/sesiones` con las cuentas `carga00001…` (V03 §3.7)."""
    sesiones: list[dict[str, Any]] = []
    cab = {"X-KC-Clave-Prueba": config.clave_prueba()}
    conector = aiohttp.TCPConnector(ssl=config.contexto_tls())
    async with aiohttp.ClientSession(connector=conector) as s:
        lote = 1000
        for i in range(desde, desde + n, lote):
            correos = [f"carga{k:05d}@prueba.kuntur" for k in range(i, min(i + lote, desde + n))]
            async with s.post(f"{config.PRUEBA}/sesiones", json={"correos": correos}, headers=cab,
                              timeout=aiohttp.ClientTimeout(total=600)) as r:
                if r.status != 200:
                    raise SystemExit(f"POST /api/prueba/sesiones -> {r.status} {(await r.text())[:300]}")
                sesiones.extend((await r.json())["items"])
            print(f"  sesiones: {len(sesiones)}/{n}", flush=True)
    return sesiones


async def hay_fila(sesion: dict[str, Any]) -> bool:
    """`POST /filas/general/turnos` existe? (T-036). Se prueba una vez, fuera de la medicion."""
    cookie = sesion["cookie_sesion"].split(";", 1)[0]
    cookie = cookie if cookie.startswith("kc_sesion=") else f"kc_sesion={cookie}"
    csrf = (sesion.get("csrf") or "").split(";", 1)[0]
    csrf = csrf.split("=", 1)[1] if csrf.startswith("kc_csrf=") else csrf
    cab = {"Cookie": f"{cookie}; kc_csrf={csrf}", "X-KC-CSRF": csrf, "Origin": config.BASE}
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=config.contexto_tls())) as s:
        async with s.post(f"{config.API}/filas/general/turnos", headers=cab) as r:
            await r.read()
            return r.status != 404


def _muestrear_cpu(hijos: list[mp.Process], carpeta: Path, parar: threading.Event) -> None:
    """CPU de cada proceso del generador (% de un nucleo) y de la PC entera."""
    procesos = [psutil.Process(h.pid) for h in hijos if h.pid]
    for p in procesos:
        p.cpu_percent(None)
    psutil.cpu_percent(None)
    with open(carpeta / "cpu_generador.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "proceso", "cpu_pct_de_un_nucleo", "pc_cpu_pct"])
        while not parar.wait(1.0):
            t = time.time()
            pc = psutil.cpu_percent(None)
            for i, p in enumerate(procesos):
                try:
                    w.writerow([f"{t:.3f}", i, f"{p.cpu_percent(None):.1f}", f"{pc:.1f}"])
                except psutil.Error:
                    pass
            f.flush()


def _muestrear_docker(carpeta: Path, parar: threading.Event, cada: float) -> None:
    """`docker stats` cada `cada` s (CPU y memoria por contenedor)."""
    with open(carpeta / "docker_stats.jsonl", "w") as f:
        while not parar.is_set():
            t = time.time()
            try:
                salida = subprocess.run(
                    ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
                    capture_output=True, text=True, timeout=30,
                ).stdout
            except (OSError, subprocess.TimeoutExpired):
                salida = ""
            for linea in salida.splitlines():
                try:
                    datos = json.loads(linea)
                except ValueError:
                    continue
                datos["t"] = round(t, 3)
                f.write(json.dumps(datos) + "\n")
            f.flush()
            parar.wait(max(0.0, cada - (time.time() - t)))


def _guardar_configuracion(carpeta: Path, a: argparse.Namespace, n_llegadas: int) -> None:
    def correr(*cmd: str) -> str:
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=config.RAIZ_REPO).stdout
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"(no se pudo: {e})"

    datos = {
        "argumentos": {k: str(x) if isinstance(x, Path) else x for k, x in vars(a).items()},
        "llegadas_programadas": n_llegadas,
        "commit": correr("git", "rev-parse", "HEAD").strip(),
        "rama": correr("git", "rev-parse", "--abbrev-ref", "HEAD").strip(),
        "inicio_local": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "base": config.BASE,
        "simulador": config.SIMULADOR,
        "nucleos_pc": os.cpu_count(),
        "memoria_pc_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "python": sys.version,
    }
    (carpeta / "configuracion.json").write_text(json.dumps(datos, indent=2, ensure_ascii=False))
    (carpeta / "docker_compose_ps.txt").write_text(correr("docker", "compose", "ps", "-a"))
    nginx = config.RAIZ_REPO / "infra" / "nginx" / "nginx.conf"
    if nginx.exists():
        (carpeta / "nginx.conf").write_text(nginx.read_text())


def main() -> None:
    p = argparse.ArgumentParser(prog="generador", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--tasa", type=float, default=500, help="recorridos por minuto en regimen")
    p.add_argument("--duracion", type=float, default=900, help="s de regimen (sin la rampa)")
    p.add_argument("--rampa", type=float, default=120, help="s de rampa antes del regimen")
    p.add_argument("--rafaga-cada", type=float, default=180, help="s entre rafagas (0 = sin rafagas)")
    p.add_argument("--rafaga-dur", type=float, default=30, help="s de cada rafaga al doble")
    p.add_argument("--procesos", type=int, default=4)
    p.add_argument("--escala", type=float, default=1.0, help="factor de los tiempos de pensar")
    p.add_argument("--primera-cuenta", type=int, default=1, help="numero de la primera cuenta cargaNNNNN")
    p.add_argument("--docker-cada", type=float, default=5.0)
    p.add_argument("--tiempo-max-recorrido", type=float, default=600.0)
    p.add_argument("--humo", action="store_true", help="~20 recorridos en 1 min con tiempos cortos")
    p.add_argument("--escalon-cada", type=float, default=0.0,
                   help="estres (V01 §4.6): s entre escalones; 0 = carga constante")
    p.add_argument("--escalon-paso", type=float, default=250.0, help="recorridos/min que sube cada escalon")
    p.add_argument("--estres", action="store_true",
                   help="atajo de V01 §4.6: 500/min +250 cada 180 s, sin rafagas, 30 min de regimen")
    a = p.parse_args()
    if a.estres:
        a.escalon_cada, a.escalon_paso, a.rafaga_cada = 180.0, 250.0, 0.0
        a.duracion = max(a.duracion, 1800.0)
    if a.humo:
        a.tasa, a.duracion, a.rampa, a.rafaga_cada, a.procesos, a.escala = 20, 60, 0, 0, 2, 0.1

    carpeta: Path = a.salida.resolve()
    (carpeta / "bruto").mkdir(parents=True, exist_ok=True)
    llegadas = programar(a)
    print(f"llegadas programadas: {len(llegadas)}", flush=True)
    _guardar_configuracion(carpeta, a, len(llegadas))

    print("pidiendo sesiones…", flush=True)
    t = time.time()
    sesiones = asyncio.run(pedir_sesiones(len(llegadas), a.primera_cuenta))
    print(f"  {len(sesiones)} sesiones en {time.time() - t:.0f} s", flush=True)

    fila = asyncio.run(hay_fila(sesiones[0]))
    print(f"fila general (T-036): {'existe' if fila else 'no existe; el pase sale de POST /api/prueba/pases'}", flush=True)
    datos_conf = json.loads((carpeta / "configuracion.json").read_text())
    datos_conf["fila_general_existe"] = fila
    (carpeta / "configuracion.json").write_text(json.dumps(datos_conf, indent=2, ensure_ascii=False))

    reparto: list[list[tuple[float, int, str, dict[str, Any]]]] = [[] for _ in range(a.procesos)]
    for i, ((desfase, f), sesion) in enumerate(zip(llegadas, sesiones, strict=True)):
        reparto[i % a.procesos].append((desfase, a.primera_cuenta + i, f, sesion))

    ctx = mp.get_context("spawn")
    t0 = time.time() + 5.0 + a.procesos  # deja arrancar a los hijos
    hijos = [
        ctx.Process(target=ejecutar, args=(i, reparto[i], t0, str(carpeta / "bruto"), a.escala, a.tiempo_max_recorrido, fila))
        for i in range(a.procesos)
    ]
    for h in hijos:
        h.start()
    parar = threading.Event()
    hilos = [
        threading.Thread(target=_muestrear_cpu, args=(hijos, carpeta / "bruto", parar), daemon=True),
        threading.Thread(target=_muestrear_docker, args=(carpeta / "bruto", parar, a.docker_cada), daemon=True),
    ]
    for h in hilos:
        h.start()
    (carpeta / "bruto" / "t0.txt").write_text(f"{t0:.3f}\n{a.rampa}\n{a.duracion}\n")
    print(f"carga en marcha: t0 = {time.strftime('%H:%M:%S', time.localtime(t0))}", flush=True)
    for h in hijos:
        h.join()
    parar.set()
    for h in hilos:
        h.join(timeout=40)
    print(f"terminado en {time.time() - t0:.0f} s; resumen:", flush=True)
    from generador import analisis

    analisis.main([str(carpeta)])


if __name__ == "__main__":
    main()
