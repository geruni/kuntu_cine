"""Privacidad del titular (E07 §3; E10 §2.3, §7; RF-CLI-20, RN-45, RNF-SEG-08).

- `GET /yo/datos`: JSON con todo lo del titular y `Content-Disposition: attachment`.
- `DELETE /yo {codigo}`: codigo de acceso emitido en los ultimos 10 min (E10 §2.3).
  Ojo: `POST /autenticacion/codigos` admite 3 por correo cada 10 min (E09 §13).
- Registros: `docker compose logs` (V03 §1) no debe contener datos personales, cookies,
  codigos ni tokens (E10 §7.3; receta de V03 §4).
"""

from __future__ import annotations

import subprocess
from typing import Any

import httpx

from kc import config
from kc.apoyo import Apoyo
from kc.flujos import pedir_codigo, registrar_cliente
from kc.http import Usuario, esperar_estado

# Servicios del sistema cuyos registros cubre RNF-SEG-08. `simulador` (la pasarela y el
# proveedor de comprobantes de mentira, E08 §5) y `correo` (Mailpit) hacen de terceros.
SERVICIOS_PROPIOS = ("api-1", "api-2", "worker", "proxy", "db")


def cliente_registrado(apoyo: Apoyo, prefijo: str = "priv", marketing: bool = True, nombre: str | None = None) -> Usuario:
    """Cliente con registro completo (consentimientos con version y fecha, RN-43)."""
    import uuid

    correo = f"{prefijo}-{uuid.uuid4().hex[:10]}@prueba.kuntur"
    u = registrar_cliente(apoyo, correo, marketing=marketing)
    if nombre:
        esperar_estado(u.patch("/yo", json={"nombre": nombre}), 200)
    cuenta = u.datos["cuenta"]
    u.datos["cuenta_id"] = str(cuenta["id"])
    u.datos["correo"] = correo
    u.datos["nombre"] = nombre or cuenta.get("nombre")
    return u


def codigo_reciente(apoyo: Apoyo, u: Usuario) -> str:
    return pedir_codigo(apoyo, u, u.datos["correo"])


def borrar(u: Usuario, codigo: str) -> httpx.Response:
    return u.delete("/yo", json={"codigo": codigo})


def mis_datos(u: Usuario) -> httpx.Response:
    return u.get("/yo/datos")


def sesion_viva(u: Usuario) -> bool:
    return u.get("/yo").status_code == 200


# --- registros (V03 §4, "Verificar que los registros no tienen datos personales") ---------------
def registros_desde(desde_iso: str, servicios: tuple[str, ...] = SERVICIOS_PROPIOS) -> dict[str, str]:
    """Registros de cada servicio desde `desde_iso` (hora real, UTC)."""
    salida: dict[str, str] = {}
    for s in servicios:
        r = subprocess.run(
            ["docker", "compose", "logs", "--no-color", "--since", desde_iso, s],
            cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=120,
        )
        salida[s] = r.stdout + r.stderr
    return salida


def apariciones(registros: dict[str, str], valores: dict[str, str]) -> list[str]:
    """Lineas de registro que contienen alguno de `valores` (nombre → valor). Las peticiones a
    `/api/prueba/*` que el proxy anota se omiten: esa API la usan solo las pruebas, no existe
    en `demo` (V03 §2) y lleva el correo en la consulta de `GET /codigos-acceso?correo=`."""
    hallados = []
    for servicio, texto in registros.items():
        for linea in texto.splitlines():
            if "/api/prueba/" in linea:
                continue
            bajo = linea.lower()
            for nombre, valor in valores.items():
                if valor and valor.lower() in bajo:
                    hallados.append(f"[{servicio}] {nombre}: {linea[:300]}")
    return hallados


def cuenta_sql(cuenta_id: str) -> dict[str, Any] | None:
    """Fila de `cuenta` (CA-RF-CLI-20-3: "por SQL")."""
    from kc.sql import filas, literal

    f = filas(
        "SELECT coalesce(correo::text,'<null>'), coalesce(nombre,'<null>'), "
        "(dni_cifrado IS NULL)::text, (telefono_cifrado IS NULL)::text, estado, "
        f"(eliminada_en IS NOT NULL)::text FROM cuenta WHERE id = {literal(cuenta_id)}"
    )
    if not f:
        return None
    correo, nombre, sin_dni, sin_tel, estado, eliminada = f[0]
    return {
        "correo": None if correo == "<null>" else correo,
        "nombre": None if nombre == "<null>" else nombre,
        "sin_dni": sin_dni == "true", "sin_telefono": sin_tel == "true",
        "estado": estado, "eliminada_en": eliminada == "true",
    }
