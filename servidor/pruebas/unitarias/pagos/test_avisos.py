"""Aviso de la pasarela, pago sin compra y confirmacion de reembolsos sin base de datos (T-024).

La sesion falsa responde por el comienzo de cada SQL: lo que se prueba es el orden de las
decisiones (firma antes que nada, aviso repetido sin efecto, reembolso ya creado → nada), no el
SQL, que cubre la integracion.
"""

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.auditoria import fachada as auditoria
from kuntur.pagos import avisos, reembolsos
from kuntur.pagos import repositorio as repositorio_pagos
from kuntur.pagos.puertos import AvisoPasarela, FirmaInvalida, ResultadoCargo, ResultadoReembolso
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import FallaInyectada

AHORA = datetime(2026, 11, 19, 15, tzinfo=UTC)


class Resultado:
    def __init__(self, valor: Any = None, fila: Any = None) -> None:
        self.valor, self.fila = valor, fila

    def scalar_one_or_none(self) -> Any:
        return self.valor

    def first(self) -> Any:
        return self.fila


class Sesion:
    """``respuestas``: (prefijo del SQL, funcion de los parametros → Resultado)."""

    def __init__(self, respuestas: list[tuple[str, Callable[[dict[str, Any]], Resultado]]]):
        self.respuestas = respuestas
        self.info: dict[str, Any] = {}
        self.sql: list[str] = []

    async def execute(self, sql: Any, parametros: dict[str, Any] | None = None) -> Resultado:
        texto = " ".join(str(sql).split())
        self.sql.append(texto)
        for prefijo, responder in self.respuestas:
            if texto.startswith(prefijo):
                return responder(parametros or {})
        return Resultado()


class BD:
    def __init__(self, sesion: Sesion) -> None:
        self.sesion = sesion

    @asynccontextmanager
    async def transaccion(self) -> AsyncIterator[Sesion]:
        yield self.sesion


class Reloj:
    def ahora(self) -> datetime:
        return AHORA


class Fallas:
    def __init__(self, activo: str | None = None) -> None:
        self.activo = activo

    async def punto(self, nombre: str) -> None:
        if nombre == self.activo:
            raise FallaInyectada(nombre)


def _cargo(clave: str, estado: str = "aprobado", medio: str | None = "yape") -> ResultadoCargo:
    return ResultadoCargo(
        estado=estado,  # type: ignore[arg-type]
        referencia_pasarela="car_1",
        clave_idempotencia=clave,
        monto_centimos=3600,
        motivo=None,
        reintentable=False,
        medio=medio,
    )


class Pasarela:
    def __init__(self, aviso: AvisoPasarela | None) -> None:
        self.aviso = aviso
        self.cuerpos: list[bytes] = []

    def verificar_aviso(self, *, cabeceras: Any, cuerpo: bytes) -> AvisoPasarela:
        self.cuerpos.append(cuerpo)
        if self.aviso is None:
            raise FirmaInvalida
        return self.aviso


def _entorno(aviso: AvisoPasarela | None, sesion: Sesion, falla: str | None = None) -> Any:
    servicio = SimpleNamespace(nombre_pasarela="simulada", pasarela=Pasarela(aviso))
    return avisos.EntornoAvisos(
        bd=BD(sesion),  # type: ignore[arg-type]
        reloj=Reloj(),  # type: ignore[arg-type]
        fallas=Fallas(falla),  # type: ignore[arg-type]
        servicio=servicio,  # type: ignore[arg-type]
    )


def _aviso(cargo: ResultadoCargo | None = None, tipo: str = "cargo.aprobado") -> AvisoPasarela:
    return AvisoPasarela(evento_id="evt_1", tipo=tipo, creado_en=None, cuerpo={}, cargo=cargo)


@pytest.fixture
def receptor() -> Iterator[list[tuple[UUID, str, str]]]:
    llamadas: list[tuple[UUID, str, str]] = []

    async def recibir(intento_id: UUID, resultado: ResultadoCargo, origen: str) -> None:
        llamadas.append((intento_id, resultado.estado, origen))

    avisos.registrar_receptor(recibir)
    yield llamadas
    avisos._receptores.clear()


def _intento(intento_id: UUID, estado: str = "en_proceso") -> Any:
    return SimpleNamespace(id=intento_id, estado=estado)


# --- recibir_aviso -------------------------------------------------------------------


async def test_firma_invalida_no_toca_la_base() -> None:
    sesion = Sesion([])
    with pytest.raises(ErrorDeNegocio) as e:
        await avisos.recibir_aviso(_entorno(None, sesion), "simulada", {}, b"{}")
    assert e.value.codigo == "FIRMA_INVALIDA"
    assert sesion.sql == []


async def test_pasarela_desconocida_o_sin_configurar_es_no_encontrado() -> None:
    sesion = Sesion([])
    with pytest.raises(ErrorDeNegocio) as e:
        await avisos.recibir_aviso(_entorno(_aviso(), sesion), "mercadopago", {}, b"{}")
    assert e.value.codigo == "NO_ENCONTRADO"
    sin = avisos.EntornoAvisos(bd=None, reloj=None, fallas=None, servicio=None)  # type: ignore[arg-type]
    with pytest.raises(ErrorDeNegocio):
        await avisos.recibir_aviso(sin, "simulada", {}, b"{}")


async def test_verifica_el_cuerpo_exacto(
    monkeypatch: pytest.MonkeyPatch, receptor: list[Any]
) -> None:
    intento_id = uuid4()
    sesion = Sesion([("INSERT INTO webhook_pasarela", lambda _p: Resultado(uuid4()))])
    monkeypatch.setattr(repositorio_pagos, "obtener", _devuelve(_intento(intento_id)))
    entorno = _entorno(_aviso(_cargo(str(intento_id))), sesion)
    await avisos.recibir_aviso(entorno, "simulada", {}, b'{"a": 1 }')
    assert entorno.servicio.pasarela.cuerpos == [b'{"a": 1 }']
    assert receptor == [(intento_id, "aprobado", "aviso")]
    assert sesion.sql[-1].startswith("UPDATE webhook_pasarela SET procesado_en")


async def test_aviso_repetido_y_procesado_no_tiene_efecto(receptor: list[Any]) -> None:
    sesion = Sesion(
        [
            ("INSERT INTO webhook_pasarela", lambda _p: Resultado(None)),
            ("SELECT procesado_en", lambda _p: Resultado(AHORA)),
        ]
    )
    await avisos.recibir_aviso(_entorno(_aviso(_cargo(str(uuid4()))), sesion), "simulada", {}, b"")
    assert receptor == []
    assert not any(s.startswith("UPDATE") for s in sesion.sql)


async def test_aviso_recibido_sin_procesar_se_procesa(
    monkeypatch: pytest.MonkeyPatch, receptor: list[Any]
) -> None:
    intento_id = uuid4()
    sesion = Sesion(
        [
            ("INSERT INTO webhook_pasarela", lambda _p: Resultado(None)),
            ("SELECT procesado_en", lambda _p: Resultado(None)),
        ]
    )
    monkeypatch.setattr(repositorio_pagos, "obtener", _devuelve(_intento(intento_id)))
    await avisos.recibir_aviso(
        _entorno(_aviso(_cargo(str(intento_id))), sesion), "simulada", {}, b""
    )
    assert receptor == [(intento_id, "aprobado", "aviso")]


async def test_cae_antes_de_procesar_y_no_marca(receptor: list[Any]) -> None:
    sesion = Sesion([("INSERT INTO webhook_pasarela", lambda _p: Resultado(uuid4()))])
    entorno = _entorno(_aviso(_cargo(str(uuid4()))), sesion, falla="aviso_antes_de_procesar")
    with pytest.raises(FallaInyectada):
        await avisos.recibir_aviso(entorno, "simulada", {}, b"")
    assert receptor == []
    assert not any(s.startswith("UPDATE") for s in sesion.sql)


async def test_aviso_de_reembolso_completa_el_reembolso(monkeypatch: pytest.MonkeyPatch) -> None:
    confirmados: list[str] = []

    async def confirmar(_s: Any, clave: str, _ref: Any, _a: Any) -> bool:
        confirmados.append(clave)
        return True

    monkeypatch.setattr(reembolsos, "confirmar_reembolso", confirmar)
    reembolso = ResultadoReembolso(
        estado="completado",
        referencia_pasarela="ree_1",
        clave_idempotencia="r-1",
        monto_centimos=100,
        referencia_cargo="car_1",
    )
    aviso = AvisoPasarela(
        evento_id="e", tipo="reembolso.completado", creado_en=None, cuerpo={}, reembolso=reembolso
    )
    sesion = Sesion([("INSERT INTO webhook_pasarela", lambda _p: Resultado(uuid4()))])
    await avisos.recibir_aviso(_entorno(aviso, sesion), "simulada", {}, b"")
    assert confirmados == ["r-1"]


async def test_aviso_de_tipo_desconocido_se_marca_sin_efecto(receptor: list[Any]) -> None:
    sesion = Sesion([("INSERT INTO webhook_pasarela", lambda _p: Resultado(uuid4()))])
    await avisos.recibir_aviso(_entorno(_aviso(tipo="cargo.otro"), sesion), "simulada", {}, b"")
    assert receptor == []
    assert sesion.sql[-1].startswith("UPDATE webhook_pasarela")


# --- aplicar_cargo -------------------------------------------------------------------


def _devuelve(valor: Any) -> Any:
    async def f(*_a: Any, **_k: Any) -> Any:
        return valor

    return f


async def test_aplicar_cargo_sin_intento_registra_el_pago_sin_compra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registrados: list[str] = []

    async def registrar(_s: Any, cargo: ResultadoCargo, pasarela: str, _a: Any) -> UUID:
        registrados.append(f"{pasarela}:{cargo.referencia_pasarela}")
        return uuid4()

    monkeypatch.setattr(reembolsos, "registrar_pago_sin_compra", registrar)
    monkeypatch.setattr(repositorio_pagos, "obtener", _devuelve(None))
    bd = BD(Sesion([]))
    # Clave que no es un UUID (cargo externo) y clave de un intento que no existe.
    for clave in ("ext_abc", str(uuid4())):
        efecto = await avisos.aplicar_cargo(bd, Reloj(), "simulada", _cargo(clave), "aviso")  # type: ignore[arg-type]
        assert efecto == "sin_compra"
    assert registrados == ["simulada:car_1", "simulada:car_1"]
    rechazo = _cargo("ext_abc", estado="rechazado")
    assert await avisos.aplicar_cargo(bd, Reloj(), "simulada", rechazo, "aviso") == "ignorado"  # type: ignore[arg-type]
    monkeypatch.setattr(reembolsos, "registrar_pago_sin_compra", _devuelve(None))
    efecto = await avisos.aplicar_cargo(bd, Reloj(), "simulada", _cargo("x"), "conciliacion")  # type: ignore[arg-type]
    assert efecto == "ya_registrado"


async def test_aplicar_cargo_con_intento_usa_el_receptor(
    monkeypatch: pytest.MonkeyPatch, receptor: list[Any]
) -> None:
    intento_id = uuid4()
    bd = BD(Sesion([]))
    monkeypatch.setattr(repositorio_pagos, "obtener", _devuelve(_intento(intento_id, "aprobado")))
    assert await avisos.aplicar_cargo(bd, Reloj(), "s", _cargo(str(intento_id)), "aviso") == (  # type: ignore[arg-type]
        "ya_resuelto"
    )
    monkeypatch.setattr(repositorio_pagos, "obtener", _devuelve(_intento(intento_id)))
    propio: list[str] = []

    async def mio(_i: UUID, _r: ResultadoCargo, origen: str) -> None:
        propio.append(origen)

    efecto = await avisos.aplicar_cargo(
        bd,  # type: ignore[arg-type]
        Reloj(),  # type: ignore[arg-type]
        "s",
        _cargo(str(intento_id)),
        "conciliacion",
        mio,
    )
    assert efecto == "procesado" and propio == ["conciliacion"] and receptor == []
    avisos._receptores.clear()
    with pytest.raises(RuntimeError):
        await avisos.aplicar_cargo(bd, Reloj(), "s", _cargo(str(intento_id)), "aviso")  # type: ignore[arg-type]


# --- reembolsos ----------------------------------------------------------------------


@pytest.fixture
def eventos(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    publicados: list[tuple[str, dict[str, Any]]] = []

    async def publicar(_s: Any, tipo: str, _ag: Any, datos: dict[str, Any], **_: Any) -> UUID:
        publicados.append((tipo, dict(datos)))
        return uuid4()

    async def auditar(*_a: Any, **_k: Any) -> int:
        publicados.append(("auditoria", {}))
        return 1

    monkeypatch.setattr(outbox, "publicar", publicar)
    monkeypatch.setattr(auditoria, "registrar", auditar)
    return publicados


async def test_pago_sin_compra_crea_diferencia_reembolso_y_eventos(eventos: list[Any]) -> None:
    insertados: dict[str, Any] = {}

    def guardar(nombre: str) -> Callable[[dict[str, Any]], Resultado]:
        def f(p: dict[str, Any]) -> Resultado:
            insertados[nombre] = p
            return Resultado(p["id"])

        return f

    sesion = Sesion(
        [
            ("INSERT INTO diferencia_conciliacion", guardar("diferencia")),
            ("INSERT INTO reembolso", guardar("reembolso")),
        ]
    )
    creado = await reembolsos.registrar_pago_sin_compra(sesion, _cargo("ext"), "simulada", AHORA)  # type: ignore[arg-type]
    assert creado == insertados["reembolso"]["id"]
    r = insertados["reembolso"]
    assert r["clave"] == "sin_compra:simulada:car_1" and r["monto"] == 3600 and r["medio"] == "yape"
    assert r["dif"] == insertados["diferencia"]["id"]
    assert [t for t, _ in eventos] == [
        "auditoria",
        "conciliacion.diferencia_detectada",
        "reembolso.solicitado",
    ]
    assert eventos[2][1]["compra_id"] is None


async def test_pago_sin_compra_es_idempotente(
    monkeypatch: pytest.MonkeyPatch, eventos: list[Any]
) -> None:
    # Ya hay un reembolso con esa clave (aunque la diferencia ya este resuelta): nada.
    monkeypatch.setattr(reembolsos, "por_clave", _devuelve(object()))
    sesion = Sesion([])
    assert await reembolsos.registrar_pago_sin_compra(sesion, _cargo("x"), "s", AHORA) is None  # type: ignore[arg-type]
    assert sesion.sql == []
    monkeypatch.setattr(reembolsos, "por_clave", _devuelve(None))
    # Diferencia abierta ya existente (otra transaccion la creo a la vez): nada.
    sesion = Sesion([("INSERT INTO diferencia_conciliacion", lambda _p: Resultado(None))])
    assert await reembolsos.registrar_pago_sin_compra(sesion, _cargo("x"), "s", AHORA) is None  # type: ignore[arg-type]
    # Un rechazo, o un cargo sin referencia, no es un pago.
    assert (
        await reembolsos.registrar_pago_sin_compra(Sesion([]), _cargo("x", "rechazado"), "s", AHORA)  # type: ignore[arg-type]
        is None
    )
    assert eventos == []


async def test_pago_sin_compra_sin_medio_conocido_va_a_tarjeta(eventos: list[Any]) -> None:
    medios: list[str] = []

    def guardar(p: dict[str, Any]) -> Resultado:
        medios.append(p["medio"])
        return Resultado(p["id"])

    sesion = Sesion(
        [
            ("INSERT INTO diferencia_conciliacion", lambda p: Resultado(p["id"])),
            ("INSERT INTO reembolso", guardar),
        ]
    )
    await reembolsos.registrar_pago_sin_compra(sesion, _cargo("x", medio=None), "s", AHORA)  # type: ignore[arg-type]
    assert medios == ["tarjeta"]


async def test_completar_resuelve_la_diferencia_del_pago_sin_compra(eventos: list[Any]) -> None:
    dif = uuid4()
    fila = SimpleNamespace(
        compra_id=None,
        motivo="pago_sin_compra",
        monto_centimos=3600,
        diferencia_conciliacion_id=dif,
    )
    sesion = Sesion(
        [("UPDATE reembolso SET estado = 'completado'", lambda _p: Resultado(fila=fila))]
    )
    assert await reembolsos.completar(sesion, uuid4(), "ree_1", AHORA)  # type: ignore[arg-type]
    assert any(
        s.startswith("UPDATE diferencia_conciliacion SET estado = 'resuelta'") for s in sesion.sql
    )
    assert eventos == [
        (
            "reembolso.completado",
            {
                "reembolso_id": eventos[0][1]["reembolso_id"],
                "compra_id": None,
                "motivo": "pago_sin_compra",
                "monto_centimos": 3600,
            },
        )
    ]


async def test_completar_dos_veces_tiene_un_solo_efecto(eventos: list[Any]) -> None:
    sesion = Sesion([])  # el UPDATE … WHERE estado = 'en_proceso' no encuentra la fila
    assert not await reembolsos.completar(sesion, uuid4(), None, AHORA)  # type: ignore[arg-type]
    assert eventos == []


async def test_confirmar_con_clave_que_no_es_un_reembolso(eventos: list[Any]) -> None:
    assert not await reembolsos.confirmar_reembolso(Sesion([]), "no-uuid", None, AHORA)  # type: ignore[arg-type]
    compra = uuid4()
    fila = SimpleNamespace(
        compra_id=compra, motivo="cancelacion_cliente", monto_centimos=100,
        diferencia_conciliacion_id=None,
    )  # fmt: skip
    sesion = Sesion([("UPDATE reembolso", lambda _p: Resultado(fila=fila))])
    assert await reembolsos.confirmar_reembolso(sesion, str(uuid4()), "ree", AHORA)  # type: ignore[arg-type]
    assert not any(s.startswith("UPDATE diferencia_conciliacion") for s in sesion.sql)
    assert eventos[0][1]["compra_id"] == str(compra)
