"""Suscriptores, plantillas y espera de ``notificaciones`` (T-027; E08 §1.2 y §2)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.notificaciones import plantillas, servicio, suscriptores, trabajos
from kuntur.plataforma.outbox import Evento

AHORA = datetime(2026, 11, 19, 12, tzinfo=UTC)
SESION: Any = None
VALORES = {
    "codigo": "KC-7H2K9QXM", "pelicula": "Los Andes en llamas", "funcion": "19/11/2026 19:30",
    "sala": "3", "asientos": "E-1, E-2", "total": "36.00", "monto": "36.00",
    "comprobante": "B001-1", "tipo_nombre": "boleta", "tipo": "cambio_precio", "enlace": "https://x",
}  # fmt: skip


@pytest.mark.parametrize("nombre", sorted(trabajos.CONTEXTO))
def test_cada_plantilla_se_arma_con_lo_que_aportan_sus_fuentes(nombre: str) -> None:
    armado = plantillas.armar(nombre, **VALORES)
    assert armado.asunto and armado.texto.startswith("Hola:") and "<html" in armado.html
    assert "$" not in armado.texto + armado.asunto


def test_los_valores_se_escapan_en_html() -> None:
    armado = plantillas.armar("compra_completada", **{**VALORES, "pelicula": "<b>&</b>"})
    assert "&lt;b&gt;&amp;&lt;/b&gt;" in armado.html and "<b>&</b>" in armado.texto


@pytest.mark.parametrize(("n", "s"), [(1, 2), (5, 32), (8, 256), (9, 300), (50, 300)])
def test_espera_de_correos(n: int, s: int) -> None:
    assert trabajos.espera(n) == timedelta(seconds=s)


class Registro:
    def __init__(self, cuenta_de_compra: UUID | None = None, rol: list[UUID] | None = None):
        self.notificadas: list[tuple[UUID, str, str]] = []
        self.correos: list[tuple[UUID, str, str]] = []
        self.cuenta = cuenta_de_compra
        self.rol = rol or []

    async def notificar(self, _s: Any, cuenta: UUID, tipo: str, titulo: str, cuerpo: str,
                        datos: Any, clave: str, ahora: Any) -> bool:  # fmt: skip
        self.notificadas.append((cuenta, tipo, clave))
        return True

    async def encolar(self, _s: Any, cuenta: UUID, plantilla: str, datos: Any, clave: str,
                      ahora: Any) -> bool:  # fmt: skip
        self.correos.append((cuenta, plantilla, clave))
        return True

    async def de_compra(self, _s: Any, _c: UUID) -> UUID | None:
        return self.cuenta

    async def notificar_rol(self, s: Any, rol: str, tipo: str, titulo: str, cuerpo: str,
                            datos: Any, clave: str, ahora: Any, *, excepto: Any = None
                            ) -> list[UUID]:  # fmt: skip
        quienes = [c for c in self.rol if c != excepto]
        for c in quienes:
            await self.notificar(s, c, tipo, titulo, cuerpo, datos, f"{clave}:{c}", ahora)
        return quienes


@pytest.fixture
def reg(monkeypatch: pytest.MonkeyPatch) -> Registro:
    r = Registro()
    monkeypatch.setattr(servicio, "notificar", r.notificar)
    monkeypatch.setattr(servicio, "encolar_correo", r.encolar)
    monkeypatch.setattr(servicio, "cuenta_de_compra", r.de_compra)
    monkeypatch.setattr(servicio, "notificar_rol", r.notificar_rol)
    return r


def _ev(tipo_evento: str, /, **datos: Any) -> Evento:
    return Evento(uuid4(), tipo_evento, "x", datos, None, AHORA, 0)


async def test_compra_completada_bandeja_y_correo(reg: Registro) -> None:
    cuenta = uuid4()
    ev = _ev("compra.completada", compra_id="c", cuenta_id=str(cuenta), origen="venta")
    await suscriptores.SUSCRIPTORES[ev.tipo](SESION, ev)
    assert reg.notificadas == [(cuenta, "compra.completada", f"{ev.id}:{cuenta}")]
    assert reg.correos == [(cuenta, "compra_completada", f"{ev.id}:compra_completada:{cuenta}")]


async def test_regularizacion_sin_correo_y_taquilla_sin_nada(reg: Registro) -> None:
    cuenta = uuid4()
    await suscriptores.compra(
        SESION,
        _ev("compra.completada", compra_id="c", cuenta_id=str(cuenta), origen="regularizacion"),
    )
    await suscriptores.compra(SESION, _ev("compra.completada", compra_id="c", cuenta_id=None))
    assert len(reg.notificadas) == 1 and reg.correos == []


async def test_reembolsada_lleva_el_monto(reg: Registro, monkeypatch: pytest.MonkeyPatch) -> None:
    cuerpos: list[str] = []

    async def notificar(*a: Any) -> bool:
        cuerpos.append(a[4])
        return True

    monkeypatch.setattr(servicio, "notificar", notificar)
    await suscriptores.compra(
        SESION,
        _ev("compra.reembolsada", compra_id="c", cuenta_id=str(uuid4()), monto_centimos=3600),
    )
    assert cuerpos == ["Devolvimos S/ 36.00 al medio con el que pagaste."]


async def test_reembolso_solo_en_efectivo(reg: Registro) -> None:
    reg.cuenta = uuid4()
    await suscriptores.reembolso_solicitado(
        SESION,
        _ev("reembolso.solicitado", medio="tarjeta", compra_id=str(uuid4()), monto_centimos=1),
    )
    await suscriptores.reembolso_solicitado(
        SESION, _ev("reembolso.solicitado", medio="efectivo", compra_id=None, monto_centimos=1)
    )
    assert reg.notificadas == []
    await suscriptores.reembolso_solicitado(
        SESION,
        _ev("reembolso.solicitado", medio="efectivo", compra_id=str(uuid4()), monto_centimos=1800),
    )
    assert [c[1] for c in reg.correos] == ["reembolso_en_taquilla"]


async def test_comprobante_emitido_solo_correo(reg: Registro) -> None:
    reg.cuenta = uuid4()
    await suscriptores.comprobante_emitido(SESION, _ev("comprobante.emitido", compra_id=None))
    await suscriptores.comprobante_emitido(
        SESION, _ev("comprobante.emitido", compra_id=str(uuid4()), comprobante_id="k")
    )
    assert reg.notificadas == [] and [c[1] for c in reg.correos] == ["comprobante_emitido"]


async def test_aprobacion_a_los_gerentes_menos_el_solicitante(reg: Registro) -> None:
    g1, g2, g3 = uuid4(), uuid4(), uuid4()
    reg.rol = [g1, g2, g3]
    await suscriptores.aprobacion_solicitada(
        SESION,
        _ev(
            "aprobacion.solicitada", solicitud_id="s", tipo="cambio_precio", solicitante_id=str(g1)
        ),
    )
    assert {c for c, _, _ in reg.notificadas} == {g2, g3}
    assert {(c, p) for c, p, _ in reg.correos} == {(g2, "aprobacion_pendiente"),
                                                   (g3, "aprobacion_pendiente")}  # fmt: skip
    await suscriptores.aprobacion_resuelta(
        SESION,
        _ev(
            "aprobacion.resuelta",
            solicitud_id="s",
            tipo="cambio_precio",
            estado="aprobada",
            solicitante_id=str(g1),
        ),
    )
    assert reg.notificadas[-1][:2] == (g1, "aprobacion.resuelta")
    assert len(reg.correos) == 2  # la resolucion no lleva correo


async def test_diferencia_a_finanzas(reg: Registro) -> None:
    f = uuid4()
    reg.rol = [f]
    ev = _ev("conciliacion.diferencia_detectada", diferencia_id="d", tipo="pago_sin_compra")
    await suscriptores.diferencia_detectada(SESION, ev)
    assert reg.notificadas == [(f, ev.tipo, f"{ev.id}:{f}")] and reg.correos == []
