"""Suscriptores de la bandeja de salida (E08 §1.2 y §2).

Corren en la transaccion del despachador: solo insertan (bandeja y ``correo_saliente``) y deben
aguantar dos entregas del mismo evento (F19). La hora es la del evento (el suscriptor no recibe el
reloj). El ``tipo`` de cada notificacion es el nombre del evento que la origino (E06 §11).

``funcion.cancelada`` no tiene suscriptor aqui: el aviso a cada comprador lo pide ``compras`` con
``avisar_funcion_cancelada``, en la misma transaccion en que crea su opcion (T-041, duda 250).
``cuenta.eliminada`` es el unico que borra en vez de insertar (T-048).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas
from kuntur.notificaciones import repositorio, servicio
from kuntur.plataforma import bd
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.outbox import Evento
from kuntur.plataforma.reloj import ZONA_LIMA

# (titulo, cuerpo, plantilla de correo o None). Sin datos personales.
MENSAJES: dict[str, tuple[str, str, str | None]] = {
    "compra.completada": (
        "Tu compra está lista",
        "Tus entradas ya están en Mis entradas. Te enviamos también un correo con el detalle.",
        "compra_completada",
    ),
    "compra.fallida": (
        "No pudimos completar tu compra",
        "El pago no se aprobó y no se te cobró. Puedes volver a intentarlo.",
        "compra_fallida",
    ),
    "compra.reembolsando": (
        "Te devolveremos tu dinero",
        "No pudimos emitir tus entradas después del cobro. Ya pedimos el reembolso del total.",
        "compra_reembolsando",
    ),
    "compra.reembolsada": (
        "Reembolso completado",
        "Devolvimos S/ {monto} al medio con el que pagaste.",
        "compra_reembolsada",
    ),
    "reembolso.solicitado": (
        "Tu reembolso te espera en taquilla",
        "Acércate a la taquilla de la sede con tu código de compra para cobrar S/ {monto}.",
        "reembolso_en_taquilla",
    ),
    "aprobacion.solicitada": (
        "Solicitud de aprobación pendiente",
        "Hay una solicitud de aprobación ({tipo}) que espera tu revisión.",
        "aprobacion_pendiente",
    ),
    "aprobacion.resuelta": (
        "Tu solicitud fue resuelta",
        "Tu solicitud de aprobación ({tipo}) quedó {estado}.",
        None,
    ),
    "caja.diferencia_registrada": (
        "Diferencia de caja",
        "Un turno de caja cerró con una diferencia de S/ {monto} respecto de lo esperado.",
        None,
    ),
    "aforo.umbral_alcanzado": (
        "Aforo al {porcentaje} %",
        "La sala {sala} llegó a {dentro} de {capacidad} personas dentro.",
        None,
    ),
    "conciliacion.diferencia_detectada": (
        "Diferencia de conciliación",
        "La conciliación con la pasarela encontró una diferencia ({tipo}).",
        None,
    ),
    "oferta.publicada": (
        "Tu entrada está en reventa",
        "Publicamos tu entrada a S/ {precio}. Si alguien la compra, recibirás S/ {neto}.",
        "reventa_publicada",
    ),
    "oferta.vendida": (
        "Vendiste tu entrada",
        "Alguien compró tu entrada en reventa. Te devolveremos S/ {neto} al medio con que pagaste.",
        "reventa_vendida",
    ),
    "oferta.expirada": (
        "Tu oferta de reventa terminó",
        "La función empezó sin que nadie comprara tu entrada. Vuelve a estar en Mis entradas.",
        "reventa_expirada",
    ),
    # E08 §1.2: solo si la funcion se cancelo (la retirada por el vendedor no se avisa). E08 §2 no
    # trae plantilla: solo bandeja.
    "oferta.retirada": (
        "Tu oferta de reventa se retiró",
        "La función se canceló y retiramos tu oferta de reventa.",
        None,
    ),
    # E08 §1.2 reembolso.completado: "en pago_a_vendedor_reventa, avisa al vendedor". Sin
    # plantilla en E08 §2: solo bandeja.
    "reembolso.pago_a_vendedor": (
        "Recibiste el pago de tu reventa",
        "Devolvimos S/ {monto} al medio con que pagaste tu entrada.",
        None,
    ),
    # E08 §2: con la plantilla funcion_cancelada (enlace para elegir y fecha limite).
    "funcion.cancelada": (
        "Se canceló una función de tu compra",
        "Puedes elegir el reembolso del 100 % (S/ {monto}) o cambiar a otra función de la misma "
        "película hasta el {limite}.{sugerida} Si no eliges, te devolveremos el dinero "
        "automáticamente.",
        "funcion_cancelada",
    ),
    # Sin evento propio en E02 §8 (duda 123): los avisa quien los detecta, en su transaccion.
    "reembolso.requiere_revision": (
        "Reembolso para revisar",
        "Un reembolso no se pudo completar en la pasarela y requiere revisión manual.",
        None,
    ),
    # E08 §2: bandeja de admin_ti, sin correo. Sin la cuenta: la ve en la lista de alertas.
    "antifraude.alerta_creada": (
        "Alerta antifraude",
        "Se creó una alerta antifraude ({regla}). Revísala en Alertas antifraude.",
        None,
    ),
    "comprobante.rechazado": (
        "Comprobante rechazado",
        "El proveedor rechazó un comprobante ({tipo}); requiere revisión.",
        None,
    ),
    # E08 §1.2 y §2: constancia al reclamante (bandeja si tiene cuenta, correo siempre).
    "reclamo.registrado": (
        "Registramos tu {clase} {numero}",
        "Te responderemos a más tardar el {vence}. Te enviamos la constancia por correo.",
        "reclamo_constancia",
    ),
    # E08 §1.2: el mismo evento, en la bandeja de los supervisores de la sede. Sin la fecha de
    # vencimiento: el aviso de "por vencer" es otro (``vigilar_reclamos``).
    "reclamo.registrado.sede": (
        "Nuevo {clase} en el Libro de Reclamaciones",
        "Se registró el {clase} {numero} en tu sede. Atiéndelo desde Reclamos.",
        None,
    ),
    # Sin evento en E02 §8 (como reembolso.requiere_revision): los avisa ``reclamos`` en la
    # transaccion de la respuesta y en ``vigilar_reclamos`` (dudas 318 y 319).
    "reclamo.respondido": (
        "Respondimos tu {clase} {numero}",
        "Ya está la respuesta a tu {clase} {numero}. Te la enviamos también por correo.",
        "reclamo_respuesta",
    ),
    "reclamo.por_vencer": (
        "{clase_titulo} {numero} por vencer",
        "El {clase} {numero} vence el {vence} y todavía no tiene respuesta.",
        None,
    ),
}


def _texto(evento_tipo: str, /, **valores: str) -> tuple[str, str, str | None]:
    titulo, cuerpo, plantilla = MENSAJES[evento_tipo]
    # El titulo tambien: el de aforo ("Aforo al {porcentaje} %") salia sin completar (T-047).
    return titulo.format(**valores), cuerpo.format(**valores), plantilla


def _ids(datos: Any, *campos: str) -> dict[str, Any]:
    return {c: datos[c] for c in campos if datos.get(c) is not None}


async def _a_cliente(
    sesion: AsyncSession,
    evento: Evento,
    cuenta_id: UUID,
    datos: dict[str, Any],
    *,
    con_correo: bool = True,
    **valores: str,
) -> None:
    titulo, cuerpo, plantilla = _texto(evento.tipo, **valores)
    await servicio.notificar(
        sesion, cuenta_id, evento.tipo, titulo, cuerpo, datos, f"{evento.id}:{cuenta_id}",
        evento.creado_en,
    )  # fmt: skip
    if con_correo and plantilla is not None:
        await servicio.encolar_correo(
            sesion, cuenta_id, plantilla, datos, f"{evento.id}:{plantilla}:{cuenta_id}",
            evento.creado_en,
        )  # fmt: skip


def _cuenta(datos: Any) -> UUID | None:
    valor = datos.get("cuenta_id")
    return None if valor is None else UUID(str(valor))


async def compra(sesion: AsyncSession, evento: Evento) -> None:
    """``compra.completada``, ``fallida``, ``reembolsando`` y ``reembolsada``.

    Sin cuenta (venta de taquilla, RN-26) no hay bandeja: solo el correo a ``correo_entrega``, si
    el cajero lo anoto (E08 §2 regla 1). En ``regularizacion`` no hay correo (E08 §1.2); esas
    compras nunca tienen ``correo_entrega``.
    """
    cuenta_id = _cuenta(evento.datos)
    if cuenta_id is None:
        plantilla = MENSAJES[evento.tipo][2]
        if plantilla is not None and evento.datos.get("origen") != "regularizacion":
            await _a_correo_entrega(sesion, evento, plantilla)
        return
    datos = _ids(evento.datos, "compra_id", "funcion_id", "monto_centimos")
    monto = evento.datos.get("monto_centimos")
    await _a_cliente(
        sesion,
        evento,
        cuenta_id,
        datos,
        con_correo=evento.datos.get("origen") != "regularizacion",
        monto=a_texto(int(monto)) if monto is not None else "",
    )


async def _a_correo_entrega(sesion: AsyncSession, evento: Evento, plantilla: str) -> None:
    """Sin ``correo_entrega`` no hay correo (E08 §2 regla 1)."""
    compra_id = evento.datos.get("compra_id")
    if compra_id is None:
        return
    destino = await servicio.correo_de_compra(sesion, UUID(str(compra_id)))
    if destino is None:
        return
    await servicio.encolar_correo_a(
        sesion,
        destino,
        plantilla,
        _ids(evento.datos, "compra_id", "comprobante_id", "monto_centimos"),
        f"{evento.id}:{plantilla}:compra",
        evento.creado_en,
    )


async def reembolso_solicitado(sesion: AsyncSession, evento: Evento) -> None:
    """Solo si ``medio = efectivo``: avisa que cobre en taquilla (E08 §1.2)."""
    if evento.datos.get("medio") != "efectivo" or evento.datos.get("compra_id") is None:
        return
    cuenta_id = await servicio.cuenta_de_compra(sesion, UUID(str(evento.datos["compra_id"])))
    if cuenta_id is None:
        return
    datos = _ids(evento.datos, "reembolso_id", "compra_id", "monto_centimos")
    await _a_cliente(
        sesion, evento, cuenta_id, datos, monto=a_texto(int(evento.datos["monto_centimos"]))
    )


async def oferta(sesion: AsyncSession, evento: Evento) -> None:
    """``oferta.*`` (E08 §1.2 y §2): bandeja y correo al vendedor. ``oferta.retirada`` solo si la
    funcion se cancelo. Los montos del texto salen de la oferta (el evento solo trae ids)."""
    datos = evento.datos
    if evento.tipo == "oferta.retirada" and datos.get("motivo") != "funcion_cancelada":
        return
    vendedor = datos.get("vendedor_cuenta_id")
    if vendedor is None or datos.get("oferta_id") is None:
        return
    fuente = servicio.config().contextos.get("oferta")
    aportado = None if fuente is None else await fuente(sesion, UUID(str(datos["oferta_id"])))
    valores = {} if aportado is None else aportado[0]
    await _a_cliente(
        sesion,
        evento,
        UUID(str(vendedor)),
        _ids(datos, "oferta_id"),
        precio=valores.get("precio", "?"),
        neto=valores.get("neto", "?"),
    )


async def reembolso_completado(sesion: AsyncSession, evento: Evento) -> None:
    """Solo ``pago_a_vendedor_reventa``: avisa al vendedor que ya se le pago (E08 §1.2). Los
    demas motivos los avisa ``compra.reembolsada``."""
    datos = evento.datos
    if datos.get("motivo") != "pago_a_vendedor_reventa" or datos.get("compra_id") is None:
        return
    cuenta_id = await servicio.cuenta_de_compra(sesion, UUID(str(datos["compra_id"])))
    if cuenta_id is None:
        return
    titulo, cuerpo, _ = _texto(
        "reembolso.pago_a_vendedor", monto=a_texto(int(datos["monto_centimos"]))
    )
    await servicio.notificar(
        sesion, cuenta_id, evento.tipo, titulo, cuerpo,
        _ids(datos, "reembolso_id", "compra_id", "monto_centimos"), f"{evento.id}:{cuenta_id}",
        evento.creado_en,
    )  # fmt: skip


async def comprobante_emitido(sesion: AsyncSession, evento: Evento) -> None:
    """Solo correo, con el PDF (E08 §2). Sin compra (cortesia) o sin cuenta, nada."""
    if evento.datos.get("compra_id") is None:
        return
    cuenta_id = await servicio.cuenta_de_compra(sesion, UUID(str(evento.datos["compra_id"])))
    if cuenta_id is None:
        await _a_correo_entrega(sesion, evento, "comprobante_emitido")
        return
    await servicio.encolar_correo(
        sesion,
        cuenta_id,
        "comprobante_emitido",
        _ids(evento.datos, "comprobante_id", "compra_id"),
        f"{evento.id}:comprobante_emitido:{cuenta_id}",
        evento.creado_en,
    )


async def aprobacion_solicitada(sesion: AsyncSession, evento: Evento) -> None:
    """A todos los ``gerencia_comercial`` activos menos el solicitante, con correo."""
    titulo, cuerpo, plantilla = _texto(evento.tipo, tipo=str(evento.datos.get("tipo")))
    datos = _ids(evento.datos, "solicitud_id", "tipo")
    destinatarios = await servicio.notificar_rol(
        sesion, "gerencia_comercial", evento.tipo, titulo, cuerpo, datos, str(evento.id),
        evento.creado_en, excepto=_cuenta({"cuenta_id": evento.datos.get("solicitante_id")}),
    )  # fmt: skip
    assert plantilla is not None  # noqa: S101
    for cuenta_id in destinatarios:
        await servicio.encolar_correo(
            sesion, cuenta_id, plantilla, datos, f"{evento.id}:{plantilla}:{cuenta_id}",
            evento.creado_en,
        )  # fmt: skip


async def aprobacion_resuelta(sesion: AsyncSession, evento: Evento) -> None:
    solicitante = evento.datos.get("solicitante_id")
    if solicitante is None:
        return
    await _a_cliente(
        sesion,
        evento,
        UUID(str(solicitante)),
        _ids(evento.datos, "solicitud_id", "tipo", "estado"),
        tipo=str(evento.datos.get("tipo")),
        estado=str(evento.datos.get("estado")),
    )


async def diferencia_detectada(sesion: AsyncSession, evento: Evento) -> None:
    titulo, cuerpo, _ = _texto(evento.tipo, tipo=str(evento.datos.get("tipo")))
    await servicio.notificar_rol(
        sesion, "finanzas", evento.tipo, titulo, cuerpo,
        _ids(evento.datos, "diferencia_id", "tipo"), str(evento.id), evento.creado_en,
    )  # fmt: skip


async def diferencia_de_caja(sesion: AsyncSession, evento: Evento) -> None:
    """RN-46, CB-65: bandeja de ``finanzas`` (E08 §2: sin correo)."""
    diferencia = int(evento.datos.get("diferencia_centimos", 0))
    signo = "-" if diferencia < 0 else ""
    titulo, cuerpo, _ = _texto(evento.tipo, monto=signo + a_texto(abs(diferencia)))
    await servicio.notificar_rol(
        sesion, "finanzas", evento.tipo, titulo, cuerpo,
        _ids(evento.datos, "turno_caja_id", "sede_id", "diferencia_centimos"), str(evento.id),
        evento.creado_en,
    )  # fmt: skip


async def alerta_antifraude(sesion: AsyncSession, evento: Evento) -> None:
    """E08 §1.2: bandeja a todos los ``admin_ti`` (E08 §2: sin correo). Idempotente por
    ``evento.id``, como las demas de rol."""
    titulo, cuerpo, _ = _texto(evento.tipo, regla=str(evento.datos.get("regla")))
    await servicio.notificar_rol(
        sesion, "admin_ti", evento.tipo, titulo, cuerpo,
        _ids(evento.datos, "alerta_id", "regla"), str(evento.id), evento.creado_en,
    )  # fmt: skip


def porcentaje(dentro: int, capacidad: int) -> int:
    """Entero hacia abajo: 54 de 60 es 90 (E08 §3.2 ``aforo.alerta``)."""
    return 0 if capacidad <= 0 else (dentro * 100) // capacidad


async def aforo_umbral(sesion: AsyncSession, evento: Evento) -> None:
    """RN-38: bandeja a los ``supervisor_sede`` de la sede (sin correo, E08 §2) y ``aforo.alerta``
    en ``aforo:<sede_id>`` despues del ``COMMIT``. Si el evento llega dos veces, la segunda no crea
    notificaciones ni repite la alerta."""
    datos = evento.datos
    sede_id = UUID(str(datos["sede_id"]))
    dentro, capacidad = int(datos["dentro"]), int(datos["capacidad"])
    pct = porcentaje(dentro, capacidad)
    sala = datos.get("sala_numero")
    titulo, cuerpo, _ = _texto(
        evento.tipo, porcentaje=str(pct), sala=str(sala if sala is not None else "?"),
        dentro=str(dentro), capacidad=str(capacidad),
    )  # fmt: skip
    supervisores = await cuentas.cuentas_con_rol(sesion, "supervisor_sede", sede_id)
    nuevas = False
    for cuenta_id in supervisores:
        nuevas |= await servicio.notificar(
            sesion, cuenta_id, evento.tipo, titulo, cuerpo,
            _ids(datos, "funcion_id", "sede_id", "dentro", "capacidad"),
            f"{evento.id}:{cuenta_id}", evento.creado_en,
        )  # fmt: skip
    if supervisores and not nuevas:
        return  # ya se entrego antes: ni bandeja ni alerta otra vez
    vivo = servicio.config().vivo
    if vivo is None:
        return
    alerta = {
        "funcion_id": str(datos["funcion_id"]),
        "sala_numero": sala,
        "dentro": dentro,
        "capacidad": capacidad,
        "porcentaje": pct,
    }

    async def avisar() -> None:
        await vivo.publicar(f"aforo:{sede_id}", "aforo.alerta", alerta)

    bd.al_confirmar(sesion, avisar)


async def reclamo_registrado(sesion: AsyncSession, evento: Evento) -> None:
    """E08 §1.2: constancia al reclamante (correo a la direccion del reclamo y, si lo presento con
    sesion, bandeja) y bandeja a los ``supervisor_sede`` de la sede. Sin datos personales en la
    bandeja ni en ``correo_saliente.datos``: solo ids y el numero."""
    reclamo_id = UUID(str(evento.datos["reclamo_id"]))
    sede_id = UUID(str(evento.datos["sede_id"]))
    quien = await servicio.reclamante(sesion, reclamo_id)
    if quien is None:
        return
    datos = {"reclamo_id": str(reclamo_id), "numero": quien.numero}
    if quien.cuenta_id is not None:
        titulo, cuerpo, _ = _texto(
            evento.tipo, clase=quien.clase, numero=quien.numero, vence=quien.vence
        )
        await servicio.notificar(
            sesion, quien.cuenta_id, evento.tipo, titulo, cuerpo, datos,
            f"{evento.id}:{quien.cuenta_id}", evento.creado_en,
        )  # fmt: skip
    await servicio.encolar_correo_a(
        sesion, quien.correo, "reclamo_constancia", datos, f"{evento.id}:reclamo_constancia",
        evento.creado_en,
    )  # fmt: skip
    titulo, cuerpo, _ = _texto("reclamo.registrado.sede", clase=quien.clase, numero=quien.numero)
    await servicio.notificar_rol(
        sesion, "supervisor_sede", evento.tipo, titulo, cuerpo,
        {**datos, "sede_id": str(sede_id)}, f"{evento.id}:sede", evento.creado_en, sede_id=sede_id,
    )  # fmt: skip


async def cuenta_eliminada(sesion: AsyncSession, evento: Evento) -> None:
    """E08 §1.2: borra la bandeja de la cuenta y sus correos pendientes. ``DELETE`` es idempotente:
    la segunda entrega no encuentra nada. Tambien alcanza a lo que otro suscriptor haya insertado
    para la cuenta despues del borrado (los eventos no llegan en orden)."""
    cuenta_id = _cuenta(evento.datos)
    if cuenta_id is not None:
        await repositorio.borrar_de_cuenta(sesion, cuenta_id)


SUSCRIPTORES = {
    "compra.completada": compra,
    "compra.fallida": compra,
    "compra.reembolsando": compra,
    "compra.reembolsada": compra,
    "reembolso.solicitado": reembolso_solicitado,
    "comprobante.emitido": comprobante_emitido,
    "aprobacion.solicitada": aprobacion_solicitada,
    "aprobacion.resuelta": aprobacion_resuelta,
    "conciliacion.diferencia_detectada": diferencia_detectada,
    "caja.diferencia_registrada": diferencia_de_caja,
    "aforo.umbral_alcanzado": aforo_umbral,
    "oferta.publicada": oferta,
    "oferta.vendida": oferta,
    "oferta.expirada": oferta,
    "oferta.retirada": oferta,
    "reembolso.completado": reembolso_completado,
    "antifraude.alerta_creada": alerta_antifraude,
    "reclamo.registrado": reclamo_registrado,
    "cuenta.eliminada": cuenta_eliminada,
}


async def avisar_funcion_cancelada(
    sesion: AsyncSession,
    *,
    cuenta_id: UUID | None,
    compra_id: UUID,
    opcion_id: UUID,
    monto_centimos: int,
    vence_en: datetime,
    sugerida: bool,
    ahora: datetime,
) -> None:
    """E08 §1.2 y §2: bandeja y correo ``funcion_cancelada`` al comprador de una compra con
    opcion. Lo llama ``compras`` en la transaccion que crea la opcion: asi, si la cancelacion se
    corta y se reanuda (CB-61), cada compra tiene exactamente una opcion y un aviso. La clave es la
    de la opcion (unica por compra y funcion). Sin cuenta (taquilla), solo el correo a
    ``correo_entrega``, si lo hay (E08 §2 regla 1)."""
    tipo = "funcion.cancelada"
    datos = {
        "opcion_id": str(opcion_id),
        "compra_id": str(compra_id),
        "monto_centimos": monto_centimos,
    }
    titulo, cuerpo, plantilla = _texto(
        tipo,
        monto=a_texto(monto_centimos),
        limite=vence_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M"),
        sugerida=" Te sugerimos la nueva función reprogramada." if sugerida else "",
    )
    assert plantilla is not None  # noqa: S101
    clave = f"{tipo}:{opcion_id}"
    if cuenta_id is None:
        destino = await servicio.correo_de_compra(sesion, compra_id)
        if destino is not None:
            await servicio.encolar_correo_a(
                sesion, destino, plantilla, datos, f"{clave}:{plantilla}", ahora
            )
        return
    await servicio.notificar(sesion, cuenta_id, tipo, titulo, cuerpo, datos, clave, ahora)
    await servicio.encolar_correo(
        sesion, cuenta_id, plantilla, datos, f"{clave}:{plantilla}", ahora
    )
