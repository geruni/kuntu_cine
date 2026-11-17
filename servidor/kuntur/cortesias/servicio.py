"""Cortesias (E09 §16; RF-GER-09; RN-20; S-25).

- **Cupo por funcion** (CB-64): emitidas + pendientes de aprobacion de cualquier operacion + las
  nuevas ≤ ``piso(capacidad × cortesia_cupo_pct / 100)``. Se cuenta con un candado por funcion
  (``pg_advisory_xact_lock``) tomado en orden de ``funcion_id``: dos operaciones a la vez no pasan
  las dos.
- **Hasta el umbral** se emite en la misma transaccion: apartado ``interno`` y asientos
  ``libre → apartado → vendido``, entradas a precio 0 (sin motor de precios, sin compra),
  comprobante gratuito y correo ``cortesia_emitida`` encolados (no se llama a nadie con la
  transaccion abierta).
- **Sobre el umbral** los asientos quedan ``bloqueado`` (``cortesia_pendiente``) y se pide la
  aprobacion de otro gerente; el resolutor (E03 §7.3) corre en la transaccion de la resolucion.
- Orden de bloqueo: ``solicitud_aprobacion`` → ``cortesia`` → ``apartado`` → ``asiento_funcion``
  (por ``asiento_id``) → ``entrada``.
- Los avisos en vivo (``asientos.cambiados``) salen despues del ``COMMIT`` (``bd.al_confirmar``).
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.aprobaciones import fachada as aprobaciones
from kuntur.auditoria.fachada import Actor, registrar
from kuntur.catalogo import fachada as catalogo
from kuntur.comprobantes import fachada as comprobantes
from kuntur.cortesias import dominio, repositorio
from kuntur.cuentas.fachada import Usuario, alcance_de, cliente_por_correo, exigir_sede
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.notificaciones import fachada as notificaciones
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import bd
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import ZONA_LIMA, en_lima

PLANTILLA = "cortesia_emitida"
LISTA_MAX = 200


@dataclass
class _Config:
    cifrador: Cifrador | None = None
    vivo: Any = None


_config = _Config()


def configurar(cifrador_entradas: Cifrador, vivo: Any) -> None:
    """Lo llaman ``principal`` y el ``worker``: el resolutor necesita firmar entradas y avisar."""
    _config.cifrador = cifrador_entradas
    _config.vivo = vivo


def _cifrador() -> Cifrador:
    if _config.cifrador is None:
        raise RuntimeError("cortesias sin configurar")
    return _config.cifrador


@dataclass
class _Avisos:
    """``asientos.cambiados`` por funcion, para despues del ``COMMIT``."""

    por_funcion: dict[UUID, list[dict[str, Any]]] = field(default_factory=dict)

    def de(self, funcion_id: UUID, cambios: Sequence[Any]) -> None:
        self.por_funcion.setdefault(funcion_id, []).extend(c.a_json() for c in cambios)

    def programar(self, sesion: AsyncSession) -> None:
        vivo, avisos = _config.vivo, {f: c for f, c in self.por_funcion.items() if c}
        if vivo is None or not avisos:
            return

        async def avisar() -> None:
            for funcion_id, cambios in avisos.items():
                await vivo.publicar(
                    f"funcion:{funcion_id}", "asientos.cambiados", {"cambios": cambios}
                )

        bd.al_confirmar(sesion, avisar)


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


# --- emitir (POST /admin/cortesias) ---------------------------------------------------------


async def _funciones(
    sesion: AsyncSession, usuario: Usuario, items: Sequence[dominio.Item], ahora: datetime
) -> dict[UUID, Any]:
    """Todas las funciones, con la sede leida de la base. Primero el permiso de **todas** (basta
    una de otra sede para ``SIN_PERMISO``, E09 §16) y despues su estado."""
    funciones: dict[UUID, Any] = {}
    for item in items:
        f = await catalogo.obtener_funcion(sesion, item.funcion_id)
        if f is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
        exigir_sede(usuario, dominio.PERMISO, f.sede_id)
        funciones[f.id] = f
    for f in funciones.values():
        if not dominio.admite_cortesias(f.estado, f.inicia_en, ahora):
            raise ErrorDeNegocio(
                "VALIDACION",
                "Esa funcion ya no admite cortesias.",
                errores=[{"campo": "items", "mensaje": "La función ya empezó o se canceló."}],
                funcion_id=str(f.id),
            )
    return funciones


async def _exigir_cupo(
    sesion: AsyncSession, items: Sequence[dominio.Item], funciones: dict[UUID, Any]
) -> None:
    pct = int(await parametros.valor(sesion, "cortesia_cupo_pct"))
    for item in items:  # ya en orden de funcion_id
        await repositorio.candado_funcion(sesion, item.funcion_id)
        f = funciones[item.funcion_id]
        usados = await repositorio.usados(sesion, item.funcion_id)
        if dominio.excede_cupo(int(f.capacidad), pct, usados, len(item.asiento_ids)):
            raise ErrorDeNegocio(
                "CUPO_CORTESIA_EXCEDIDO",
                "Supera el cupo de cortesias de la funcion.",
                funcion_id=str(f.id),
                cupo=dominio.cupo(int(f.capacidad), pct),
                usados=usados,
            )


async def emitir(
    sesion: AsyncSession,
    usuario: Usuario,
    motivo: str,
    items_pedidos: Sequence[dominio.Item],
    destinatario_correo: str | None,
    ahora: datetime,
) -> tuple[int, dict[str, Any]]:
    """``(201, cortesia)`` o ``(202, {codigo: REQUIERE_APROBACION, …})``."""
    items = dominio.normalizar_items(items_pedidos)
    funciones = await _funciones(sesion, usuario, items, ahora)
    await _exigir_cupo(sesion, items, funciones)
    cantidad = sum(len(i.asiento_ids) for i in items)
    masiva = dominio.es_masiva(
        cantidad, int(await parametros.valor(sesion, "cortesia_umbral_masiva"))
    )
    cortesia_id = uuid6.uuid7()
    await repositorio.insertar(
        sesion,
        cortesia_id=cortesia_id,
        solicitante_id=usuario.cuenta_id,
        motivo=motivo,
        cantidad=cantidad,
        estado="pendiente_aprobacion" if masiva else "emitida",
        destinatario_correo=destinatario_correo,
        ahora=ahora,
    )
    await repositorio.insertar_asientos(
        sesion, cortesia_id, [(i.funcion_id, a) for i in items for a in i.asiento_ids]
    )
    avisos = _Avisos()
    actor = _actor(usuario)
    resumen_auditoria = {
        "cantidad": cantidad,
        "funcion_ids": [str(i.funcion_id) for i in items],
        "con_correo": destinatario_correo is not None,
    }
    if masiva:
        # S-25: los asientos quedan apartados del publico mientras otro gerente decide.
        for item in items:
            avisos.de(
                item.funcion_id,
                await inventario.bloquear(
                    sesion,
                    item.funcion_id,
                    item.asiento_ids,
                    inventario.MOTIVO_CORTESIA_PENDIENTE,
                    ahora,
                ),
            )
        solicitud_id = await aprobaciones.solicitar(
            sesion,
            dominio.TIPO_SOLICITUD,
            cortesia_id,
            usuario.cuenta_id,
            {
                "cortesia_id": str(cortesia_id),
                "motivo": motivo,
                "cantidad": cantidad,
                "funciones": [
                    {
                        "funcion_id": str(i.funcion_id),
                        "pelicula": funciones[i.funcion_id].titulo,
                        "inicia_en": en_lima(funciones[i.funcion_id].inicia_en),
                        "asientos": len(i.asiento_ids),
                    }
                    for i in items
                ],
            },
            ahora=ahora,
        )
        await registrar(
            sesion,
            actor,
            "cortesia.solicitada",
            "cortesia",
            str(cortesia_id),
            {**resumen_auditoria, "solicitud_aprobacion_id": str(solicitud_id)},
            ahora=ahora,
        )
        avisos.programar(sesion)
        return 202, {
            "codigo": "REQUIERE_APROBACION",
            "solicitud_aprobacion_id": str(solicitud_id),
            "cortesia_id": str(cortesia_id),
        }
    lineas = await _emitir_entradas(sesion, cortesia_id, items, destinatario_correo, avisos, ahora)
    await _cerrar_emision(
        sesion, actor, cortesia_id, lineas, resumen_auditoria, destinatario_correo, ahora
    )
    avisos.programar(sesion)
    return 201, await _vista_una(sesion, cortesia_id, ahora)


async def _emitir_entradas(
    sesion: AsyncSession,
    cortesia_id: UUID,
    items: Sequence[dominio.Item],
    destinatario_correo: str | None,
    avisos: _Avisos,
    ahora: datetime,
) -> list[dict[str, Any]]:
    """Por funcion: apartado ``interno`` (sin las reglas comerciales de §3), entradas a precio 0 y
    ``apartado → vendido``. Devuelve las lineas del comprobante gratuito (precio de lista como
    valor referencial, AV-04)."""
    # Duda 234: la entrada es de la cuenta de cliente del destinatario, si existe.
    cuenta_id = (
        None
        if destinatario_correo is None
        else await cliente_por_correo(sesion, destinatario_correo)
    )
    lineas: list[dict[str, Any]] = []
    for item in items:
        funcion = await catalogo.obtener_funcion(sesion, item.funcion_id)
        ambito = await fila.ambito_de(sesion, funcion.preventa_id)
        resultado = await inventario.apartar(
            sesion,
            funcion,
            list(item.asiento_ids),
            inventario.Titular(canal="interno"),
            ambito,
            ahora,
            reglas_de_venta=False,
        )
        ap = await inventario.apartado_de(sesion, UUID(resultado.apartado["id"]), bloquear=True)
        congelados = {a.asiento_id: a for a in await inventario.asientos_congelados(sesion, ap)}
        ids = await entradas.emitir(
            sesion,
            _cifrador(),
            [
                entradas.EntradaPorEmitir(
                    funcion_id=funcion.id,
                    asiento_id=a,
                    asiento_etiqueta=congelados[a].etiqueta,
                    tipo_entrada=dominio.tipo_de_entrada(congelados[a].tipos_permitidos),
                    precio_centimos=0,
                )
                for a in item.asiento_ids
            ],
            cuenta_id=cuenta_id,
            ahora=ahora,
            cortesia_id=cortesia_id,
        )
        por_asiento = dict(zip(item.asiento_ids, ids, strict=True))
        avisos.de(funcion.id, await inventario.marcar_vendidos(sesion, ap.id, por_asiento, ahora))
        await repositorio.poner_entradas(sesion, cortesia_id, funcion.id, por_asiento)
        hora = funcion.inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M")
        lineas.extend(
            {
                "descripcion": (
                    f"Entrada de cortesía - {funcion.titulo} - {hora} - "
                    f"sala {funcion.sala_numero} - asiento {congelados[a].etiqueta}"
                )[:250],
                "cantidad": 1,
                "precio_centimos": congelados[a].precio_adulto_centimos,
            }
            for a in item.asiento_ids
        )
    return lineas


async def _cerrar_emision(
    sesion: AsyncSession,
    actor: Actor,
    cortesia_id: UUID,
    lineas: list[dict[str, Any]],
    resumen_auditoria: dict[str, Any],
    destinatario_correo: str | None,
    ahora: datetime,
) -> None:
    await registrar(
        sesion, actor, "cortesia.emitida", "cortesia", str(cortesia_id), resumen_auditoria,
        ahora=ahora,
    )  # fmt: skip
    # AV-04: boleta gratuita por el mismo camino (pendiente → emitir_comprobantes).
    await comprobantes.solicitar_comprobante_cortesia(sesion, cortesia_id, lineas, ahora)
    if destinatario_correo is not None:
        await notificaciones.enviar_correo(
            sesion,
            destinatario_correo,
            PLANTILLA,
            {"cortesia_id": str(cortesia_id)},
            f"cortesia:{cortesia_id}",
            ahora,
        )


# --- resolutor de cortesia_masiva (E03 §7.3) ----------------------------------------------


def _items_de(filas: Sequence[Any]) -> list[dominio.Item]:
    por_funcion: dict[UUID, list[UUID]] = {}
    for f in filas:
        por_funcion.setdefault(f.funcion_id, []).append(f.asiento_id)
    return [dominio.Item(fid, tuple(por_funcion[fid])) for fid in sorted(por_funcion)]


async def resolver_masiva(
    sesion: AsyncSession,
    solicitud: aprobaciones.Solicitud,
    aprobada: bool,
    actor: Actor,
    ahora: datetime,
) -> None:
    """En la transaccion de la resolucion (``aprobaciones`` ya bloqueo la solicitud: dos gerentes
    a la vez se ordenan ahi y el segundo recibe ``ESTADO_INVALIDO``, CB-63).

    Aprobar: ``bloqueado → libre → apartado → vendido`` y la misma emision que una cortesia chica.
    Rechazar: ``bloqueado → libre`` y la cortesia ``rechazada``."""
    cortesia = await repositorio.obtener(sesion, solicitud.referencia_id, bloquear=True)
    if cortesia is None or cortesia.estado != "pendiente_aprobacion":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La cortesia ya no espera aprobacion.")
    items = _items_de(await repositorio.asientos(sesion, [cortesia.id]))
    avisos = _Avisos()
    if aprobada:
        for item in items:
            f = await catalogo.obtener_funcion(sesion, item.funcion_id)
            if f is None or not dominio.admite_cortesias(f.estado, f.inicia_en, ahora):
                # Se cancelo o ya empezo mientras esperaba: no se emite; queda rechazarla.
                raise ErrorDeNegocio(
                    "ESTADO_INVALIDO",
                    "Una de las funciones ya no admite cortesias; rechaza la solicitud.",
                    funcion_id=str(item.funcion_id),
                )
    for item in items:
        cambios = await inventario.desbloquear(
            sesion, item.funcion_id, item.asiento_ids, ahora, de_cortesia=True
        )
        if cambios is None:
            # E07 §13: ``ASIENTO_NO_DISPONIBLE`` (cortesia) si sus asientos ya no estan reservados.
            raise ErrorDeNegocio(
                "ASIENTO_NO_DISPONIBLE",
                "Los asientos de la cortesia ya no estan reservados.",
                asiento_ids=[str(a) for a in item.asiento_ids],
            )
        avisos.de(item.funcion_id, cambios)
    destino = "emitida" if aprobada else "rechazada"
    if not await repositorio.pasar(sesion, cortesia.id, "pendiente_aprobacion", destino, ahora):
        raise RuntimeError("la cortesia cambio de estado con el bloqueo tomado")
    resumen = {
        "cantidad": int(cortesia.cantidad),
        "funcion_ids": [str(i.funcion_id) for i in items],
        "con_correo": cortesia.destinatario_correo is not None,
        "solicitud_aprobacion_id": str(solicitud.id),
    }
    if aprobada:
        lineas = await _emitir_entradas(
            sesion, cortesia.id, items, cortesia.destinatario_correo, avisos, ahora
        )
        await _cerrar_emision(
            sesion, actor, cortesia.id, lineas, resumen, cortesia.destinatario_correo, ahora
        )
    else:
        await registrar(
            sesion, actor, "cortesia.rechazada", "cortesia", str(cortesia.id), resumen,
            ahora=ahora,
        )  # fmt: skip
    avisos.programar(sesion)


# --- vistas (GET /admin/cortesias) ----------------------------------------------------------


def _vista(c: Any, filas: Sequence[Any], entradas_: list[dict[str, Any]]) -> dict[str, Any]:
    """Las columnas de E06 §9 con nombres de la API, mas ``items`` (los asientos por funcion) y
    ``entradas`` (con ``token_qr`` mientras esten vigentes). Duda 79 de la verificadora."""
    return {
        "id": str(c.id),
        "estado": c.estado,
        "motivo": c.motivo,
        "cantidad": int(c.cantidad),
        "destinatario_correo": c.destinatario_correo,
        "solicitante_id": str(c.solicitante_id),
        "creado_en": en_lima(c.creado_en),
        "emitida_en": None if c.emitida_en is None else en_lima(c.emitida_en),
        "items": [
            {"funcion_id": str(i.funcion_id), "asiento_ids": [str(a) for a in i.asiento_ids]}
            for i in _items_de(filas)
        ],
        "entradas": entradas_,
    }


async def _vistas(
    sesion: AsyncSession, cortesias: Sequence[Any], ahora: datetime
) -> list[dict[str, Any]]:
    ids = [c.id for c in cortesias]
    filas = await repositorio.asientos(sesion, ids)
    por_cortesia: dict[UUID, list[Any]] = {i: [] for i in ids}
    for f in filas:
        por_cortesia[f.cortesia_id].append(f)
    vistas_entradas = await entradas.vistas_de_cortesias(sesion, _cifrador(), ids, ahora)
    return [_vista(c, por_cortesia[c.id], vistas_entradas[c.id]) for c in cortesias]


async def _vista_una(sesion: AsyncSession, cortesia_id: UUID, ahora: datetime) -> dict[str, Any]:
    c = await repositorio.obtener(sesion, cortesia_id)
    assert c is not None  # noqa: S101 (recien creada en esta transaccion)
    (vista,) = await _vistas(sesion, [c], ahora)
    return vista


async def listar(
    sesion: AsyncSession,
    usuario: Usuario,
    funcion_id: UUID | None,
    desde: datetime | None,
    hasta: datetime | None,
    ahora: datetime,
) -> dict[str, Any]:
    """``{items: [cortesia]}``, las mas recientes primero (hasta 200). Con alcance de sede, la
    funcion pedida debe ser de la sede (leida de la base) y solo se ven las cortesias cuyas
    funciones son **todas** de la sede (sus entradas traen el QR)."""
    if funcion_id is not None:
        f = await catalogo.obtener_funcion(sesion, funcion_id)
        if f is None:
            raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
        exigir_sede(usuario, dominio.PERMISO, f.sede_id)
    filas = await repositorio.listar(sesion, funcion_id, desde, hasta, LISTA_MAX)
    if alcance_de(usuario, dominio.PERMISO) != "todas" and filas:
        filas = await _de_la_sede(sesion, usuario, filas)
    return {"items": await _vistas(sesion, filas, ahora)}


async def _de_la_sede(sesion: AsyncSession, usuario: Usuario, filas: list[Any]) -> list[Any]:
    asientos = await repositorio.asientos(sesion, [c.id for c in filas])
    funciones = await catalogo.funciones_para_entradas(
        sesion, sorted({a.funcion_id for a in asientos})
    )
    ajenas = {a.cortesia_id for a in asientos if funciones[a.funcion_id].sede_id != usuario.sede_id}
    return [c for c in filas if c.id not in ajenas]


# --- correo cortesia_emitida (contexto de notificaciones) -----------------------------------

ContextoCorreo = Callable[[AsyncSession, UUID], Awaitable[tuple[dict[str, str], list[Any]] | None]]


def contexto_correo(reloj: Any) -> ContextoCorreo:
    """Lo que muestra ``cortesia_emitida`` (E08 §2): por entrada, pelicula, funcion, sala, asiento
    y su codigo QR (el ``token_qr``). Sin cuenta: es todo lo que el invitado necesita en la
    puerta. No lleva el correo ni el motivo."""

    async def contexto(
        sesion: AsyncSession, cortesia_id: UUID
    ) -> tuple[dict[str, str], list[Any]] | None:
        c = await repositorio.obtener(sesion, cortesia_id)
        if c is None or c.estado != "emitida":
            return None
        vistas = (await entradas.vistas_de_cortesias(sesion, _cifrador(), [c.id], reloj.ahora()))[
            c.id
        ]
        funciones = await catalogo.funciones_para_entradas(
            sesion, sorted({UUID(v["funcion"]["id"]) for v in vistas})
        )
        bloques = []
        for v in vistas:
            f = funciones[UUID(v["funcion"]["id"])]
            hora = f.inicia_en.astimezone(ZONA_LIMA).strftime("%d/%m/%Y %H:%M")
            codigo = v["token_qr"] or "(esta entrada ya no está vigente)"
            bloques.append(
                f"{f.pelicula_titulo} - {hora} - sala {f.sala_numero} - "
                f"asiento {v['asiento_etiqueta']}\n"
                f"Código QR de la entrada: {codigo}"
            )
        return {"cantidad": str(len(vistas)), "entradas": "\n\n".join(bloques)}, []

    return contexto
