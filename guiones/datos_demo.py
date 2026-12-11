# ruff: noqa: S311
# S311: el azar solo elige funciones y butacas de ejemplo.
"""Llena `demo` (la nube) con ventas de taquilla para la presentacion (T-055).

`datos_presentacion.py` no sirve en la nube: usa `/api/prueba/*`, que en `demo` no existe (CS-35).
Este guion hace lo que haria un cajero: entra de verdad (contrasena y TOTP), abre un turno y vende
entradas con los mismos `POST /apartados`, `/compras` y `/compras/{id}/pagos` que la web, con
efectivo, Yape y tarjeta del simulador, en funciones distintas de Los Olivos. Al final cierra el
turno contando lo esperado, para que en la presentacion abras uno nuevo.

Uso (desde la raiz del repositorio; el correo es el de una cuenta `cajero` de demo)::

    cd pruebas && uv run python ../guiones/datos_demo.py [--ventas 24]

Pide la contrasena (oculta) y el codigo TOTP de 6 digitos de tu app. No guarda nada. La clave
publica de la pasarela se lee de ``~/.config/kuntur-demo/llaves.env``.
"""

from __future__ import annotations

import argparse
import getpass
import os
import random
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "pruebas"))

# Antes de importar `kc`: sus direcciones se leen del entorno al importarlo.
os.environ.setdefault("KC_URL_PUBLICA", "https://kuntur-demo.pages.dev")
os.environ.setdefault("KC_URL_SIMULADOR", os.environ["KC_URL_PUBLICA"].rstrip("/") + "/simulador")
os.environ.setdefault(
    "KC_CA_RAIZ", "/etc/ssl/certs/ca-certificates.crt"
)  # certificado real, no mkcert


def _clave_publica() -> None:
    if os.environ.get("KC_PASARELA_CLAVE_PUBLICA"):
        return
    llaves = Path(os.environ.get("KC_LLAVES_DEMO", Path.home() / ".config/kuntur-demo/llaves.env"))
    for linea in llaves.read_text(encoding="utf-8").splitlines():
        if linea.startswith("KC_PASARELA_CLAVE_PUBLICA="):
            os.environ["KC_PASARELA_CLAVE_PUBLICA"] = linea.split("=", 1)[1].strip()
            return
    sys.exit(f"No encuentro KC_PASARELA_CLAVE_PUBLICA en {llaves}")


_clave_publica()

from kc.caja import Caja  # noqa: E402
from kc.http import Usuario, esperar_estado  # noqa: E402

AZAR = random.Random(2026)
MEDIOS = ["efectivo"] * 6 + ["yape"] * 2 + ["tarjeta"] * 2


def entrar(correo: str, contrasena: str, codigo: str) -> Usuario:
    u = Usuario(etiqueta=correo, ritmo=False)
    cuerpo = esperar_estado(
        u.post(
            "/autenticacion/personal/sesiones", json={"correo": correo, "contrasena": contrasena}
        ),
        200,
    )
    if cuerpo.get("mfa") != "verificar":
        sys.exit(
            f"La cuenta pide '{cuerpo.get('mfa')}': se espera una cuenta con TOTP ya enrolado."
        )
    esperar_estado(
        u.post("/autenticacion/personal/totp/verificacion", json={"codigo": codigo}), 200
    )
    return u


def funciones_de_la_sede(u: Usuario, codigo_sede: str) -> list[dict[str, Any]]:
    sedes = esperar_estado(u.get("/sedes"), 200)["items"]
    sede = next((s["id"] for s in sedes if s["codigo"] == codigo_sede), None)
    if sede is None:
        sys.exit(f"No hay una sede {codigo_sede} en demo.")
    encontradas: list[dict[str, Any]] = []
    for dias in range(0, 7):
        fecha = (datetime.now(ZoneInfo("America/Lima")).date() + timedelta(days=dias)).isoformat()
        r = u.get("/cartelera", params={"sede_id": sede, "fecha": fecha})
        if r.status_code != 200:
            continue
        for p in r.json().get("peliculas", []):
            encontradas.extend(p.get("funciones", []))
    return encontradas


def butacas(u: Usuario, funcion_id: str, cuantas: int) -> list[str]:
    """`cuantas` butacas libres seguidas de una fila, desde el borde izquierdo (sin aislar)."""
    mapa = esperar_estado(u.get(f"/funciones/{funcion_id}/mapa"), 200)
    libres = [a for a in mapa["asientos"] if a.get("estado") == "libre"]
    por_fila: dict[str, list[dict[str, Any]]] = {}
    for a in libres:
        por_fila.setdefault(str(a.get("fila", a["etiqueta"][0])), []).append(a)
    filas = sorted(por_fila.values(), key=len, reverse=True)
    if not filas or len(filas[0]) < cuantas:
        return []
    fila = sorted(AZAR.choice(filas[:3]), key=lambda a: a["etiqueta"])
    return [str(a["id"]) for a in fila[:cuantas]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ventas", type=int, default=24)
    ap.add_argument("--correo", default="cajero.lol.v2@demo.kuntur")
    ap.add_argument("--sede", default="LOL")
    args = ap.parse_args()

    correo = input(f"Correo del cajero [{args.correo}]: ").strip() or args.correo
    contrasena = getpass.getpass("Contrasena (no se ve): ")
    codigo = input("Codigo TOTP de 6 digitos (el de tu app, ahora): ").strip()
    u = entrar(correo, contrasena, codigo)
    print("Sesion iniciada.")

    caja = Caja.__new__(Caja)  # la `Caja` de las pruebas, sin su API de pruebas (no existe en demo)
    caja.apoyo, caja.sede, caja.u, caja.apartados = None, args.sede, u, []  # type: ignore[assignment]
    turno = caja.turno_nuevo("200.00")
    print(f"Turno abierto ({turno.get('id', '')}).")

    funciones = funciones_de_la_sede(u, args.sede)
    if not funciones:
        sys.exit("No encuentro funciones en la cartelera de la sede.")
    AZAR.shuffle(funciones)
    hechas = fallidas = 0
    try:
        for f in funciones:
            if hechas >= args.ventas:
                break
            cuantas = AZAR.choice([1, 2, 2, 3, 4])
            ids = butacas(u, f["id"], cuantas)
            if not ids:
                continue
            medio = AZAR.choice(MEDIOS)
            try:
                caja.vender(f["id"], ids, medio=medio)
                hechas += 1
                print(f"  {hechas:>2}. {cuantas} entrada(s), {medio}")
            except AssertionError as error:
                fallidas += 1
                print(f"  - no se pudo vender ({medio}): {str(error)[:160]}")
                if fallidas >= 20:
                    break
            time.sleep(0.2)
    finally:
        caja.cerrar_si_hay()
        print("Turno cerrado.")
    print(f"\n{hechas} ventas hechas, {fallidas} fallidas.")
    return 0 if hechas else 1


if __name__ == "__main__":
    sys.exit(main())
