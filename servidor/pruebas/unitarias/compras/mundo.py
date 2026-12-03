"""Un mundo en memoria para probar ``compras`` sin PostgreSQL ni pasarela.

Reemplaza (con ``monkeypatch``) el repositorio de compras y lo que ``compras`` usa de las fachadas
de abajo. Las transiciones del falso respetan ``WHERE estado = <origen>`` como el SQL real.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.auditoria import fachada as auditoria
from kuntur.caja import fachada as caja
from kuntur.catalogo import fachada as catalogo
from kuntur.compras import flujo, repositorio
from kuntur.comprobantes import fachada as comprobantes
from kuntur.entradas import fachada as entradas
from kuntur.fila import fachada as fila
from kuntur.inventario import fachada as inventario
from kuntur.pagos import fachada as pagos
from kuntur.pagos import reembolsos
from kuntur.pagos import repositorio as repositorio_pagos
from kuntur.pagos.servicio import huella_peticion
from kuntur.parametros import fachada as parametros
from kuntur.plataforma import outbox
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import FallaInyectada

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)
PARAMETROS = {
    "pago_max_intentos": 3,
    "pago_gracia_seg": 120,
    "boleta_monto_dni_centimos": 70000,
    "yape_max_cargo_centimos": 200000,
    "max_asientos_por_compra": 10,
    "pase_duracion_seg": 600,
    "reembolso_plazo_min": 120,
    "taquilla_venta_hasta_min": 20,
    "ingreso_cierra_min_despues": 30,
    "apartado_duracion_seg": 480,
}


class Reloj:
    def __init__(self) -> None:
        self.momento = AHORA

    def ahora(self) -> datetime:
        return self.momento

    def avanzar(self, segundos: int) -> None:
        self.momento += timedelta(seconds=segundos)


class Fallas:
    """Como ``PuntosDeFalla``: un punto activo aborta una vez."""

    def __init__(self) -> None:
        self.activos: set[str] = set()

    async def punto(self, nombre: str) -> None:
        if nombre in self.activos:
            self.activos.discard(nombre)
            raise FallaInyectada(nombre)


class Pasarela:
    """``ServicioPagos`` falso: ``resultado`` decide lo que responde cada cobro."""

    nombre_pasarela = "simulada"

    def __init__(self, mundo: "Mundo") -> None:
        self.mundo = mundo
        self.resultado: str | None = "aprobado"  # None: sin respuesta
        self.motivo: str | None = None
        self.reintentable = True
        self.abierta = False
        self.cobros: list[UUID] = []
        self.cargos: dict[UUID, pagos.ResultadoCargo] = {}
        self.externos: list[pagos.ResultadoCargo] = []  # cargos que el sistema no hizo
        self.consulta_falla = False
        self.ventanas: list[tuple[datetime, datetime]] = []

    async def permitir_cobro(self) -> None:
        if self.abierta:
            raise ErrorDeNegocio("PASARELA_NO_DISPONIBLE", cabeceras={"Retry-After": "30"})

    async def cobrar(self, *, intento_id: UUID, monto_centimos: int, **_: Any) -> Any:
        self.cobros.append(intento_id)
        estado = self.resultado
        if estado is None:
            self.cargos[intento_id] = self._cargo(intento_id, monto_centimos, "aprobado")
            return None
        cargo = self._cargo(intento_id, monto_centimos, estado)
        self.cargos[intento_id] = cargo
        return cargo

    def _cargo(self, intento_id: UUID, monto: int, estado: Any) -> pagos.ResultadoCargo:
        return pagos.ResultadoCargo(
            estado=estado,
            referencia_pasarela=f"car_{intento_id.hex[:8]}",
            clave_idempotencia=str(intento_id),
            monto_centimos=monto,
            motivo=self.motivo if estado == "rechazado" else None,
            reintentable=self.reintentable,
        )

    async def consultar_cargo(self, intento_id: UUID) -> Any:
        if self.consulta_falla:
            raise pagos.SinRespuesta("consultar_cargo")
        return self.cargos.get(intento_id)

    async def listar_cargos(self, desde: datetime, hasta: datetime) -> list[Any]:
        if self.consulta_falla:
            raise pagos.SinRespuesta("listar_cargos")
        self.ventanas.append((desde, hasta))
        return [*self.cargos.values(), *self.externos]


class Sesion:
    def __init__(self) -> None:
        self.info: dict[str, Any] = {}  # como AsyncSession: ahi guarda al_confirmar sus acciones

    @asynccontextmanager
    async def begin_nested(self) -> AsyncIterator["Sesion"]:
        yield self


class BD:
    def __init__(self) -> None:
        self.transacciones = 0

    @asynccontextmanager
    async def transaccion(self) -> AsyncIterator[Sesion]:
        self.transacciones += 1
        yield Sesion()


class Vivo:
    def __init__(self) -> None:
        self.mensajes: list[tuple[str, str, dict[str, Any]]] = []

    async def publicar(self, canal: str, tipo: str, datos: dict[str, Any]) -> None:
        self.mensajes.append((canal, tipo, dict(datos)))


ETIQUETAS = ["E-1", "E-2", "E-3", "J-15"]


@dataclass
class Mundo:
    reloj: Reloj = field(default_factory=Reloj)
    fallas: Fallas = field(default_factory=Fallas)
    bd: BD = field(default_factory=BD)
    vivo: Vivo = field(default_factory=Vivo)
    cuenta: UUID = field(default_factory=uuid4)
    funcion: Any = None
    asientos: dict[str, Any] = field(default_factory=dict)
    apartados: dict[UUID, Any] = field(default_factory=dict)
    estados: dict[UUID, Any] = field(default_factory=dict)
    compras: dict[UUID, Any] = field(default_factory=dict)
    items: dict[UUID, list[Any]] = field(default_factory=dict)
    intentos: dict[UUID, Any] = field(default_factory=dict)
    entradas: list[Any] = field(default_factory=list)
    eventos: list[str] = field(default_factory=list)
    cupos_liberados: list[tuple[str, UUID]] = field(default_factory=list)
    sin_compra: list[str] = field(default_factory=list)
    reembolsos: list[Any] = field(default_factory=list)
    turnos: dict[UUID, Any] = field(default_factory=dict)
    movimientos: list[Any] = field(default_factory=list)
    pasarela: Pasarela = field(init=False)

    def __post_init__(self) -> None:
        self.pasarela = Pasarela(self)
        self.funcion = SimpleNamespace(
            id=uuid4(), sala_id=uuid4(), sede_id=uuid4(), estado="en_venta", sala_numero=3,
            inicia_en=AHORA + timedelta(hours=3), preventa_id=None, titulo="Los Andes en llamas",
        )  # fmt: skip
        for etiqueta in ETIQUETAS:
            tipo = "silla_ruedas" if etiqueta == "J-15" else "regular"
            self.asientos[etiqueta] = SimpleNamespace(id=uuid4(), etiqueta=etiqueta, tipo=tipo)
        for a in self.asientos.values():
            self.estados[a.id] = SimpleNamespace(estado="libre", apartado_id=None, entrada_id=None)

    @property
    def entorno(self) -> flujo.Entorno:
        return flujo.Entorno(
            bd=self.bd,  # type: ignore[arg-type]
            reloj=self.reloj,  # type: ignore[arg-type]
            fallas=self.fallas,  # type: ignore[arg-type]
            redis=None,
            pagos=self.pasarela,  # type: ignore[arg-type]
            cifrador_entradas=None,  # type: ignore[arg-type]
            cifrador_datos=Cifrador(b"k" * 32),
            vivo=self.vivo,
        )

    def usuario(self, cuenta: UUID | None = None) -> Any:
        return SimpleNamespace(
            cuenta_id=cuenta or self.cuenta, es_cliente=True, rol="cliente", sede_id=None,
            tipo="cliente", mfa_verificado_en=None, debe_cambiar_contrasena=False,
        )  # fmt: skip

    def cajero(self, cuenta: UUID | None = None, *, con_turno: bool = True) -> Any:
        """Un cajero de la sede de la funcion; con turno abierto si ``con_turno``."""
        c = SimpleNamespace(
            cuenta_id=cuenta or uuid4(), es_cliente=False, rol="cajero",
            sede_id=self.funcion.sede_id, tipo="personal", mfa_verificado_en=AHORA,
            debe_cambiar_contrasena=False,
        )  # fmt: skip
        if con_turno:
            t = caja.Turno(id=uuid4(), cajero_id=c.cuenta_id, sede_id=c.sede_id, estado="abierto")
            self.turnos[t.id] = t
        return c

    def turno_de(self, cajero: Any) -> Any:
        return next(
            t
            for t in self.turnos.values()
            if t.cajero_id == cajero.cuenta_id and t.estado == "abierto"
        )

    # --- preparar --------------------------------------------------------------------

    def apartar(self, etiquetas: list[str], cuenta: UUID | None = None, turno: Any = None) -> Any:
        ap = SimpleNamespace(
            id=uuid4(), funcion_id=self.funcion.id,
            cuenta_id=None if turno is not None else cuenta or self.cuenta,
            canal="web" if turno is None else "taquilla",
            turno_caja_id=None if turno is None else turno.id,
            estado="activo", ambito_fila="general", creado_en=self.reloj.ahora(),
            vence_en=self.reloj.ahora() + timedelta(seconds=480),
        )  # fmt: skip
        ap.etiquetas = etiquetas
        self.apartados[ap.id] = ap
        for e in etiquetas:
            fila_ = self.estados[self.asientos[e].id]
            fila_.estado, fila_.apartado_id = "apartado", ap.id
        return ap

    async def comprar(
        self, etiquetas: list[str] | None = None, tipos: list[str] | None = None, **otros: Any
    ) -> dict[str, Any]:
        etiquetas = etiquetas or ["E-1", "E-2"]
        ap = self.apartar(etiquetas)
        tipos = tipos or ["adulto"] * len(etiquetas)
        pedido = flujo.PedidoCompra(
            apartado_id=ap.id,
            items=[(self.asientos[e].id, t) for e, t in zip(etiquetas, tipos, strict=True)],
            comprobante_tipo=otros.pop("comprobante_tipo", "boleta"),
            **otros,
        )
        return await flujo.crear(Sesion(), self.entorno, self.usuario(), pedido, self.reloj.ahora())  # type: ignore[arg-type]

    async def pagar(self, compra_id: str, clave: UUID | None = None, **otros: Any) -> Any:
        return await flujo.pagar(
            self.entorno,
            self.usuario(otros.pop("cuenta", None)),
            UUID(compra_id),
            clave=clave or uuid4(),
            medio=otros.pop("medio", "yape"),
            token=otros.pop("token", "tok_1"),
        )

    def compra(self, compra_id: str | UUID) -> Any:
        return self.compras[UUID(str(compra_id))]

    # --- instalar los falsos ----------------------------------------------------------

    async def _comprobantes_de(self, _: Any, compra_id: UUID) -> list[dict[str, Any]]:
        # Los comprobantes se prueban en su modulo (T-026); aqui la compra solo los lista.
        return []

    def instalar(self, mp: pytest.MonkeyPatch) -> None:
        r = repositorio
        mp.setattr(r, "insertar", self._insertar)
        mp.setattr(r, "insertar_items", self._insertar_items)
        mp.setattr(r, "obtener", self._obtener)
        mp.setattr(r, "de_apartado", self._de_apartado)
        mp.setattr(r, "items", self._items)
        mp.setattr(r, "receptor", self._obtener)
        mp.setattr(r, "pasar", self._pasar)
        mp.setattr(r, "sumar_rechazo", self._sumar_rechazo)
        mp.setattr(r, "de_cuenta", self._de_cuenta)
        mp.setattr(r, "codigos", self._codigos)
        mp.setattr(r, "cobradas_antes_de", self._cobradas)
        mp.setattr(r, "para_cuadre", self._para_cuadre)
        mp.setattr(pagos, "intento_por_clave", self._por_clave)
        mp.setattr(pagos, "intentos_de_compra", self._de_compra)
        mp.setattr(pagos, "intento", self._intento)
        mp.setattr(pagos, "registrar_intento", self._registrar)
        mp.setattr(pagos, "aplicar_resultado", self._aplicar)
        mp.setattr(pagos, "intentos_en_proceso_antes_de", self._en_proceso_antes)
        # pagos.aplicar_cargo (paso C) lee el intento y registra el pago sin compra por dentro.
        mp.setattr(repositorio_pagos, "obtener", self._intento)
        mp.setattr(reembolsos, "registrar_pago_sin_compra", self._sin_compra)
        mp.setattr(inventario, "apartado_de", self._apartado)
        mp.setattr(inventario, "asientos_congelados", self._congelados)
        mp.setattr(inventario, "bloquear_asientos_de_apartado", self._bloquear)
        mp.setattr(inventario, "marcar_vendidos", self._vender)
        mp.setattr(inventario, "liberar_apartado", self._liberar)
        mp.setattr(inventario, "vencidos", self._vencidos)
        mp.setattr(inventario, "bloquear_vendidos", self._bloquear_vendidos)
        mp.setattr(inventario, "liberar_vendidos", self._liberar_vendidos)
        mp.setattr(pagos, "solicitar_reembolso", self._solicitar)
        mp.setattr(pagos, "reembolsos_de_compra", self._reembolsos_de)
        mp.setattr(entradas, "de_compra", self._entradas_de)
        mp.setattr(entradas, "anular", self._anular)
        mp.setattr(catalogo, "obtener_funcion", self._funcion)
        mp.setattr(catalogo, "plano_de_sala", self._plano)
        mp.setattr(entradas, "emitir", self._emitir)
        mp.setattr(entradas, "vistas_de_compra", self._vistas)
        mp.setattr(parametros, "valor", self._valor)
        mp.setattr(outbox, "publicar", self._publicar)
        mp.setattr(fila, "liberar_cupo", self._liberar_cupo)
        mp.setattr(flujo, "_resumen_funciones", [])
        mp.setattr(comprobantes, "resumenes_de_compra", self._comprobantes_de)
        mp.setattr(r, "por_codigo", self._por_codigo)
        mp.setattr(r, "item", self._item)
        mp.setattr(r, "regularizacion_abierta", self._regularizacion_abierta)
        mp.setattr(r, "sin_apartado_vencidas", self._sin_apartado_vencidas)
        mp.setattr(r, "correo_entrega", self._correo_entrega)
        mp.setattr(caja, "exigir_turno", self._exigir_turno)
        mp.setattr(caja, "turno", self._turno)
        mp.setattr(caja, "registrar_movimiento", self._movimiento)
        mp.setattr(entradas, "obtener", self._entrada)
        mp.setattr(entradas, "regularizar", self._regularizar)
        mp.setattr(entradas, "una", self._una)
        mp.setattr(pagos, "registrar_efectivo", self._efectivo)
        mp.setattr(pagos, "reembolso", self._reembolso)
        mp.setattr(pagos, "pagar_en_taquilla", self._pagar_en_taquilla)
        mp.setattr(flujo, "exigir_permiso", self._exigir_permiso)
        mp.setattr(auditoria, "registrar", self._auditar)

    # cuentas: la matriz real (E10 §4), sin segundo factor que mirar
    def _exigir_permiso(self, usuario: Any, permiso: str, sede_id: Any = None) -> None:
        if usuario.es_cliente or usuario.rol != "cajero" or sede_id != usuario.sede_id:
            raise ErrorDeNegocio("SIN_PERMISO")

    async def _auditar(self, _s: Any, _a: Any, accion: str, *_: Any, **__: Any) -> int:
        self.eventos.append(f"auditoria:{accion}")
        return 1

    # caja
    async def _exigir_turno(self, _s: Any, usuario: Any) -> Any:
        for t in self.turnos.values():
            if t.cajero_id == usuario.cuenta_id and t.estado == "abierto":
                return t
        raise ErrorDeNegocio("TURNO_CAJA_REQUERIDO")

    async def _turno(self, _s: Any, turno_id: UUID) -> Any:
        return self.turnos.get(turno_id)

    async def _movimiento(
        self, _s: Any, turno_id: UUID, tipo: str, medio: str, monto: int, _a: Any, **k: Any
    ) -> None:
        self.movimientos.append(
            SimpleNamespace(turno_id=turno_id, tipo=tipo, medio=medio, monto=monto, **k)
        )

    # compras (taquilla)
    async def _por_codigo(self, _s: Any, codigo: str) -> Any:
        return next((c for c in self.compras.values() if c.codigo == codigo), None)

    async def _item(self, _s: Any, item_id: UUID) -> Any:
        return next((i for fs in self.items.values() for i in fs if i.id == item_id), None)

    async def _regularizacion_abierta(self, _s: Any, entrada_id: UUID) -> bool:
        return any(
            c.entrada_regularizada_id == entrada_id and c.estado in ("iniciada", "cobrada")
            for c in self.compras.values()
        )

    async def _sin_apartado_vencidas(self, _s: Any, ahora: datetime, _n: int) -> list[UUID]:
        return [
            c.id for c in self.compras.values()
            if c.origen in ("regularizacion", "reventa") and c.estado == "iniciada"
            and c.vence_en <= ahora
        ]  # fmt: skip

    async def _correo_entrega(self, _s: Any, compra_id: UUID) -> Any:
        return self.compras[compra_id].correo_entrega

    # entradas
    async def _entrada(self, _s: Any, entrada_id: UUID, **_: Any) -> Any:
        return next((e for e in self.entradas if e.id == entrada_id), None)

    async def _regularizar(self, _s: Any, entrada_id: UUID) -> bool:
        e = await self._entrada(None, entrada_id)
        if e is None or e.estado != "vigente" or e.tipo_entrada == "adulto" or e.es_cortesia:
            return False
        e.tipo_entrada, e.requiere_documento = "adulto", False
        return True

    async def _una(self, _s: Any, _c: Any, entrada_id: UUID, _a: Any) -> Any:
        e = await self._entrada(None, entrada_id)
        vista = {
            "id": str(e.id),
            "tipo_entrada": e.tipo_entrada,
            "requiere_documento": e.requiere_documento,
        }
        return e, self.funcion, vista

    # pagos (taquilla)
    async def _efectivo(self, _s: Any, **d: Any) -> Any:
        if any(
            i.compra_id == d["compra_id"] and i.clave_idempotencia == d["clave_idempotencia"]
            for i in self.intentos.values()
        ):
            raise ErrorDeNegocio("IDEMPOTENCIA_EN_CURSO")
        i = SimpleNamespace(
            id=uuid4(), compra_id=d["compra_id"], clave_idempotencia=d["clave_idempotencia"],
            huella_peticion=huella_peticion("efectivo", d["monto_recibido"]), medio="efectivo",
            pasarela="caja", estado="aprobado", monto_centimos=d["monto_centimos"],
            referencia_pasarela=None, motivo_rechazo=None, reintentable=None,
            resuelto_por="caja", creado_en=d["ahora"], resuelto_en=d["ahora"],
        )  # fmt: skip
        self.intentos[i.id] = i
        return i

    async def _reembolso(self, _s: Any, reembolso_id: UUID) -> Any:
        return next((r for r in self.reembolsos if r.id == reembolso_id), None)

    async def _pagar_en_taquilla(
        self, _s: Any, reembolso_id: UUID, _actor: Any, ahora: datetime
    ) -> Any:
        r = await self._reembolso(None, reembolso_id)
        if r.estado != "pendiente_en_taquilla":
            raise ErrorDeNegocio("ESTADO_INVALIDO")
        r.estado, r.completado_en = "completado", ahora
        self.eventos.append("reembolso.completado")
        return r

    # compras
    async def _insertar(self, _s: Any, datos: dict[str, Any]) -> None:
        apartado = datos.get("apartado_id")
        if apartado is not None and any(c.apartado_id == apartado for c in self.compras.values()):
            raise repositorio.ApartadoConCompra
        base = {
            "origen": "venta", "estado": "iniciada", "rechazos": 0, "motivo_fin": None,
            "cobrada_en": None, "completada_en": None, "finalizada_en": None,
            "turno_caja_id": None, "entrada_regularizada_id": None, "oferta_reventa_id": None,
        }  # fmt: skip
        self.compras[datos["id"]] = SimpleNamespace(**{**base, **datos})

    async def _insertar_items(self, _s: Any, filas: list[dict[str, Any]]) -> None:
        for f in filas:
            self.items.setdefault(f["compra_id"], []).append(SimpleNamespace(**f))

    async def _obtener(self, _s: Any, compra_id: UUID, **_: Any) -> Any:
        return self.compras.get(compra_id)

    async def _de_apartado(self, _s: Any, apartado_id: UUID, **_: Any) -> Any:
        return next((c for c in self.compras.values() if c.apartado_id == apartado_id), None)

    async def _items(self, _s: Any, compra_id: UUID) -> list[Any]:
        return sorted(self.items.get(compra_id, []), key=lambda i: i.asiento_id)

    async def _pasar(
        self, _s: Any, compra_id: UUID, origen: str, destino: str, ahora: datetime, **k: Any
    ) -> bool:
        c = self.compras[compra_id]
        if c.estado != origen:
            return False
        c.estado = destino
        if k.get("motivo_fin"):
            c.motivo_fin = k["motivo_fin"]
        if destino == "cobrada":
            c.cobrada_en = ahora
        return True

    async def _sumar_rechazo(self, _s: Any, compra_id: UUID) -> int:
        self.compras[compra_id].rechazos += 1
        return int(self.compras[compra_id].rechazos)

    async def _de_cuenta(self, _s: Any, cuenta: UUID, n: int, antes: Any) -> list[Any]:
        propias = sorted(
            (c for c in self.compras.values() if c.cuenta_id == cuenta),
            key=lambda c: (c.creado_en, c.id),
            reverse=True,
        )
        if antes is not None:
            propias = [c for c in propias if (c.creado_en, c.id) < antes]
        return propias[:n]

    async def _codigos(self, _s: Any, ids: list[UUID]) -> dict[UUID, str]:
        return {i: self.compras[i].codigo for i in ids if i in self.compras}

    async def _cobradas(self, _s: Any, limite: datetime, _n: int) -> list[UUID]:
        cobradas = [c for c in self.compras.values() if c.estado == "cobrada"]
        return [c.id for c in cobradas if c.cobrada_en < limite]

    async def _para_cuadre(self, _s: Any, ids: list[UUID]) -> dict[UUID, Any]:
        return {i: self.compras[self.intentos[i].compra_id] for i in ids if i in self.intentos}

    # pagos
    async def _por_clave(self, _s: Any, compra_id: UUID, clave: UUID) -> Any:
        return next(
            (
                i
                for i in self.intentos.values()
                if i.compra_id == compra_id and i.clave_idempotencia == clave
            ),
            None,
        )

    async def _de_compra(self, _s: Any, compra_id: UUID) -> list[Any]:
        return sorted(
            (i for i in self.intentos.values() if i.compra_id == compra_id),
            key=lambda i: i.creado_en,
        )

    async def _intento(self, _s: Any, intento_id: UUID, **_: Any) -> Any:
        return self.intentos.get(intento_id)

    async def _sin_compra(self, _s: Any, cargo: Any, pasarela: str, _a: Any) -> Any:
        clave = f"sin_compra:{pasarela}:{cargo.referencia_pasarela}"
        if clave in self.sin_compra:
            return None
        self.sin_compra.append(clave)
        return uuid4()

    async def _registrar(self, _s: Any, **datos: Any) -> Any:
        compra_id = datos["compra_id"]
        if any(
            i.compra_id == compra_id and i.estado == "en_proceso" for i in self.intentos.values()
        ):
            raise ErrorDeNegocio("ESTADO_INVALIDO")
        intento = SimpleNamespace(
            id=uuid4(), compra_id=compra_id, clave_idempotencia=datos["clave_idempotencia"],
            huella_peticion=huella_peticion(datos["medio"], datos["token"]),
            medio=datos["medio"], estado="en_proceso", monto_centimos=datos["monto_centimos"],
            motivo_rechazo=None, reintentable=None, creado_en=datos["ahora"],
            referencia_pasarela=None,
        )  # fmt: skip
        self.intentos[intento.id] = intento
        return intento

    async def _aplicar(
        self, _s: Any, intento_id: UUID, resultado: Any, origen: str, _ahora: Any
    ) -> bool:
        i = self.intentos[intento_id]
        if resultado.estado == "pendiente" or i.estado != "en_proceso":
            return False
        i.estado = resultado.estado
        i.resuelto_por = origen
        i.motivo_rechazo = resultado.motivo
        i.reintentable = resultado.reintentable if resultado.estado == "rechazado" else None
        return True

    async def _en_proceso_antes(self, _s: Any, limite: datetime, _n: int) -> list[Any]:
        abiertos = [i for i in self.intentos.values() if i.estado == "en_proceso"]
        return [i for i in abiertos if i.creado_en < limite]

    # inventario
    async def _apartado(self, _s: Any, apartado_id: UUID, **_: Any) -> Any:
        return self.apartados.get(apartado_id)

    async def _congelados(self, _s: Any, ap: Any) -> list[Any]:
        resultado = []
        for e in ap.etiquetas:
            a = self.asientos[e]
            silla = a.tipo == "silla_ruedas"
            resultado.append(
                inventario.AsientoCongelado(
                    asiento_id=a.id, etiqueta=e, tipo=a.tipo, precio_adulto_centimos=1800,
                    precios_por_tipo={"adulto": 1800, "nino": 1250, "discapacidad": 1250},
                    tipos_permitidos=["discapacidad"] if silla else ["adulto", "nino"],
                    detalle_precio={"base": 1800},
                )
            )  # fmt: skip
        return resultado

    async def _bloquear(self, _s: Any, apartado_id: UUID) -> list[UUID]:
        suyos = [i for i, f in self.estados.items() if f.apartado_id == apartado_id]
        return sorted(i for i in suyos if self.estados[i].estado == "apartado")

    async def _vender(self, _s: Any, apartado_id: UUID, por: dict[UUID, UUID], _a: Any) -> Any:
        cambios = []
        for asiento, entrada in por.items():
            f = self.estados[asiento]
            assert f.apartado_id == apartado_id and f.estado == "apartado"
            f.estado, f.apartado_id, f.entrada_id = "vendido", None, entrada
            cambios.append(inventario.Cambio(asiento, "vendido", 2))
        self.apartados[apartado_id].estado = "convertido"
        return cambios

    async def _liberar(self, _s: Any, apartado_id: UUID, motivo: str, _a: Any) -> Any:
        ap = self.apartados.get(apartado_id)
        if ap is None or ap.estado != "activo":
            return None
        ap.estado = motivo
        cambios = []
        for asiento, f in self.estados.items():
            if f.apartado_id == apartado_id:
                f.estado, f.apartado_id = "libre", None
                cambios.append(inventario.Cambio(asiento, "libre", 2))
        self.eventos.append("apartado.liberado")
        return cambios

    async def _bloquear_vendidos(self, _s: Any, _f: UUID, entrada_ids: list[UUID]) -> list[UUID]:
        return sorted(a for a, f in self.estados.items() if f.entrada_id in entrada_ids)

    async def _liberar_vendidos(self, _s: Any, _f: UUID, entrada_ids: list[UUID], _a: Any) -> Any:
        cambios = []
        for asiento, f in self.estados.items():
            if f.estado == "vendido" and f.entrada_id in entrada_ids:
                f.estado, f.entrada_id = "libre", None
                cambios.append(inventario.Cambio(asiento, "libre", 3))
        return cambios

    async def _solicitar(
        self, _s: Any, intento_id: UUID, monto: int, motivo: str, entradas_: list[UUID],
        clave: str, ahora: datetime, **k: Any,
    ) -> UUID:  # fmt: skip
        previo = next((r for r in self.reembolsos if r.clave_idempotencia == clave), None)
        if previo is not None:
            return UUID(str(previo.id))
        intento = self.intentos[intento_id]
        assert intento.estado == "aprobado"
        total = sum(r.monto_centimos for r in self.reembolsos if r.intento_pago_id == intento_id)
        if total + monto > intento.monto_centimos:
            raise pagos.ReembolsoExcedido(str(intento_id))
        r = SimpleNamespace(
            id=uuid4(), compra_id=intento.compra_id, intento_pago_id=intento_id, motivo=motivo,
            monto_centimos=monto, medio=intento.medio, estado="pendiente",
            clave_idempotencia=clave, entradas=list(entradas_), creado_en=ahora,
            completado_en=None, solicitado_por=k.get("solicitado_por"),
        )  # fmt: skip
        self.reembolsos.append(r)
        self.eventos.append("reembolso.solicitado")
        return UUID(str(r.id))

    async def _reembolsos_de(self, _s: Any, compra_id: UUID) -> list[Any]:
        return [r for r in self.reembolsos if r.compra_id == compra_id]

    async def _entradas_de(self, _s: Any, compra_id: UUID) -> list[Any]:
        return [e for e in self.entradas if e.compra_id == compra_id]

    async def _anular(self, _s: Any, ids: list[UUID], motivo: str, _a: Any) -> list[UUID]:
        hechas = []
        for e in self.entradas:
            if e.id in ids and e.estado == "vigente":
                e.estado, e.motivo_anulacion = "anulada", motivo
                hechas.append(e.id)
        self.eventos.extend("entrada.anulada" for _ in hechas)
        return hechas

    async def _vencidos(self, _s: Any, ahora: datetime) -> list[UUID]:
        activos = [a for a in self.apartados.values() if a.estado == "activo"]
        return [a.id for a in activos if a.vence_en <= ahora]

    # catalogo, entradas, parametros, outbox, fila
    async def _funcion(self, *_: Any) -> Any:
        return self.funcion

    async def _plano(self, *_: Any) -> list[Any]:
        return list(self.asientos.values())

    async def _emitir(self, _s: Any, _c: Any, items: list[Any], **k: Any) -> list[UUID]:
        ocupados = {(e.funcion_id, e.asiento_id) for e in self.entradas}
        ids = []
        for item in items:
            if (item.funcion_id, item.asiento_id) in ocupados:
                raise RuntimeError("entrada_viva_uq")  # INV-01
            e = SimpleNamespace(
                id=uuid4(), compra_id=k["compra_id"], estado="vigente", motivo_anulacion=None,
                es_cortesia=False, requiere_documento=item.tipo_entrada != "adulto",
                **item.__dict__,
            )  # fmt: skip
            self.entradas.append(e)
            ids.append(e.id)
        self.eventos.extend("entrada.emitida" for _ in items)
        return ids

    async def _vistas(self, _s: Any, _c: Any, compra_id: UUID, _a: Any) -> list[dict[str, Any]]:
        return [
            {"id": str(e.id), "asiento_etiqueta": e.asiento_etiqueta, "estado": e.estado}
            for e in self.entradas
            if e.compra_id == compra_id
        ]

    async def _valor(self, _s: Any, clave: str) -> int:
        return PARAMETROS[clave]

    async def _publicar(self, _s: Any, tipo: str, *_: Any, **__: Any) -> UUID:
        self.eventos.append(tipo)
        return uuid4()

    async def _liberar_cupo(self, _r: Any, ambito: str, cuenta: UUID) -> None:
        self.cupos_liberados.append((ambito, cuenta))
