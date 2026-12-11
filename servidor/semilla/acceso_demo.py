"""Crea UNA cuenta de personal en ``demo`` con credenciales que conoce la persona a cargo (T-055).

La semilla de ``demo`` (``semilla.demo``) deja al personal con contrasena y TOTP aleatorios que no
se guardan (ASVS V2.5.4): nadie entra. Para mostrar gestion en la nube se crea aparte una cuenta
nueva; las 12 de la semilla no se tocan. ``asegurar_personal`` no cambia una cuenta existente, asi
que si el correo ya esta creado el guion se detiene en lugar de mostrar una clave que no sirve.

Lo corre la persona en su terminal (``guiones/demo_acceso_personal.sh``). La contrasena y el secreto
TOTP salen **solo por la pantalla**, una vez: no se guardan ni se registran. No redirigir la salida.

    uv run python -m semilla.acceso_demo gerencia_comercial
    uv run python -m semilla.acceso_demo supervisor_sede LOL
"""

import asyncio
import base64
import re
import secrets
import shutil
import subprocess
import sys
from urllib.parse import quote

from kuntur.catalogo import fachada as catalogo
from kuntur.cuentas import fachada as cuentas
from kuntur.plataforma.config import obtener_config
from kuntur.principal import crear_app

# Roles que sirven para recorrer gestion; los de sede piden el codigo de la sede (LOL o CUS).
ROLES_GLOBALES = ("gerencia_comercial", "finanzas", "admin_ti")
ROLES_DE_SEDE = ("supervisor_sede", "operaciones", "cajero", "personal_ingreso")


def _uso() -> int:
    print(
        "Uso: acceso_demo <rol> [sede] [vN]\n"
        "  vN (v2, v3...) crea otra cuenta del mismo rol si perdiste las claves de la anterior\n"
        f"  globales: {', '.join(ROLES_GLOBALES)}\n"
        f"  de sede (piden LOL o CUS): {', '.join(ROLES_DE_SEDE)}",
        file=sys.stderr,
    )
    return 64


async def crear(rol: str, codigo_sede: str | None, variante: str = "") -> int:
    config = obtener_config()
    if config.entorno != "demo":
        print("acceso_demo solo corre con KC_ENTORNO=demo.", file=sys.stderr)
        return 1
    correo = f"{rol}.{(codigo_sede or 'todas').lower()}{variante}@demo.kuntur"
    app = crear_app(config)
    bd, entorno = app.state.bd, app.state.cuentas
    contrasena = secrets.token_urlsafe(18)
    secreto = secrets.token_bytes(20)
    try:
        async with bd.transaccion() as sesion:
            if (await cuentas.ids_de_cuentas(sesion, [correo])).get(correo) is not None:
                print(
                    f"{correo} ya existe: este guion no cambia credenciales; "
                    "prueba otro rol, otra sede o una variante (v2).",
                    file=sys.stderr,
                )
                return 2
            sede_id = None
            if codigo_sede is not None:
                sede_id = (await catalogo.ids_semilla(sesion))["sedes"].get(codigo_sede)
                if sede_id is None:
                    print(f"No hay una sede con codigo {codigo_sede} en demo.", file=sys.stderr)
                    return 3
            await cuentas.asegurar_personal(
                entorno,
                sesion,
                correo=correo,
                nombre=f"Demo {rol}",
                rol=rol,
                sede_id=sede_id,
                contrasena=contrasena,
                secreto_totp=secreto,
            )
    finally:
        await bd.cerrar()
        await app.state.redis.aclose()
    base32 = base64.b32encode(secreto).decode()
    uri = f"otpauth://totp/Kuntur%20demo:{quote(correo)}?secret={base32}&issuer=Kuntur%20demo"
    print(f"\nCuenta creada en demo ({rol}{'' if not codigo_sede else ', ' + codigo_sede}).")
    print(f"  Correo:     {correo}")
    print(f"  Contrasena: {contrasena}")
    print(f"  Clave TOTP: {base32}   (en la app de autenticacion: anadir cuenta con clave manual)")
    print(f"  URI otpauth (para generar un QR si lo prefieres): {uri}")
    # Con `qrencode` instalado (pacman) el QR se dibuja en la terminal y se escanea con el celular.
    qrencode = shutil.which("qrencode")
    if qrencode is not None:
        print("\nQR para la app de autenticacion:\n")
        await asyncio.to_thread(subprocess.run, [qrencode, "-t", "ANSIUTF8", uri], check=False)
    print("\nAnotalo ahora: no se vuelve a mostrar.")
    return 0


def main() -> int:
    argumentos = sys.argv[1:]
    variante = ""
    if argumentos and re.fullmatch(r"v\d+", argumentos[-1].lower()):
        variante = "." + argumentos.pop().lower()
    if not 1 <= len(argumentos) <= 2:
        return _uso()
    rol = argumentos[0]
    sede = argumentos[1].upper() if len(argumentos) == 2 else None
    if rol in ROLES_GLOBALES and sede is None:
        return asyncio.run(crear(rol, None, variante))
    if rol in ROLES_DE_SEDE and sede in ("LOL", "CUS"):
        return asyncio.run(crear(rol, sede, variante))
    return _uso()


if __name__ == "__main__":
    sys.exit(main())
