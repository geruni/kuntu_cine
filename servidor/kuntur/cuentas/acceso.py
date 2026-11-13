"""Quien hace la peticion: dependencias de FastAPI para sesion, CSRF y cookies (E10 §2.3).

- ``SesionCualquiera``: toda sesion vigente, incluso la de personal que aun no paso el TOTP.
- ``ConSesion``: ademas, el personal debe tener el segundo factor verificado (``MFA_REQUERIDO``).
- ``Cliente``: solo cuentas de cliente (``SIN_PERMISO`` para personal).

Toda peticion que modifica (``POST``, ``PUT``, ``PATCH``, ``DELETE``) con sesion debe traer
``X-KC-CSRF`` igual a la cookie ``kc_csrf`` y ``Origin`` igual a ``KC_URL_PUBLICA``; si no,
``SIN_PERMISO`` (E07 §1).
"""

from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Request, Response

from kuntur.cuentas import servicio
from kuntur.cuentas.dominio import Usuario, csrf_de, csrf_valido
from kuntur.cuentas.servicio import Entorno, SesionNueva
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.vivo import IdentidadVivo

COOKIE_SESION = "kc_sesion"
COOKIE_CSRF = "kc_csrf"
CABECERA_CSRF = "x-kc-csrf"
METODOS_QUE_MODIFICAN = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def entorno_de(request: Request) -> Entorno:
    entorno: Any = request.app.state.cuentas
    assert isinstance(entorno, Entorno)  # noqa: S101  (lo instala principal.crear_app)
    return entorno


def poner_cookies(
    respuesta: Response, token: str, csrf: str, vence_en: datetime, ahora: datetime
) -> None:
    edad = max(int((vence_en - ahora).total_seconds()), 0)
    respuesta.set_cookie(
        COOKIE_SESION, token, max_age=edad, path="/", secure=True, httponly=True, samesite="lax"
    )
    # Legible por la aplicacion: la copia en X-KC-CSRF.
    respuesta.set_cookie(
        COOKIE_CSRF, csrf, max_age=edad, path="/", secure=True, httponly=False, samesite="lax"
    )


def poner_sesion(respuesta: Response, nueva: SesionNueva, ahora: datetime) -> None:
    poner_cookies(respuesta, nueva.token, nueva.csrf, nueva.vence_en, ahora)


def borrar_cookies(respuesta: Response) -> None:
    for nombre in (COOKIE_SESION, COOKIE_CSRF):
        respuesta.delete_cookie(nombre, path="/", secure=True, httponly=nombre == COOKIE_SESION)


def _origen_valido(request: Request, entorno: Entorno) -> bool:
    return request.headers.get("origin", "").rstrip("/") == entorno.url_publica.rstrip("/")


async def _usuario(request: Request, respuesta: Response, sesion: SesionBD) -> Usuario:
    entorno = entorno_de(request)
    token = request.cookies.get(COOKIE_SESION)
    if not token:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    usuario, renovada = await servicio.cargar_usuario(entorno, sesion, token)
    if request.method in METODOS_QUE_MODIFICAN and not (
        csrf_valido(entorno.firmador, usuario.sesion_id, request.headers.get(CABECERA_CSRF))
        and _origen_valido(request, entorno)
    ):
        raise ErrorDeNegocio("SIN_PERMISO", "Falta X-KC-CSRF u Origin, o no coinciden.")
    if renovada is not None:
        # La sesion de cliente se extendio: la cookie tambien (si no, venceria antes que la sesion).
        poner_cookies(
            respuesta,
            token,
            csrf_de(entorno.firmador, usuario.sesion_id),
            renovada,
            entorno.reloj.ahora(),
        )
    return usuario


def exigir_mfa(usuario: Usuario) -> None:
    if usuario.tipo == "personal" and usuario.mfa_verificado_en is None:
        raise ErrorDeNegocio("MFA_REQUERIDO")


async def _con_sesion(usuario: Annotated[Usuario, Depends(_usuario)]) -> Usuario:
    exigir_mfa(usuario)
    return usuario


async def _cliente(usuario: Annotated[Usuario, Depends(_con_sesion)]) -> Usuario:
    if not usuario.es_cliente:
        raise ErrorDeNegocio("SIN_PERMISO", "Solo para clientes.")
    return usuario


SesionCualquiera = Annotated[Usuario, Depends(_usuario)]
ConSesion = Annotated[Usuario, Depends(_con_sesion)]
Cliente = Annotated[Usuario, Depends(_cliente)]


# --- eventos en vivo (GET /eventos) ------------------------------------------------------


async def identificar_vivo(request: Request) -> IdentidadVivo:
    """``identificar`` de ``vivo.configurar_acceso``: la sesion de la cookie, con su usuario."""
    entorno = entorno_de(request)
    token = request.cookies.get(COOKIE_SESION)
    if not token:
        raise ErrorDeNegocio("NO_AUTENTICADO")
    async with entorno.bd.transaccion() as sesion:
        usuario, _ = await servicio.cargar_usuario(entorno, sesion, token)
    exigir_mfa(usuario)
    return IdentidadVivo(sesion_id=str(usuario.sesion_id), datos=usuario)


async def autorizar_canal_cuenta(identidad: IdentidadVivo, cuenta_id: str) -> None:
    """``cuenta:<id>``: solo la propia cuenta (E08 §3.1)."""
    usuario = identidad.datos
    if not isinstance(usuario, Usuario) or str(usuario.cuenta_id) != cuenta_id:
        raise ErrorDeNegocio("SIN_PERMISO")
