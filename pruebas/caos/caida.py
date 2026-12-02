"""Caída de componentes bajo carga: prueba 4.5 de V01 y las de V01 §5 (CA-RNF-FIA-05-1,
CA-RNF-FIA-07-1, CA-RNF-FIA-03-2, CA-RNF-FIA-01-3).

    cd pruebas && uv run python -m caos.caida caida            --salida ../docs/evidencias/carga/<fecha>-caida
    cd pruebas && uv run python -m caos.caida db               --salida ../docs/evidencias/carga/<fecha>-caos-db
    cd pruebas && uv run python -m caos.caida simulador-lento  --salida ../docs/evidencias/carga/<fecha>-caos-simulador-lento
    cd pruebas && uv run python -m caos.caida caida --humo     --salida /tmp/caida-humo   # minutos -> 10 s

Corre el generador de 4.1 (`pruebas/carga`, `--tasa 500 --duracion 900`) con el perfil de
carga y, a la hora indicada **desde el inicio del régimen**, actúa sobre los contenedores:

| Escenario | Minuto | Acción (V01 §4.5 y §5) |
|---|---|---|
| `caida` | 4 | `docker compose kill api-2` |
| | 7 | `docker compose start api-2` |
| | 9 | `docker compose kill worker`; 60 s después `start` |
| | 12 | `docker compose pause redis`; 20 s después `unpause` |
| `db` | 5 | `docker compose restart db` (ventana de errores ≤ 30 s) |
| `simulador-lento` | 2 | simulador `lenta` con 5 000 ms hasta el final |

Mientras tanto, una sonda sintética pide `GET /salud/listo` cada 10 s (CA-RNF-FIA-03-2,
S-39). Al terminar escribe `caos.json` y `caos.md` con:
- la ventana de degradación tras cada acción (segundos hasta que los errores por segundo
  vuelven a < 1 %; meta ≤ 30 s, se reporta aparte);
- los umbrales de 4.1 sobre toda la prueba (los evalúa `generador.analisis`);
- **0 compras `completada` perdidas**: toda compra que el generador vio `completada` existe y
  está `completada` (SQL de solo lectura, como `make invariantes`);
- invariantes (INV-01 a INV-03 en especial, FIA-01-3) y cuadre de dinero;
- disponibilidad de la sonda (≥ 99,5 %);
- para `simulador-lento`: cuántos pagos recibieron `PASARELA_NO_DISPONIBLE` (el cortacircuitos
  no debe abrirse por lentitud) y cuántos apartados vencieron.

No corre en `make probar-aceptacion`. Necesita el perfil de carga (`docker-compose.carga.yml`).
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import httpx

from kc import config

CARGA = config.RAIZ_REPO / "pruebas" / "carga"
COMPOSE = ["docker", "compose"]

ACCIONES: dict[str, list[tuple[float, str, list[list[str]], float]]] = {
    # (minuto del regimen, nombre, comandos, segundos hasta el segundo comando)
    "caida": [
        (4, "kill api-2", [["kill", "api-2"]], 0),
        (7, "start api-2", [["start", "api-2"]], 0),
        (9, "kill worker 60 s", [["kill", "worker"], ["start", "worker"]], 60),
        (12, "pause redis 20 s", [["pause", "redis"], ["unpause", "redis"]], 20),
    ],
    "db": [(5, "restart db", [["restart", "db"]], 0)],
    "simulador-lento": [(2, "simulador lenta 5000 ms", [], 0)],
}


def _docker(args: list[str]) -> str:
    r = subprocess.run(COMPOSE + args, cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=180)
    return (r.stdout + r.stderr).strip()


def _sonda(carpeta: Path, parar: threading.Event) -> None:
    """CA-RNF-FIA-03-2: `GET /salud/listo` cada 10 s."""
    with httpx.Client(verify=config.verificar_tls(), timeout=5.0) as h, open(carpeta / "sonda.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "http", "ms"])
        while not parar.is_set():
            t = time.time()
            try:
                r = h.get(f"{config.API}/salud/listo")
                w.writerow([f"{t:.3f}", r.status_code, f"{(time.time() - t) * 1000:.1f}"])
            except httpx.HTTPError:
                w.writerow([f"{t:.3f}", 0, ""])
            f.flush()
            parar.wait(max(0.0, 10.0 - (time.time() - t)))


def _accionar(escenario: str, inicio_regimen: float, escala: float, carpeta: Path, parar: threading.Event) -> None:
    registro = carpeta / "acciones.jsonl"
    for minuto, nombre, comandos, pausa in ACCIONES[escenario]:
        espera = inicio_regimen + minuto * 60 * escala - time.time()
        if espera > 0 and parar.wait(espera):
            return
        t = time.time()
        salida = []
        if escenario == "simulador-lento":
            r = httpx.post(f"{config.SIMULADOR}/control/fallas",
                           json={"alcance": "pasarela", "modo": "lenta", "demora_ms": 5000}, timeout=10)
            salida.append(f"{r.status_code} {r.text[:200]}")
        else:
            salida.append(_docker(comandos[0]))
            if len(comandos) > 1:
                parar.wait(pausa * escala)
                salida.append(_docker(comandos[1]))
        with open(registro, "a") as f:
            f.write(json.dumps({"t": t, "minuto": minuto, "accion": nombre, "salida": salida}) + "\n")
        print(f"[{time.strftime('%H:%M:%S')}] {nombre}", flush=True)


def _leer(carpeta: Path, nombre: str) -> list[dict[str, str]]:
    filas: list[dict[str, str]] = []
    for p in sorted((carpeta / "bruto").glob(f"{nombre}-*.csv")):
        with open(p, newline="") as f:
            filas.extend(csv.DictReader(f))
    return filas


def _ventanas_de_degradacion(pet: list[dict[str, str]], acciones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    por_seg: dict[int, Counter[str]] = defaultdict(Counter)
    for p in pet:
        por_seg[int(float(p["t"]))][p["clase"]] += 1
    errores = {"5xx", "tiempo_agotado", "conexion", "429"}
    salida = []
    for a in acciones:
        t0 = int(a["t"])
        ultimo_malo = None
        for s in range(t0, t0 + 300):
            c = por_seg.get(s)
            if not c:
                continue
            n = sum(c.values())
            if sum(c[e] for e in errores) / n >= 0.01:
                ultimo_malo = s
        ventana = None if ultimo_malo is None else ultimo_malo - t0 + 1
        salida.append({"accion": a["accion"], "ventana_s": ventana or 0, "cumple_30_s": (ventana or 0) <= 30})
    return salida


def _completadas_perdidas(rec: list[dict[str, str]]) -> dict[str, Any]:
    from kc.sql import filas

    vistas = [r["compra_id"] for r in rec if r.get("resultado") == "completada" and r.get("compra_id")]
    perdidas: list[str] = []
    for i in range(0, len(vistas), 500):
        lote = vistas[i:i + 500]
        lista = ",".join(f"'{x}'" for x in lote)
        ok = {f[0] for f in filas(f"SELECT id::text FROM compra WHERE estado = 'completada' AND id IN ({lista})")}
        perdidas += [x for x in lote if x not in ok]
    return {"vistas_completadas": len(vistas), "perdidas": len(perdidas), "ejemplos": perdidas[:10],
            "cumple": len(perdidas) == 0 and len(vistas) > 0}


def analizar(carpeta: Path, escenario: str) -> dict[str, Any]:
    pet, rec = _leer(carpeta, "peticiones"), _leer(carpeta, "recorridos")
    acciones = [json.loads(l) for l in (carpeta / "acciones.jsonl").read_text().splitlines()] \
        if (carpeta / "acciones.jsonl").exists() else []
    sonda = list(csv.DictReader(open(carpeta / "sonda.csv"))) if (carpeta / "sonda.csv").exists() else []
    ok_sonda = sum(1 for s in sonda if s["http"] == "200")
    with httpx.Client(base_url=config.PRUEBA, verify=config.verificar_tls(), timeout=120,
                      headers={"X-KC-Clave-Prueba": config.clave_prueba()}) as apoyo:
        inv = apoyo.get("/invariantes").json()
        cuadre = apoyo.get("/cuadre-dinero").json()
    resumen = json.loads((carpeta / "resumen.json").read_text()) if (carpeta / "resumen.json").exists() else {}
    r: dict[str, Any] = {
        "escenario": escenario,
        "acciones": acciones,
        "ventanas_de_degradacion (<= 30 s)": _ventanas_de_degradacion(pet, acciones),
        "FIA-07/FIA-05 completadas perdidas (= 0)": _completadas_perdidas(rec),
        "FIA-01-3 invariantes": {"ok": inv.get("ok"), "violaciones": [v.get("id") for v in inv.get("violaciones", [])]},
        "FIA-02 cuadre de dinero": {"ok": cuadre.get("ok"), "cobros_sin_destino": len(cuadre.get("cobros_sin_destino", []))},
        "FIA-03-2 sonda sintetica (>= 99,5 %)": {
            "muestras": len(sonda), "disponibilidad_pct": round(100 * ok_sonda / len(sonda), 3) if sonda else None,
            "cumple": bool(sonda) and ok_sonda / len(sonda) >= 0.995},
        "umbrales de 4.1 (generador.analisis)": resumen.get("umbrales") or resumen.get("criterios"),
    }
    if escenario == "simulador-lento":
        codigos = Counter(p["codigo"] for p in pet if p["ruta"] == "POST /compras/{id}/pagos")
        r["cortacircuitos abierto por lentitud (PASARELA_NO_DISPONIBLE = 0)"] = {
            "valor": codigos.get("PASARELA_NO_DISPONIBLE", 0), "cumple": codigos.get("PASARELA_NO_DISPONIBLE", 0) == 0}
        r["apartados vencidos durante el pago (APARTADO_VENCIDO)"] = codigos.get("APARTADO_VENCIDO", 0)
    (carpeta / "caos.json").write_text(json.dumps(r, indent=2, ensure_ascii=False, default=str))
    lineas = [f"# Caos: {escenario}", ""]
    for k, v in r.items():
        lineas += [f"## {k}", "", "```json", json.dumps(v, indent=2, ensure_ascii=False, default=str), "```", ""]
    (carpeta / "caos.md").write_text("\n".join(lineas))
    return r


def main() -> None:
    p = argparse.ArgumentParser(prog="caos.caida", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("escenario", choices=sorted(ACCIONES))
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--humo", action="store_true", help="generador --humo y minutos de 10 s")
    p.add_argument("--sin-perfil-de-carga", action="store_true", help="no levantar docker-compose.carga.yml")
    p.add_argument("--solo-analizar", action="store_true")
    a = p.parse_args()
    carpeta = a.salida.resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    if a.solo_analizar:
        print(json.dumps(analizar(carpeta, a.escenario), indent=2, ensure_ascii=False, default=str))
        return
    if not a.sin_perfil_de_carga:
        print(_docker(["-f", "docker-compose.yml", "-f", "docker-compose.carga.yml", "up", "-d", "--wait"]))
        print(_docker(["restart", "proxy"]))
    escala = 1 / 6 if a.humo else 1.0
    with httpx.Client(base_url=config.PRUEBA, verify=config.verificar_tls(), timeout=300,
                      headers={"X-KC-Clave-Prueba": config.clave_prueba()}) as apoyo:
        assert apoyo.post("/reinicio", json={"escenario": "carga"}).status_code == 200
    generador = ["uv", "run", "python", "-m", "generador", "--salida", str(carpeta)] + (["--humo"] if a.humo else [])
    proc = subprocess.Popen(generador, cwd=CARGA)
    parar = threading.Event()
    sonda = threading.Thread(target=_sonda, args=(carpeta, parar), daemon=True)
    sonda.start()
    t0_txt = carpeta / "bruto" / "t0.txt"
    while not t0_txt.exists() and proc.poll() is None:
        time.sleep(1)
    if proc.poll() is not None:
        sys.exit(f"el generador termino antes de empezar (salida {proc.returncode})")
    t0, rampa = (float(x) for x in t0_txt.read_text().split()[:2])
    accion = threading.Thread(target=_accionar, args=(a.escenario, t0 + rampa, escala, carpeta, parar), daemon=True)
    accion.start()
    try:
        proc.wait()
    finally:
        parar.set()
        accion.join(timeout=120)
        sonda.join(timeout=15)
        # Dejar todo como estaba aunque se corte a mitad.
        for c in (["start", "api-2"], ["start", "worker"], ["unpause", "redis"]):
            _docker(c)
        httpx.post(f"{config.SIMULADOR}/control/fallas", json={"alcance": "pasarela", "modo": "ninguna"}, timeout=10)
    print(json.dumps(analizar(carpeta, a.escenario), indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
