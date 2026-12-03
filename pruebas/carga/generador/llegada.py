"""Llegada masiva a una preventa (V01 §4.2): CA-RNF-REN-06-1, CA-RNF-ESP-02-1, CA-RNF-FIA-03-1
y, de paso, RN-40, RNF-ESP-03, ESP-04 y ESP-05.

    uv run python -m generador.llegada --salida ../../docs/evidencias/carga/<fecha>-llegada-masiva
    uv run python -m generador.llegada --humo --salida /tmp/llegada-humo   # 400 usuarios, 2 procesos
    uv run python -m generador.llegada --analizar <carpeta>                 # solo recalcular

Qué hace:
1. `POST /api/prueba/reinicio {escenario: "carga"}` (salvo `--sin-reiniciar`): la preventa de
   `titicaca` (ritmo 500/min, cupo 2 000) abre 2 min después (V03 §3.7).
2. Pide las sesiones. Si para entonces faltan menos de `--previa` s para abrir, mueve la
   apertura con `PATCH /admin/preventas/{id}` (RF-GER-10, como gerente): pedir 20 000 sesiones
   puede tardar más de 2 min y los 5 000 de la sala previa deben llegar **antes** (duda 114).
3. Llegadas: `--previos` usuarios repartidos en los `--previa` s antes de abrir; el resto en
   los 60 s siguientes, con el 40 % del total en los primeros 10 s (duda 114). Cada usuario
   sigue las reglas del cliente de E07 §5 (con hasta 5 reintentos automáticos) y, al ser
   admitido, hace el recorrido de compra de 4.1 en una función de la preventa.
4. En paralelo: `GET /api/prueba/fila/{ambito}` y `GET /filas/{ambito}/estado` cada 1 s;
   `PUT …/ritmo` a 300/min en el minuto 5; 1 000 peticiones intercaladas al mapa y a apartar
   con clientes **sin** pase.
5. Termina al agotarse la preventa o a los `--duracion-max` s. Escribe `llegada.json` y
   `llegada.md` con cada criterio (cumple / no cumple) y corre el análisis general.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import multiprocessing as mp
import random
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import aiohttp

from generador import config
from generador.analisis import leer
from generador.__main__ import _guardar_configuracion, _muestrear_cpu, _muestrear_docker, pedir_sesiones
from generador.proceso import ejecutar


# --- utilidades HTTP (proceso principal) -----------------------------------------------------
class Cliente:
    """Peticiones del proceso principal (apoyo, gerente, sondas) con aiohttp."""

    def __init__(self, s: aiohttp.ClientSession, cookies: str = "", csrf: str = "") -> None:
        self.s, self.cookies, self.csrf = s, cookies, csrf

    async def pedir(self, metodo: str, url: str, **kw: Any) -> tuple[int, Any]:
        h = {"Origin": config.BASE, "Accept": "application/json", **kw.pop("headers", {})}
        if self.cookies:
            h["Cookie"] = self.cookies
        if self.csrf and metodo != "GET":
            h["X-KC-CSRF"] = self.csrf
        async with self.s.request(metodo, url, headers=h, timeout=aiohttp.ClientTimeout(total=60), **kw) as r:
            cuerpo = await r.read()
            try:
                return r.status, json.loads(cuerpo) if cuerpo else None
            except ValueError:
                return r.status, None


def _limpiar(valor: str, nombre: str) -> str:
    valor = (valor or "").strip()
    return (valor.split("=", 1)[1] if valor.startswith(f"{nombre}=") else valor).split(";", 1)[0]


def _cliente_de(s: aiohttp.ClientSession, sesion: dict[str, Any]) -> Cliente:
    c, x = _limpiar(sesion["cookie_sesion"], "kc_sesion"), _limpiar(sesion.get("csrf", ""), "kc_csrf")
    return Cliente(s, f"kc_sesion={c}; kc_csrf={x}", x)


APOYO = {"X-KC-Clave-Prueba": ""}


async def _preparar(a: argparse.Namespace, carpeta: Path) -> dict[str, Any]:
    APOYO["X-KC-Clave-Prueba"] = config.clave_prueba()
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=config.contexto_tls())) as s:
        apoyo = Cliente(s)
        if not a.sin_reiniciar:
            st, _ = await apoyo.pedir("POST", f"{config.PRUEBA}/reinicio", json={"escenario": "carga"}, headers=APOYO)
            if st != 200:
                raise SystemExit(f"reinicio carga -> {st}")
            print("escenario carga reiniciado", flush=True)
        st, g = await apoyo.pedir("POST", f"{config.PRUEBA}/sesiones-personal", json={"correo": "gerente1@prueba.kuntur"},
                                  headers=APOYO)
        if st != 200:
            raise SystemExit(f"sesion de gerente -> {st} {g}")
        ger = _cliente_de(s, g)
        st, lista = await ger.pedir("GET", f"{config.API}/admin/preventas")
        preventas = (lista or {}).get("items", lista) if isinstance(lista, (dict, list)) else []
        candidatas = [p for p in preventas if p.get("estado") in ("programada", "abierta")]
        if not candidatas:
            raise SystemExit(f"no hay preventa programada en el escenario carga: {str(lista)[:300]}")
        pv = max(candidatas, key=lambda p: len(p.get("funcion_ids") or []))
        fids = [str(f) for f in (pv.get("funcion_ids") or [])]
        funciones = []
        for fid in fids:
            st, d = await apoyo.pedir("GET", f"{config.API}/funciones/{fid}")
            if st == 200 and d:
                funciones.append({"id": d["id"], "ambito_fila": d.get("ambito_fila")})
        ambito = str(funciones[0]["ambito_fila"])
        return {"preventa": pv, "ambito": ambito, "funciones": funciones, "gerente": g}


async def _reprogramar_si_hace_falta(datos: dict[str, Any], previa: float) -> float:
    """Devuelve `abre_en` (epoch). Si falta poco, la mueve a ahora + previa + 30 s."""
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=config.contexto_tls())) as s:
        st, e = await Cliente(s).pedir("GET", f"{config.API}/filas/{datos['ambito']}/estado")
        abre = datetime.fromisoformat(e["abre_en"]).timestamp() if e and e.get("abre_en") else time.time()
        if abre - time.time() >= previa + 20:
            return abre
        nuevo = time.time() + previa + 30
        ger = _cliente_de(s, datos["gerente"])
        iso = datetime.fromtimestamp(nuevo).astimezone().isoformat()
        st, r = await ger.pedir("PATCH", f"{config.API}/admin/preventas/{datos['preventa']['id']}", json={"inicia_en": iso})
        if st != 200:
            raise SystemExit(f"no se pudo mover la apertura (PATCH preventa -> {st} {r}); vuelva a correr sin pedir tantas sesiones")
        print(f"apertura movida a {iso} (las sesiones tardaron)", flush=True)
        return nuevo


def _programar(a: argparse.Namespace, abre: float) -> tuple[float, list[float]]:
    """Instantes de llegada (epoch). Previos: uniformes en la previa. Despues: 40 % del total en
    los primeros 10 s y el resto en los 50 s siguientes."""
    inicio = abre - a.previa
    t: list[float] = [inicio + random.uniform(0, a.previa - 5) for _ in range(a.previos)]
    despues = a.usuarios - a.previos
    rafaga = min(despues, int(round(0.4 * a.usuarios)))
    t += [abre + random.uniform(0, 10) for _ in range(rafaga)]
    t += [abre + random.uniform(10, 60) for _ in range(despues - rafaga)]
    t.sort()
    return inicio, t


# --- monitores (hilo propio) ---------------------------------------------------------------
async def _monitores(datos: dict[str, Any], abre: float, carpeta: Path, a: argparse.Namespace,
                     sin_pase: list[dict[str, Any]], parar: threading.Event) -> None:
    ambito = datos["ambito"]
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=config.contexto_tls(), limit=50)) as s:
        apoyo = Cliente(s)

        async def fila() -> None:
            with open(carpeta / "muestras_fila.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["t", "interno_estado", "en_espera", "activos", "previa", "admitidos_hasta", "seq",
                            "publico_estado", "publico_admitidos_hasta", "ritmo_por_min", "en_pausa", "generado_en", "http"])
                while not parar.is_set():
                    t = time.time()
                    try:
                        _, i = await apoyo.pedir("GET", f"{config.PRUEBA}/fila/{ambito}", headers=APOYO)
                        st, p = await apoyo.pedir("GET", f"{config.API}/filas/{ambito}/estado")
                    except (aiohttp.ClientError, asyncio.TimeoutError):
                        i, p, st = {}, {}, 0
                    i, p = i or {}, p or {}
                    w.writerow([f"{t:.3f}", i.get("estado"), i.get("en_espera"), i.get("activos"), i.get("previa"),
                                i.get("admitidos_hasta"), i.get("seq"), p.get("estado"), p.get("admitidos_hasta"),
                                p.get("ritmo_por_min"), p.get("en_pausa"), p.get("generado_en"), st])
                    f.flush()
                    await asyncio.sleep(max(0.0, 1.0 - (time.time() - t)))

        async def ritmo() -> None:
            espera = abre + a.cambio_ritmo_s - time.time()
            if espera > 0:
                await asyncio.sleep(espera)
            if parar.is_set():
                return
            ger = _cliente_de(s, datos["gerente"])
            t = time.time()
            st, r = await ger.pedir("PUT", f"{config.API}/admin/preventas/{datos['preventa']['id']}/ritmo",
                                    json={"ritmo_admision_por_min": a.ritmo_nuevo})
            visto = None
            limite = time.time() + 10
            while time.time() < limite:
                _, p = await apoyo.pedir("GET", f"{config.API}/filas/{ambito}/estado")
                if p and int(p.get("ritmo_por_min") or 0) == a.ritmo_nuevo:
                    visto = time.time()
                    break
                await asyncio.sleep(0.1)
            (carpeta / "cambio_ritmo.json").write_text(json.dumps(
                {"t_pedido": t, "http": st, "respuesta": r, "t_visto_en_estado": visto,
                 "efectivo_en_s": None if visto is None else round(visto - t, 3), "ritmo_nuevo": a.ritmo_nuevo}))

        async def sin_pase_intercalado() -> None:
            """1 000 peticiones al mapa y a apartar de clientes sin pase (ESP-05), repartidas en los
            primeros 10 min tras abrir."""
            espera = abre - time.time()
            if espera > 0:
                await asyncio.sleep(espera)
            fids = [f["id"] for f in datos["funciones"]]
            with open(carpeta / "sin_pase.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["t", "ruta", "http", "codigo"])
                for k in range(a.sin_pase):
                    if parar.is_set():
                        break
                    c = _cliente_de(s, sin_pase[k % len(sin_pase)])
                    fid = random.choice(fids)
                    if k % 2 == 0:
                        ruta, (st, r) = "GET mapa", await c.pedir("GET", f"{config.API}/funciones/{fid}/mapa")
                    else:
                        ruta, (st, r) = "POST apartados", await c.pedir(
                            "POST", f"{config.API}/apartados", json={"funcion_id": fid, "asiento_ids": [str(uuid.uuid4())]})
                    w.writerow([f"{time.time():.3f}", ruta, st, (r or {}).get("codigo") if isinstance(r, dict) else ""])
                    await asyncio.sleep(600 / max(a.sin_pase, 1))

        await asyncio.gather(fila(), ritmo(), sin_pase_intercalado(), return_exceptions=True)


# --- principal --------------------------------------------------------------------------------
def correr(a: argparse.Namespace) -> Path:
    carpeta: Path = a.salida.resolve()
    (carpeta / "bruto").mkdir(parents=True, exist_ok=True)
    _guardar_configuracion(carpeta, a, a.usuarios)
    datos = asyncio.run(_preparar(a, carpeta))
    print(f"preventa {datos['preventa']['id']}: {len(datos['funciones'])} funciones, ambito {datos['ambito']}", flush=True)
    t = time.time()
    sesiones = asyncio.run(pedir_sesiones(a.usuarios + a.sin_pase_cuentas, a.primera_cuenta))
    print(f"  {len(sesiones)} sesiones en {time.time() - t:.0f} s", flush=True)
    usuarios, sin_pase = sesiones[: a.usuarios], sesiones[a.usuarios:]
    abre = asyncio.run(_reprogramar_si_hace_falta(datos, a.previa))
    inicio, llegadas = _programar(a, abre)
    (carpeta / "bruto" / "t0.txt").write_text(f"{inicio:.3f}\n{a.previa}\n{a.duracion_max}\n{abre:.3f}\n")
    (carpeta / "preventa.json").write_text(json.dumps({k: v for k, v in datos.items() if k != "gerente"}, indent=2, default=str))

    reparto: list[list[tuple[float, int, str, dict[str, Any]]]] = [[] for _ in range(a.procesos)]
    for i, (instante, sesion) in enumerate(zip(llegadas, usuarios, strict=True)):
        fase = "previa" if instante < abre else "apertura"
        reparto[i % a.procesos].append((instante - inicio, a.primera_cuenta + i, fase, sesion))
    opciones = {"ambito": datos["ambito"], "funciones": datos["funciones"], "espera_max": a.duracion_max}
    ctx = mp.get_context("spawn")
    hijos = [ctx.Process(target=ejecutar, args=(i, reparto[i], inicio, str(carpeta / "bruto"), a.escala,
                                                a.duracion_max + 600, True, opciones)) for i in range(a.procesos)]
    for h in hijos:
        h.start()
    parar = threading.Event()
    mon = threading.Thread(target=lambda: asyncio.run(_monitores(datos, abre, carpeta, a, sin_pase, parar)), daemon=True)
    dock = threading.Thread(target=_muestrear_docker, args=(carpeta / "bruto", parar, 5.0), daemon=True)
    # V01 §4.2: se registra la CPU del generador (si pasa de 80 % se repite en otra maquina; duda 402)
    cpu = threading.Thread(target=_muestrear_cpu, args=(hijos, carpeta / "bruto", parar), daemon=True)
    mon.start()
    dock.start()
    cpu.start()
    print(f"llegadas desde {time.strftime('%H:%M:%S', time.localtime(inicio))}; abre {time.strftime('%H:%M:%S', time.localtime(abre))}", flush=True)
    for h in hijos:
        h.join()
    parar.set()
    mon.join(timeout=30)
    dock.join(timeout=40)
    cpu.join(timeout=10)
    return carpeta


# --- análisis ----------------------------------------------------------------------------------
def spearman(x: list[float], y: list[float]) -> float | None:
    n = len(x)
    if n < 3:
        return None

    def rangos(v: list[float]) -> list[float]:
        orden = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[orden[j + 1]] == v[orden[i]]:
                j += 1
            for k in range(i, j + 1):
                r[orden[k]] = (i + j) / 2
            i = j + 1
        return r

    rx, ry = rangos(x), rangos(y)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (vx * vy) if vx and vy else None


def analizar(carpeta: Path) -> dict[str, Any]:
    t_txt = (carpeta / "bruto" / "t0.txt").read_text().split()
    abre = float(t_txt[3])
    conf = json.loads((carpeta / "configuracion.json").read_text())["argumentos"]
    ritmo_inicial = float(conf.get("ritmo_inicial", 500))
    ritmo_nuevo = float(conf.get("ritmo_nuevo", 300))
    cambio_s = float(conf.get("cambio_ritmo_s", 300))
    tur = leer(carpeta, "turnos")
    pet = leer(carpeta, "peticiones")
    mue = list(csv.DictReader(open(carpeta / "muestras_fila.csv"))) if (carpeta / "muestras_fila.csv").exists() else []
    r: dict[str, Any] = {}

    # REN-06: errores visibles y activos simultaneos
    visibles = [t for t in tur if t["error_visible"]]
    activos = [int(m["activos"]) for m in mue if m["activos"] not in ("", "None")]
    r["REN-06 errores visibles (= 0)"] = {"valor": len(visibles), "cumple": len(visibles) == 0}
    r["REN-06 activos maximos (<= 2000)"] = {"valor": max(activos, default=None), "cumple": bool(activos) and max(activos) <= 2000}

    # ESP-02: admisiones por minuto (ventanas de 60 s con espera y cupo) y cambio de ritmo
    def admitidos(m: dict[str, str]) -> int | None:
        v = m["admitidos_hasta"] or m["publico_admitidos_hasta"]
        return int(float(v)) if v not in ("", "None") else None

    # "mientras hay espera y cupo" (V01 §4.2): con los activos en `max_activos` solo se admite lo
    # que se libera, y esa ventana no mide el ritmo (duda 403).
    pv_json = carpeta / "preventa.json"
    pv = json.loads(pv_json.read_text()).get("preventa", {}) if pv_json.exists() else {}
    max_activos = int(pv.get("max_activos") or 2000)  # E02 §12 `fila_max_activos`

    def con_cupo(m: dict[str, str]) -> bool:
        return m["activos"] in ("", "None") or int(m["activos"]) < max_activos

    ventanas = []
    t_cambio = abre + cambio_s
    cambio = json.loads((carpeta / "cambio_ritmo.json").read_text()) if (carpeta / "cambio_ritmo.json").exists() else {}
    if cambio.get("t_pedido"):
        t_cambio = float(cambio["t_pedido"])
    k = 0
    while True:
        a, b = abre + 60 * k, abre + 60 * (k + 1)
        fs = [m for m in mue if a <= float(m["t"]) < b and admitidos(m) is not None]
        if not fs:
            break
        con_espera = all(int(m["en_espera"] or 0) > 0 for m in fs if m["en_espera"] not in ("", "None"))
        sin_pausa = not any(m["en_pausa"] == "True" for m in fs)
        if a < t_cambio < b:
            k += 1
            continue  # el minuto del cambio no se mide
        esperado = ritmo_nuevo if a >= t_cambio else ritmo_inicial
        delta = (admitidos(fs[-1]) or 0) - (admitidos(fs[0]) or 0)
        por_min = delta * 60 / max(float(fs[-1]["t"]) - float(fs[0]["t"]), 1)
        cupo = all(con_cupo(m) for m in fs)
        medible = con_espera and sin_pausa and cupo
        ventanas.append({"minuto": k, "esperado": esperado, "admitidos_por_min": round(por_min, 1), "medible": medible,
                         "con_cupo": cupo, "cumple": (abs(por_min - esperado) <= 0.1 * esperado) if medible else None})
        k += 1
    medibles = [v for v in ventanas if v["medible"]]
    r["ESP-02 admisiones por minuto (± 10 %)"] = {"ventanas": ventanas,
                                                  "cumple": bool(medibles) and all(v["cumple"] for v in medibles)}
    ef = cambio.get("efectivo_en_s")
    r["ESP-02 cambio de ritmo efectivo (<= 2 s)"] = {"valor": ef, "cumple": ef is not None and ef <= 2.0}

    # RN-40: orden
    def ordinales(fase: str) -> tuple[list[float], list[float]]:
        filas = [t for t in tur if t["ordinal"] not in ("", "None") and ((float(t["llegada"]) < abre) == (fase == "previa"))]
        return [float(t["llegada"]) for t in filas], [float(t["ordinal"]) for t in filas]

    x, y = ordinales("apertura")
    rho_desp = spearman(x, y)
    x, y = ordinales("previa")
    rho_prev = spearman(x, y)
    r["RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99)"] = {
        "valor": rho_desp, "cumple": rho_desp is not None and rho_desp >= 0.99}
    r["RN-40 sala previa: orden aleatorio (|rho| < 0,05)"] = {"valor": rho_prev, "cumple": rho_prev is not None and abs(rho_prev) < 0.05}

    # ESP-03: frescura
    huecos = [float(t["max_hueco_estado_s"]) for t in tur if t["max_hueco_estado_s"]]
    r["ESP-03 estado nuevo cada <= 30 s"] = {"valor": max(huecos, default=None), "cumple": not huecos or max(huecos) <= 30}

    # ESP-05: sin pase
    sp = list(csv.DictReader(open(carpeta / "sin_pase.csv"))) if (carpeta / "sin_pase.csv").exists() else []
    bien = sum(1 for s in sp if s["http"] == "403" and s["codigo"] == "PASE_REQUERIDO")
    r["ESP-05 sin pase: 100 % PASE_REQUERIDO"] = {"valor": f"{bien}/{len(sp)}", "cumple": bool(sp) and bien == len(sp)}

    # ESP-04: agotado visible en <= 10 s
    t_agotada = next((float(m["t"]) for m in mue if "agotada" in (m["interno_estado"], m["publico_estado"])), None)
    vistos = [float(t["t_agotada"]) - t_agotada for t in tur if t["t_agotada"] and t_agotada]
    r["ESP-04 aviso de agotado (<= 10 s)"] = {"agotada_en": t_agotada, "max_s": max(vistos, default=None),
                                             "cumple": None if t_agotada is None else (not vistos or max(vistos) <= 10)}

    # FIA-03-1: disponibilidad en la ventana (desde 15 min antes de abrir hasta 60 min despues)
    ventana = [p for p in pet if abre - 900 <= float(p["t"]) <= abre + 3600]
    cinco = sum(1 for p in ventana if p["clase"] == "5xx")
    disp = 100 * (1 - cinco / len(ventana)) if ventana else None
    r["FIA-03-1 peticiones sin 5xx (>= 99,9 %)"] = {"valor": disp, "cumple": disp is not None and disp >= 99.9}

    (carpeta / "llegada.json").write_text(json.dumps(r, indent=2, ensure_ascii=False))
    lineas = ["# Llegada masiva (V01 §4.2)", "", "| Criterio | Valor | Cumple |", "|---|---|---|"]
    for nombre, v in r.items():
        valor = v.get("valor", v.get("max_s", ""))
        if "ventanas" in v:  # una celda con todas las ventanas (antes quedaba vacia; duda 403)
            valor = "; ".join(
                f"min {w['minuto']}: {w['admitidos_por_min']}/{w['esperado']:g} "
                + ("cumple" if w["cumple"] else "no" if w["medible"] else ("sin cupo" if not w["con_cupo"] else "no medible"))
                for w in v["ventanas"]) or "sin ventanas"
        lineas.append(f"| {nombre.replace('|', chr(92) + '|')} | {valor if not isinstance(valor, float) else round(valor, 4)} | "
                      f"{'si' if v['cumple'] else ('no' if v['cumple'] is False else 'sin dato')} |")
    cpu_f = carpeta / "bruto" / "cpu_generador.csv"
    if cpu_f.exists():
        por_proceso: dict[str, float] = {}
        for muestra in csv.DictReader(open(cpu_f, newline="")):
            proceso = muestra["proceso"]
            por_proceso[proceso] = max(por_proceso.get(proceso, 0.0), float(muestra["cpu_pct_de_un_nucleo"]))
        supera = any(v > 80 for v in por_proceso.values())
        lineas += ["", f"CPU del generador (máximo por proceso, % de un núcleo): "
                   f"{', '.join(f'{k}: {v:.0f}' for k, v in sorted(por_proceso.items())) or 'sin muestras'}."
                   + (" **Pasa de 80 %: repetir con el generador en otra máquina (V01 §4.2).**" if supera else "")]
    else:
        lineas += ["", "CPU del generador: sin `bruto/cpu_generador.csv`."]
    lineas += ["", "Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que"
               " las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`)."]
    (carpeta / "llegada.md").write_text("\n".join(lineas) + "\n")
    return r


def main() -> None:
    p = argparse.ArgumentParser(prog="generador.llegada", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--salida", type=Path)
    p.add_argument("--analizar", type=Path, help="solo recalcular el analisis de una corrida")
    p.add_argument("--usuarios", type=int, default=20000)
    p.add_argument("--previos", type=int, default=5000)
    p.add_argument("--previa", type=float, default=60.0, help="s antes de abrir en que llegan los previos")
    p.add_argument("--procesos", type=int, default=4)
    p.add_argument("--escala", type=float, default=1.0)
    p.add_argument("--ritmo-inicial", type=float, default=500)
    p.add_argument("--cambio-ritmo-s", type=float, default=300.0)
    p.add_argument("--ritmo-nuevo", type=int, default=300)
    p.add_argument("--sin-pase", type=int, default=1000)
    p.add_argument("--sin-pase-cuentas", type=int, default=50)
    p.add_argument("--duracion-max", type=float, default=1200.0)
    p.add_argument("--primera-cuenta", type=int, default=1)
    p.add_argument("--sin-reiniciar", action="store_true")
    p.add_argument("--humo", action="store_true", help="400 usuarios (100 previos), 2 procesos, cambio de ritmo al minuto 2")
    a = p.parse_args()
    if a.analizar:
        print(json.dumps(analizar(a.analizar), indent=2, ensure_ascii=False))
        return
    if not a.salida:
        p.error("falta --salida")
    if a.humo:
        a.usuarios, a.previos, a.procesos, a.escala, a.cambio_ritmo_s, a.sin_pase = 400, 100, 2, 0.1, 120.0, 40
        a.duracion_max = 400.0
    carpeta = correr(a)
    from generador import analisis

    analisis.main([str(carpeta)])
    print(json.dumps(analizar(carpeta), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
