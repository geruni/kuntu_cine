"""Libro de Reclamaciones (RF-CLI-22, RNF-LEG-03; E07 §10, E06 §11, E08 §1.2 y §2).

- **Registro** (``POST /reclamos``): numero correlativo del año, codigo de seguimiento (solo su
  HMAC queda en la base), documento, domicilio y telefono cifrados (E10 §7.1), y
  ``reclamo.registrado`` en la bandeja de salida, en la misma transaccion. La constancia (correo y
  bandeja) la entrega su suscriptor en ``notificaciones``.
- **Seguimiento publico:** con numero y codigo; cualquier error es ``NO_ENCONTRADO`` (no revela si
  el numero existe) y la respuesta no lleva datos del reclamante.
- **Atencion:** ``registrado → en_atencion → respondido`` con ``UPDATE … WHERE estado = <origen>``
  (duda 320); la sede del reclamo se lee de la base (E10 §3 regla 2).
- **Respuesta:** en la misma transaccion, el correo ``reclamo_respuesta`` (a ``correo_saliente``),
  la bandeja del reclamante si tiene cuenta y la auditoria ``reclamo.respondido`` sin datos
  personales ni el texto de la respuesta (E09 §12).
- **``vigilar_reclamos``** (08:00): bandeja a los supervisores de la sede de cada reclamo sin
  responder que vence a mas tardar el siguiente dia habil; una sola vez por reclamo y supervisor.

Nunca se registran el codigo de seguimiento, correos, nombres, documentos ni textos libres.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria.fachada import Actor, registrar
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import fachada as compras
from kuntur.cuentas.fachada import Usuario, alcance_de, exigir_sede
from kuntur.notificaciones import fachada as notificaciones
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.cripto import Cifrador, Firmador
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import ZONA_LIMA, en_lima
from kuntur.reclamos import dominio, repositorio
from kuntur.reclamos.esquemas import PedidoReclamo

AAD_DOC = "reclamo.doc_cifrado"  # E10 §6: "<tabla>.<columna>"
AAD_DOMICILIO = "reclamo.domicilio_cifrado"
AAD_TELEFONO = "reclamo.telefono_cifrado"
PLANTILLA_RESPUESTA = "reclamo_respuesta"

_registro = structlog.get_logger("kuntur.reclamos")


@dataclass(frozen=True)
class Entorno:
    """Lo arma ``principal`` (``app.state.reclamos``): ``KC_CLAVE_DATOS`` para el documento, el
    domicilio y el telefono, y ``KC_CLAVE_SESION`` para el codigo de seguimiento."""

    cifrador: Cifrador
    firmador: Firmador


def _no_encontrado() -> ErrorDeNegocio:
    return ErrorDeNegocio("NO_ENCONTRADO", "No existe ese reclamo.")


def _fecha(momento: datetime) -> str:
    return momento.astimezone(ZONA_LIMA).strftime("%d/%m/%Y")


def _fecha_hora(momento: datetime) -> str:
    return momento.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M")


# --- vistas --------------------------------------------------------------------------------


def _seguimiento(r: Any) -> dict[str, Any]:
    """E07 §10: lo que ve cualquiera con el numero y el codigo. Sin datos del reclamante."""
    return {
        "numero": r.numero,
        "tipo": r.tipo,
        "estado": r.estado,
        "registrado_en": en_lima(r.registrado_en),
        "vence_en": en_lima(r.vence_en),
        "respuesta": r.respuesta,
        "respondido_en": None if r.respondido_en is None else en_lima(r.respondido_en),
    }


def _mio(r: Any) -> dict[str, Any]:
    """``GET /yo/reclamos``: el seguimiento con su id y su sede (el titular ya sabe lo demas; el
    detalle completo llega con la descarga de datos de T-048)."""
    return {"id": str(r.id), "sede_id": str(r.sede_id), **_seguimiento(r)}


def _completo(r: Any, cifrador: Cifrador, codigo_compra: str | None) -> dict[str, Any]:
    """``reclamo_completo`` (E07 §10): la hoja entera, para quien la atiende."""
    return {
        "id": str(r.id),
        "numero": r.numero,
        "sede_id": str(r.sede_id),
        "cuenta_id": None if r.cuenta_id is None else str(r.cuenta_id),
        "tipo": r.tipo,
        "nombre": r.nombre,
        "doc_tipo": r.doc_tipo,
        "doc_numero": cifrador.descifrar(bytes(r.doc_cifrado), AAD_DOC),
        "domicilio": cifrador.descifrar(bytes(r.domicilio_cifrado), AAD_DOMICILIO),
        "telefono": None
        if r.telefono_cifrado is None
        else cifrador.descifrar(bytes(r.telefono_cifrado), AAD_TELEFONO),
        "correo": r.correo,
        "es_menor": r.es_menor,
        "apoderado_nombre": r.apoderado_nombre,
        "bien_tipo": r.bien_tipo,
        "monto_reclamado": None
        if r.monto_reclamado_centimos is None
        else a_texto(int(r.monto_reclamado_centimos)),
        "descripcion": r.descripcion,
        "pedido": r.pedido,
        "compra_id": None if r.compra_id is None else str(r.compra_id),
        "codigo_compra": codigo_compra,
        "estado": r.estado,
        "respuesta": r.respuesta,
        "respondido_por": None if r.respondido_por is None else str(r.respondido_por),
        "registrado_en": en_lima(r.registrado_en),
        "vence_en": en_lima(r.vence_en),
        "respondido_en": None if r.respondido_en is None else en_lima(r.respondido_en),
    }


async def _completos(
    sesion: AsyncSession, cifrador: Cifrador, filas: list[Any]
) -> list[dict[str, Any]]:
    ids = sorted({f.compra_id for f in filas if f.compra_id is not None})
    codigos = await compras.codigos_de(sesion, ids) if ids else {}
    return [_completo(f, cifrador, codigos.get(f.compra_id)) for f in filas]


def parte_datos(
    entorno: Entorno,
) -> Callable[[AsyncSession, UUID, datetime], Awaitable[list[dict[str, Any]]]]:
    """Los reclamos de la cuenta para ``GET /yo/datos`` (T-048): la hoja completa, con el
    documento, el domicilio y el telefono descifrados (son del titular). Los presentados sin
    cuenta no van: no hay como saber que son suyos."""

    async def reclamos_del_titular(
        sesion: AsyncSession, cuenta_id: UUID, ahora: datetime
    ) -> list[dict[str, Any]]:
        filas = await repositorio.todos_de_cuenta(sesion, cuenta_id)
        return await _completos(sesion, entorno.cifrador, filas)

    return reclamos_del_titular


# --- registro (POST /reclamos) ---------------------------------------------------------------


async def registrar_reclamo(
    sesion: AsyncSession,
    cifrador: Cifrador,
    firmador: Firmador,
    usuario: Usuario | None,
    pedido: PedidoReclamo,
    ahora: datetime,
) -> dict[str, Any]:
    """``201 {numero, codigo_seguimiento, vence_en}``. El codigo sale solo aqui."""
    errores = pedido.errores_de_coherencia()
    if pedido.sede_id not in await catalogo.sedes_existentes(sesion, [pedido.sede_id]):
        errores.append({"campo": "sede_id", "mensaje": "No existe esa sede."})
    compra_id = None
    if pedido.codigo_compra is not None:
        compra_id = await compras.compra_id_por_codigo(sesion, pedido.codigo_compra.upper())
        if compra_id is None:
            errores.append({"campo": "codigo_compra", "mensaje": "No existe esa compra."})
    if errores:
        raise ErrorDeNegocio("VALIDACION", "Revise los datos enviados.", errores=errores)

    plazo = int(await parametros.valor(sesion, "reclamo_plazo_dias_habiles"))
    vence = dominio.vence_en(ahora, plazo)
    anio = dominio.anio_lima(ahora)
    await repositorio.candado_numeracion(sesion, anio)
    numero = dominio.formatear_numero(anio, await repositorio.ultimo_correlativo(sesion, anio) + 1)
    codigo = dominio.nuevo_codigo_seguimiento()
    reclamo_id = uuid6.uuid7()
    await repositorio.insertar(
        sesion,
        {
            "id": reclamo_id,
            "numero": numero,
            "codigo_seguimiento_hash": dominio.hash_codigo(firmador, numero, codigo),
            "cuenta_id": None if usuario is None else usuario.cuenta_id,
            "sede_id": pedido.sede_id,
            "tipo": pedido.tipo,
            "nombre": pedido.nombre,
            "doc_tipo": pedido.doc_tipo,
            "doc_cifrado": cifrador.cifrar(pedido.doc_numero.upper(), AAD_DOC),
            "domicilio_cifrado": cifrador.cifrar(pedido.domicilio, AAD_DOMICILIO),
            "telefono_cifrado": None
            if pedido.telefono is None
            else cifrador.cifrar(pedido.telefono, AAD_TELEFONO),
            "correo": pedido.correo,
            "es_menor": pedido.es_menor,
            "apoderado_nombre": pedido.apoderado_nombre,
            "bien_tipo": pedido.bien_tipo,
            "monto_reclamado_centimos": pedido.centimos(),
            "descripcion": pedido.descripcion,
            "pedido": pedido.pedido,
            "compra_id": compra_id,
            "registrado_en": ahora,
            "vence_en": vence,
        },
    )
    await outbox.publicar(
        sesion,
        "reclamo.registrado",
        reclamo_id,
        {"reclamo_id": str(reclamo_id), "sede_id": str(pedido.sede_id)},
        ahora=ahora,
    )
    _registro.info("reclamo_registrado", reclamo_id=str(reclamo_id), con_cuenta=usuario is not None)
    return {"numero": numero, "codigo_seguimiento": codigo, "vence_en": en_lima(vence)}


# --- seguimiento ---------------------------------------------------------------------------


async def seguimiento(
    sesion: AsyncSession, firmador: Firmador, numero: str, codigo: str | None
) -> dict[str, Any]:
    r = await repositorio.por_numero(sesion, numero) if dominio.NUMERO.match(numero) else None
    # El HMAC se calcula aunque el numero no exista: la respuesta tarda lo mismo.
    guardado = b"" if r is None else bytes(r.codigo_seguimiento_hash)
    valido = dominio.codigo_valido(firmador, numero, codigo, guardado)
    if r is None or not valido:
        raise _no_encontrado()
    return _seguimiento(r)


async def mis_reclamos(sesion: AsyncSession, usuario: Usuario) -> dict[str, Any]:
    return {"items": [_mio(r) for r in await repositorio.de_cuenta(sesion, usuario.cuenta_id)]}


# --- atencion ------------------------------------------------------------------------------


async def listar(
    sesion: AsyncSession, cifrador: Cifrador, usuario: Usuario, estado: str | None
) -> dict[str, Any]:
    """Con alcance ``sede``, solo los de su sede (leida del personal, no de la peticion)."""
    if alcance_de(usuario, dominio.PERMISO) == "sede":
        if usuario.sede_id is None:
            return {"items": []}
        filas = await repositorio.listar(sesion, usuario.sede_id, estado)
    else:
        filas = await repositorio.listar(sesion, None, estado)
    return {"items": await _completos(sesion, cifrador, filas)}


async def _de_su_sede(sesion: AsyncSession, usuario: Usuario, reclamo_id: UUID) -> Any:
    r = await repositorio.obtener(sesion, reclamo_id)
    if r is None:
        raise _no_encontrado()
    exigir_sede(usuario, dominio.PERMISO, r.sede_id)
    return r


async def _vista(sesion: AsyncSession, cifrador: Cifrador, reclamo_id: UUID) -> dict[str, Any]:
    r = await repositorio.obtener(sesion, reclamo_id)
    assert r is not None  # noqa: S101  (se acaba de actualizar en esta transaccion)
    return (await _completos(sesion, cifrador, [r]))[0]


def _estado_invalido(r: Any, accion: str) -> ErrorDeNegocio:
    return ErrorDeNegocio(
        "ESTADO_INVALIDO", f"El reclamo esta {r.estado}: no se puede {accion}.", estado=r.estado
    )


async def atender(
    sesion: AsyncSession, cifrador: Cifrador, usuario: Usuario, reclamo_id: UUID
) -> dict[str, Any]:
    r = await _de_su_sede(sesion, usuario, reclamo_id)
    if not await repositorio.atender(sesion, reclamo_id):
        raise _estado_invalido(await repositorio.obtener(sesion, reclamo_id) or r, "atender")
    return await _vista(sesion, cifrador, reclamo_id)


async def responder(
    sesion: AsyncSession,
    cifrador: Cifrador,
    usuario: Usuario,
    reclamo_id: UUID,
    respuesta: str,
    ahora: datetime,
) -> dict[str, Any]:
    r = await _de_su_sede(sesion, usuario, reclamo_id)
    if not await repositorio.responder(sesion, reclamo_id, respuesta, usuario.cuenta_id, ahora):
        raise _estado_invalido(await repositorio.obtener(sesion, reclamo_id) or r, "responder")
    datos = {"reclamo_id": str(reclamo_id), "numero": r.numero}
    await notificaciones.enviar_correo(
        sesion, r.correo, PLANTILLA_RESPUESTA, datos, f"{PLANTILLA_RESPUESTA}:{reclamo_id}", ahora
    )
    if r.cuenta_id is not None:
        await notificaciones.avisar_cuenta(
            sesion, r.cuenta_id, "reclamo.respondido", datos,
            f"reclamo.respondido:{reclamo_id}:{r.cuenta_id}", ahora,
            clase=r.tipo, numero=r.numero,
        )  # fmt: skip
    # E09 §12: ids y estados; ni el texto de la respuesta ni datos del reclamante.
    await registrar(
        sesion,
        Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id),
        "reclamo.respondido",
        "reclamo",
        str(reclamo_id),
        {
            "antes": {"estado": "en_atencion"},
            "despues": {"estado": "respondido"},
            "numero": r.numero,
            "sede_id": str(r.sede_id),
            "vence_en": en_lima(r.vence_en),
            "a_tiempo": ahora <= r.vence_en,
        },
        ahora=ahora,
    )
    return await _vista(sesion, cifrador, reclamo_id)


# --- vigilar_reclamos (08:00, E02 §9) --------------------------------------------------------


async def vigilar(sesion: AsyncSession, ahora: datetime) -> int:
    """Avisa de los reclamos por vencer. Devuelve cuantos avisos nuevos dejo."""
    nuevos = 0
    for r in await repositorio.por_vencer(sesion, dominio.limite_por_vencer(ahora)):
        clase = str(r.tipo)
        avisados = await notificaciones.avisar_rol(
            sesion, "supervisor_sede", "reclamo.por_vencer",
            {"reclamo_id": str(r.id), "numero": r.numero, "sede_id": str(r.sede_id)},
            f"reclamo.por_vencer:{r.id}", ahora, sede_id=r.sede_id,
            clase=clase, clase_titulo=clase.capitalize(), numero=r.numero,
            vence=_fecha_hora(r.vence_en),
        )  # fmt: skip
        nuevos += len(avisados)
    return nuevos


# --- lo que necesita notificaciones (E03 §7.3) -----------------------------------------------


async def reclamante_de(sesion: AsyncSession, reclamo_id: UUID) -> notificaciones.Reclamante | None:
    r = await repositorio.obtener(sesion, reclamo_id)
    if r is None:
        return None
    return notificaciones.Reclamante(
        cuenta_id=r.cuenta_id, correo=r.correo, numero=r.numero, clase=r.tipo,
        vence=_fecha(r.vence_en),
    )  # fmt: skip


ContextoCorreo = Callable[[AsyncSession, UUID], Awaitable[tuple[dict[str, str], list[Any]] | None]]


async def contexto_correo(
    sesion: AsyncSession, reclamo_id: UUID
) -> tuple[dict[str, str], list[Any]] | None:
    """``reclamo_constancia`` y ``reclamo_respuesta`` (E08 §2). La constancia repite lo que el
    reclamante escribio (es su copia de la hoja), pero nunca su documento (E08 §2 regla 4) ni el
    codigo de seguimiento, que no se guarda (duda 321)."""
    r = await repositorio.obtener(sesion, reclamo_id)
    if r is None:
        return None
    return {
        "numero": r.numero,
        "clase": r.tipo,
        "registrado": _fecha_hora(r.registrado_en),
        "vence": _fecha(r.vence_en),
        "descripcion": r.descripcion,
        "pedido": r.pedido,
        "respuesta": r.respuesta or "",
        "respondido": "" if r.respondido_en is None else _fecha_hora(r.respondido_en),
    }, []
