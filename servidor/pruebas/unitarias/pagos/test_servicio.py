"""Reintentos con la misma clave, presupuesto de 10 s y cuenta del cortacircuitos (E09 §5.4)."""

import uuid
from dataclasses import dataclass, field

import pytest

from kuntur.pagos.servicio import (
    ServicioPagos,
    SinRespuesta,
    Tiempos,
    huella_peticion,
    misma_peticion,
)
from kuntur.plataforma.errores import ErrorDeProveedor
from pruebas.contrato.falsa import PasarelaFalsa


@dataclass
class CortacircuitosEspia:
    """Solo registra lo que el servicio le informa."""

    eventos: list[str] = field(default_factory=list)
    abierto: bool = False

    async def permitir(self) -> None:
        self.eventos.append("permitir")
        if self.abierto:
            from kuntur.plataforma.errores import ErrorDeNegocio

            raise ErrorDeNegocio("PASARELA_NO_DISPONIBLE", cabeceras={"Retry-After": "30"})

    async def exito(self) -> None:
        self.eventos.append("exito")

    async def falla(self) -> None:
        self.eventos.append("falla")


@dataclass
class RelojFalso:
    """Tiempo monotono que solo avanza al dormir: los reintentos no esperan de verdad."""

    ahora: float = 0.0
    esperas: list[float] = field(default_factory=list)

    async def dormir(self, segundos: float) -> None:
        self.esperas.append(segundos)
        self.ahora += segundos

    def monotono(self) -> float:
        return self.ahora


def _servicio(
    pasarela: PasarelaFalsa, *, azar: float = 1.0, presupuesto: float = 10.0
) -> tuple[ServicioPagos, CortacircuitosEspia, RelojFalso]:
    cc, reloj = CortacircuitosEspia(), RelojFalso()
    tiempos = Tiempos(
        presupuesto_s=presupuesto,
        dormir=reloj.dormir,
        monotono=reloj.monotono,
        azar=lambda a, b: azar,
    )
    return ServicioPagos(pasarela, cc, tiempos), cc, reloj  # type: ignore[arg-type]


async def _cobrar(s: ServicioPagos, p: PasarelaFalsa, intento: uuid.UUID, comp: str = "aprobado"):  # type: ignore[no-untyped-def]
    return await s.cobrar(
        intento_id=intento,
        monto_centimos=2200,
        medio="tarjeta",
        token=p.emitir_token(comp),
        referencia="KC-1",
    )


async def test_cobro_directo_usa_el_id_del_intento_como_clave() -> None:
    p = PasarelaFalsa()
    s, cc, _ = _servicio(p)
    intento = uuid.uuid4()
    r = await _cobrar(s, p, intento)
    assert r is not None and r.estado == "aprobado"
    assert p.llamadas == [str(intento)]
    # cobrar no pide paso: ya lo pidio T1 con permitir_cobro (E09 §5.1).
    assert cc.eventos == ["exito"]


async def test_500_despues_de_cobrar_se_reintenta_con_la_misma_clave_y_cobra_una_vez() -> None:
    p = PasarelaFalsa(fallas=["500_despues", "conexion"])
    s, cc, reloj = _servicio(p)
    intento = uuid.uuid4()
    r = await _cobrar(s, p, intento)
    assert r is not None and r.estado == "aprobado"
    assert p.llamadas == [str(intento)] * 3
    assert p.cobros() == 1
    assert reloj.esperas == [0.5, 1.5]
    assert cc.eventos == ["exito"]


@pytest.mark.parametrize(("azar", "esperas"), [(0.8, [0.4, 1.2]), (1.2, [0.6, 1.8])])
async def test_esperas_con_variacion_de_20_por_ciento(azar: float, esperas: list[float]) -> None:
    p = PasarelaFalsa(fallas=["conexion", "conexion"])
    s, _, reloj = _servicio(p, azar=azar)
    assert await _cobrar(s, p, uuid.uuid4()) is not None
    assert reloj.esperas == pytest.approx(esperas)


async def test_tres_fallas_dan_resultado_desconocido_y_una_sola_falla_del_cortacircuitos() -> None:
    p = PasarelaFalsa(fallas=["conexion"] * 3)
    s, cc, _ = _servicio(p)
    assert await _cobrar(s, p, uuid.uuid4()) is None
    assert len(p.llamadas) == 3  # el intento y 2 reintentos, nunca mas
    assert cc.eventos == ["falla"]
    assert p.cobros() == 0


async def test_rechazo_de_negocio_no_se_reintenta_y_cuenta_como_exito() -> None:
    p = PasarelaFalsa()
    s, cc, _ = _servicio(p)
    r = await _cobrar(s, p, uuid.uuid4(), "fondos_insuficientes")
    assert r is not None and (r.estado, r.reintentable) == ("rechazado", True)
    assert len(p.llamadas) == 1
    assert cc.eventos == ["exito"]


async def test_pendiente_es_una_respuesta() -> None:
    p = PasarelaFalsa()
    s, cc, _ = _servicio(p)
    r = await _cobrar(s, p, uuid.uuid4(), "pendiente")
    assert r is not None and r.estado == "pendiente"
    assert cc.eventos == ["exito"]


async def test_error_definitivo_no_se_reintenta_ni_cuenta_y_queda_desconocido() -> None:
    p = PasarelaFalsa(fallas=["definitiva"])
    s, cc, _ = _servicio(p)
    assert await _cobrar(s, p, uuid.uuid4()) is None
    assert len(p.llamadas) == 1
    assert cc.eventos == []


async def test_no_se_reintenta_si_la_espera_pasa_el_presupuesto() -> None:
    p = PasarelaFalsa(fallas=["conexion", "conexion"])
    s, cc, reloj = _servicio(p, presupuesto=1.0)
    assert await _cobrar(s, p, uuid.uuid4()) is None
    assert reloj.esperas == [0.5]  # 0,5 + 1,5 pasaria de 1 s
    assert len(p.llamadas) == 2
    assert cc.eventos == ["falla"]


async def test_llamada_lenta_se_corta_en_el_presupuesto_real() -> None:
    """Con el reloj de verdad: una respuesta que tarda mas que el presupuesto no se espera."""
    p = PasarelaFalsa(fallas=[5.0])
    cc = CortacircuitosEspia()
    s = ServicioPagos(p, cc, Tiempos(presupuesto_s=0.2))  # type: ignore[arg-type]
    assert await _cobrar(s, p, uuid.uuid4()) is None
    assert cc.eventos == ["falla"]


async def test_las_demas_operaciones_piden_paso_y_lanzan_sin_respuesta() -> None:
    p = PasarelaFalsa()
    s, cc, _ = _servicio(p)
    intento = uuid.uuid4()
    cargo = await _cobrar(s, p, intento)
    assert cargo is not None
    assert (await s.consultar_cargo(intento)) == cargo
    assert await s.consultar_cargo(uuid.uuid4()) is None
    reembolso = await s.reembolsar(
        clave_idempotencia="r",
        referencia_pasarela=cargo.referencia_pasarela or "",
        monto_centimos=100,
    )
    assert reembolso.estado == "completado"
    assert await s.consultar_reembolso("r") == reembolso
    from datetime import UTC, datetime, timedelta

    ahora = datetime.now(UTC)
    assert cargo in await s.listar_cargos(
        ahora - timedelta(minutes=1), ahora + timedelta(minutes=1)
    )
    assert cc.eventos.count("permitir") == 5

    with pytest.raises(ErrorDeProveedor):
        await s.reembolsar(clave_idempotencia="r2", referencia_pasarela="nada", monto_centimos=1)

    async def sin_red(**_: object) -> None:
        raise ErrorDeProveedor(reintentable=True)

    p.consultar_cargo = sin_red  # type: ignore[method-assign]
    with pytest.raises(SinRespuesta):
        await s.consultar_cargo(intento)

    cc.abierto = True
    from kuntur.plataforma.errores import ErrorDeNegocio

    with pytest.raises(ErrorDeNegocio):
        await s.consultar_reembolso("r")
    with pytest.raises(ErrorDeNegocio):
        await s.permitir_cobro()
    assert s.nombre_pasarela == "simulada"
    await s.cerrar()


def test_huella_distingue_medio_y_token() -> None:
    assert huella_peticion("yape", "tok_1") == huella_peticion("yape", "tok_1")
    assert huella_peticion("yape", "tok_1") != huella_peticion("yape", "tok_2")
    assert huella_peticion("yape", "tok_1") != huella_peticion("tarjeta", "tok_1")
    assert len(huella_peticion("yape", "t")) == 32


def test_misma_peticion() -> None:
    from datetime import UTC, datetime

    from kuntur.pagos.repositorio import IntentoPago

    i = IntentoPago(
        uuid.uuid4(),
        uuid.uuid4(),
        uuid.uuid4(),
        huella_peticion("yape", "a"),
        "yape",
        "simulada",
        "en_proceso",
        100,
        None,
        None,
        None,
        None,
        datetime.now(UTC),
        None,
    )
    assert misma_peticion(i, "yape", "a")
    assert not misma_peticion(i, "yape", "b")
