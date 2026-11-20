"""Quien hace la peticion: dependencias de FastAPI para sesion, CSRF y cookies (E10 §2.3).

- ``SesionCualquiera``: toda sesion vigente, incluso la de personal que aun no paso el TOTP.
- ``ConSesion``: ademas, el personal debe tener el segundo factor verificado (``MFA_REQUERIDO``).
- ``Cliente``: solo cuentas de cliente (``SIN_PERMISO`` para personal). ``ClienteAparte``: lo mismo,
  validado en una transaccion propia que se confirma antes del manejador.
- ``Annotated[Usuario, Depends(requiere("<permiso>"))]``: personal con ese permiso (E10 §3). Si el
  permiso es de alcance ``sede``, el servicio llama ``exigir_sede`` con la sede **del recurso**.

El personal con ``debe_cambiar_contrasena`` solo pasa por ``SesionCualquiera`` (TOTP, contrasena y
salida); lo demas responde ``SIN_PERMISO`` (duda 44).

Toda ruta queda anotada en ``openapi.json`` con ``x-kc-acceso`` (``anotar_rutas``): una ruta sin
anotacion es una ruta que nadie decidio proteger, y la prueba de rutas de T-010 la rechaza.

Toda peticion que modifica (``POST``, ``PUT``, ``PATCH``, ``DELETE``) con sesion debe traer
``X-KC-CSRF`` igual a la cookie ``kc_csrf`` y ``Origin`` igual a ``KC_URL_PUBLICA``; si no,
``SIN_PERMISO`` (E07 §1).
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, Request, Response
from fastapi.routing import iter_route_contexts

from kuntur.auditoria.fachada import Actor
from kuntur.cuentas import permisos, servicio
from kuntur.cuentas.dominio import Usuario, csrf_de, csrf_valido
from kuntur.cuentas.servicio import Entorno, SesionNueva
from kuntur.cuentas.vigilancia import vigilancia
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


CABECERA_ORIGEN = "x-kc-origen"


def origen_de(request: Request) -> str:
    """El origen del cliente para los limites por origen de E09 §13: lo pone el ``proxy``
    (``X-KC-Origen``, el mismo origen de su limite, E11 §2.2) y pisa el que mande el cliente. Sin
    proxy delante (caja blanca), la direccion de la conexion."""
    return request.headers.get(CABECERA_ORIGEN) or (request.client.host if request.client else "")


def _origen_valido(request: Request, entorno: Entorno) -> bool:
    return request.headers.get("origin", "").rstrip("/") == entorno.url_publica.rstrip("/")


async def _usuario(request: Request, respuesta: Response, sesion: SesionBD) -> Usuario:
    return await _cargar(request, respuesta, sesion)


async def _usuario_aparte(request: Request, respuesta: Response) -> Usuario:
    """Como ``_usuario``, pero en una transaccion propia que se confirma antes del manejador.

    Para las rutas que llaman a un sistema externo (``POST /compras/{id}/pagos``): con
    ``SesionBD`` la transaccion de la peticion seguiria abierta durante la llamada, y E03 §7.1
    lo prohibe (registrar intencion → ``COMMIT`` → llamar → registrar resultado).
    """
    async with request.app.state.bd.transaccion() as sesion:
        return await _cargar(request, respuesta, sesion)


async def _cargar(request: Request, respuesta: Response, sesion: Any) -> Usuario:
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
    if request.method in METODOS_QUE_MODIFICAN and not getattr(
        request.state, "limite_cuenta_contado", False
    ):
        # E09 §13: limite por cuenta en las rutas que modifican (lo cuenta antifraude, E03 §7.3).
        # Una vez por peticion aunque la sesion se cargue por dos dependencias.
        request.state.limite_cuenta_contado = True
        await vigilancia().limitar(sesion, "cuenta", str(usuario.cuenta_id))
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


def _exigir_contrasena_al_dia(usuario: Usuario) -> None:
    if usuario.tipo == "personal" and usuario.debe_cambiar_contrasena:
        raise ErrorDeNegocio("SIN_PERMISO", "Debe cambiar su contrasena (PUT /yo/contrasena).")


async def _con_sesion(usuario: Annotated[Usuario, Depends(_usuario)]) -> Usuario:
    # El segundo factor primero: sin el, ni siquiera se revela que permisos tiene (duda 45).
    exigir_mfa(usuario)
    _exigir_contrasena_al_dia(usuario)
    return usuario


async def _con_sesion_aparte(usuario: Annotated[Usuario, Depends(_usuario_aparte)]) -> Usuario:
    exigir_mfa(usuario)
    _exigir_contrasena_al_dia(usuario)
    return usuario


async def _cliente(usuario: Annotated[Usuario, Depends(_con_sesion)]) -> Usuario:
    if not usuario.es_cliente:
        raise ErrorDeNegocio("SIN_PERMISO", "Solo para clientes.")
    return usuario


async def _cliente_aparte(usuario: Annotated[Usuario, Depends(_con_sesion_aparte)]) -> Usuario:
    """``Cliente`` validado en su propia transaccion (``DELETE /yo``: el borrado abre la suya y
    borra la fila de la sesion, que la renovacion dejaria bloqueada en la de la peticion)."""
    if not usuario.es_cliente:
        raise ErrorDeNegocio("SIN_PERMISO", "Solo para clientes.")
    return usuario


async def _cliente_opcional(
    request: Request, respuesta: Response, sesion: SesionBD
) -> Usuario | None:
    """Para las rutas publicas que, con sesion de cliente, ligan el recurso a la cuenta
    (``POST /reclamos``, E07 §10: "publico o cliente").

    Sin cookie, o con una sesion vencida o cerrada, es una peticion publica: un reclamo no se
    rechaza por una cookie vieja. El personal tambien cuenta como publico (el recurso no queda
    ligado a su cuenta). Una sesion valida sin ``X-KC-CSRF`` u ``Origin`` sigue siendo
    ``SIN_PERMISO`` (E07 §1): si no, otro sitio podria presentar algo a nombre del cliente.
    """
    if not request.cookies.get(COOKIE_SESION):
        return None
    try:
        usuario = await _cargar(request, respuesta, sesion)
    except ErrorDeNegocio as exc:
        if exc.codigo == "NO_AUTENTICADO":
            return None
        raise
    return usuario if usuario.es_cliente else None


Dependencia = Callable[..., Awaitable[Usuario]]
_POR_PERMISO: dict[str, Dependencia] = {}


def requiere(permiso: str) -> Dependencia:
    """Dependencia que exige ``permiso`` (sin mirar la sede: eso lo hace ``exigir_sede``).

    Deja el ``Actor`` de auditoria en ``request.state.actor``: asi un modulo de nivel inferior
    (``parametros``) puede auditar sin importar ``cuentas`` (duda 17).
    """
    if permiso not in permisos.PERMISOS:
        raise KeyError(f"permiso fuera de E02 §5: {permiso}")
    if permiso in _POR_PERMISO:
        return _POR_PERMISO[permiso]

    async def dependencia(
        request: Request, usuario: Annotated[Usuario, Depends(_con_sesion)]
    ) -> Usuario:
        if permisos.alcance(permiso, usuario.rol) is None:
            raise ErrorDeNegocio("SIN_PERMISO")
        request.state.actor = Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)
        return usuario

    dependencia.permiso = permiso  # type: ignore[attr-defined]  # lo lee anotar_rutas
    _POR_PERMISO[permiso] = dependencia
    return dependencia


_POR_PERMISO_APARTE: dict[str, Dependencia] = {}


def requiere_aparte(permiso: str) -> Dependencia:
    """Como ``requiere``, pero la sesion se valida en una transaccion propia (``ConSesionAparte``):
    para las rutas con permiso que llaman a un sistema externo (``POST
    /admin/conciliacion/ejecuciones`` consulta la pasarela)."""
    if permiso not in permisos.PERMISOS:
        raise KeyError(f"permiso fuera de E02 §5: {permiso}")
    if permiso in _POR_PERMISO_APARTE:
        return _POR_PERMISO_APARTE[permiso]

    async def dependencia(
        request: Request, usuario: Annotated[Usuario, Depends(_con_sesion_aparte)]
    ) -> Usuario:
        if permisos.alcance(permiso, usuario.rol) is None:
            raise ErrorDeNegocio("SIN_PERMISO")
        request.state.actor = Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)
        return usuario

    dependencia.permiso = permiso  # type: ignore[attr-defined]  # lo lee anotar_rutas
    _POR_PERMISO_APARTE[permiso] = dependencia
    return dependencia


def exigir_sede(usuario: Usuario, permiso: str, sede_id: UUID | None) -> None:
    """Paso 2 de E10 §3: con alcance ``sede``, la sede del recurso debe ser la del usuario.

    ``sede_id`` se lee **de la base** (la sede de la funcion, la sala o el turno), nunca de la
    peticion (E10 §3 regla 2).
    """
    alcance = permisos.alcance(permiso, usuario.rol)
    if alcance is None or (alcance == "sede" and (sede_id is None or sede_id != usuario.sede_id)):
        raise ErrorDeNegocio("SIN_PERMISO")


def exigir_permiso(usuario: Usuario, permiso: str, sede_id: UUID | None = None) -> None:
    """E10 §3 completo, para quien no usa la dependencia: segundo factor, rol y sede."""
    exigir_mfa(usuario)
    _exigir_contrasena_al_dia(usuario)
    if permisos.alcance(permiso, usuario.rol) is None:
        raise ErrorDeNegocio("SIN_PERMISO")
    if permisos.alcance(permiso, usuario.rol) == "sede":
        exigir_sede(usuario, permiso, sede_id)


SesionCualquiera = Annotated[Usuario, Depends(_usuario)]
ConSesion = Annotated[Usuario, Depends(_con_sesion)]
ConSesionAparte = Annotated[Usuario, Depends(_con_sesion_aparte)]
Cliente = Annotated[Usuario, Depends(_cliente)]
ClienteAparte = Annotated[Usuario, Depends(_cliente_aparte)]
# Publica: la ruta se declara con ``openapi_extra=PUBLICA``; ``None`` sin sesion de cliente.
ClienteOpcional = Annotated[Usuario | None, Depends(_cliente_opcional)]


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


# --- anotacion de rutas (x-kc-acceso) ----------------------------------------------------

CAMPO_ACCESO = "x-kc-acceso"
PUBLICA: dict[str, Any] = {CAMPO_ACCESO: "publico"}
_ETIQUETAS: dict[Any, str] = {
    _cliente: "cliente",
    _cliente_aparte: "cliente",
    _con_sesion: "sesion",
    _con_sesion_aparte: "sesion",
    _usuario: "sesion_sin_mfa",
    _usuario_aparte: "sesion_sin_mfa",
}
_PRIORIDAD = ("cliente", "sesion", "sesion_sin_mfa")


def _llamadas(dependant: Any) -> list[Any]:
    vistas = []
    pendientes = list(dependant.dependencies)
    while pendientes:
        d = pendientes.pop()
        vistas.append(d.call)
        pendientes.extend(d.dependencies)
    return vistas


def acceso_de(ruta: Any) -> str | None:
    """Lo que exige la ruta segun sus dependencias, o lo que declaro a mano (``PUBLICA``).

    ``ruta`` es una ruta efectiva (``fastapi.routing.iter_route_contexts``): sus dependencias ya
    incluyen las que se agregaron al incluir el router (asi se ve el permiso de ``parametros``).
    """
    llamadas = _llamadas(ruta.dependant)
    declarado = (ruta.openapi_extra or {}).get(CAMPO_ACCESO)
    exigidos = sorted({f"permiso:{c.permiso}" for c in llamadas if hasattr(c, "permiso")})
    if not exigidos:
        etiquetas = {_ETIQUETAS[c] for c in llamadas if c in _ETIQUETAS}
        exigidos = [e for e in _PRIORIDAD if e in etiquetas][:1]
    if exigidos and declarado == "publico":
        raise RuntimeError(f"{ruta.path} se declara publica pero exige {exigidos}")
    if exigidos:
        return " ".join(exigidos)
    return declarado if isinstance(declarado, str) else None


def rutas_api(app: FastAPI) -> list[Any]:
    """Las rutas efectivas que aparecen en ``openapi.json``."""
    return [
        r
        for r in iter_route_contexts(app.routes)
        if getattr(r, "dependant", None) is not None and getattr(r, "include_in_schema", False)
    ]


def anotar_rutas(app: FastAPI) -> None:
    """Escribe ``x-kc-acceso`` en cada operacion de ``openapi.json``.

    Se calcula al arrancar (una ruta publica que exige sesion es un error de programacion y falla
    aqui) y se agrega al esquema cuando FastAPI lo genera.
    """
    accesos: dict[tuple[str, str], str] = {}
    for ruta in rutas_api(app):
        acceso = acceso_de(ruta)
        if acceso is not None:
            for metodo in ruta.methods or ():
                accesos[(ruta.path_format, metodo.lower())] = acceso
    generar = app.openapi

    def openapi() -> dict[str, Any]:
        esquema = generar()
        for (ruta, metodo), acceso in accesos.items():
            operacion = esquema["paths"].get(ruta, {}).get(metodo)
            if operacion is not None:
                operacion[CAMPO_ACCESO] = acceso
        return esquema

    app.openapi = openapi  # type: ignore[method-assign]
