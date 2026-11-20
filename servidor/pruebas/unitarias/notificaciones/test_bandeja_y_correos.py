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
    "asiento": "A-15", "precio": "18.00", "comision": "1.80", "neto": "16.20",
    "limite": "21/11/2026 12:00", "sugerida": "",
    "cantidad": "2", "entradas": "Los Andes en llamas - sala 3 - asiento J-5",
    "fecha": "2026-11-18", "seq_hasta": "42", "hash": "ab" * 32,
    "numero": "LR-2026-000017", "clase": "reclamo", "registrado": "19/11/2026 10:00",
    "vence": "10/12/2026", "descripcion": "La funcion empezo tarde.", "pedido": "Devolucion.",
    "respuesta": "Se devolvio el importe de la entrada.", "respondido": "20/11/2026 09:00",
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
        self.correo_entrega: str | None = None
        self.a_destino: list[tuple[str, str, str, Any]] = []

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

    async def correo_de(self, _s: Any, _c: UUID) -> str | None:
        return self.correo_entrega

    async def encolar_a(self, _s: Any, destino: str, plantilla: str, datos: Any, clave: str,
                        ahora: Any) -> bool:  # fmt: skip
        self.a_destino.append((destino, plantilla, clave, datos))
        return True

    async def notificar_rol(self, s: Any, rol: str, tipo: str, titulo: str, cuerpo: str,
                            datos: Any, clave: str, ahora: Any, *, excepto: Any = None,
                            sede_id: Any = None) -> list[UUID]:  # fmt: skip
        self.sede_de_rol = sede_id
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
    monkeypatch.setattr(servicio, "correo_de_compra", r.correo_de)
    monkeypatch.setattr(servicio, "encolar_correo_a", r.encolar_a)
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
    await suscriptores.compra(
        SESION, _ev("compra.completada", compra_id=str(uuid4()), cuenta_id=None)
    )
    assert len(reg.notificadas) == 1 and reg.correos == [] and reg.a_destino == []


async def test_taquilla_con_correo_de_entrega(reg: Registro) -> None:
    """E08 §2 regla 1: sin cuenta no hay bandeja; con ``correo_entrega``, si hay correo."""
    reg.correo_entrega = "alguien@ejemplo.pe"
    ev = _ev("compra.completada", compra_id=str(uuid4()), cuenta_id=None, canal="taquilla",
             origen="venta")  # fmt: skip
    await suscriptores.compra(SESION, ev)
    await suscriptores.compra(SESION, ev)  # F19: dos entregas, la misma clave
    assert reg.notificadas == []
    assert {(d, p, c) for d, p, c, _ in reg.a_destino} == {
        ("alguien@ejemplo.pe", "compra_completada", f"{ev.id}:compra_completada:compra")
    }
    reg.cuenta = None
    em = _ev("comprobante.emitido", compra_id=str(uuid4()), comprobante_id="b")
    await suscriptores.comprobante_emitido(SESION, em)
    assert reg.a_destino[-1][1] == "comprobante_emitido"
    assert reg.a_destino[-1][3] == {"compra_id": em.datos["compra_id"], "comprobante_id": "b"}


async def test_diferencia_de_caja_a_finanzas(monkeypatch: pytest.MonkeyPatch) -> None:
    f1, f2 = uuid4(), uuid4()
    r = Registro(rol=[f1, f2])
    cuerpos: list[str] = []

    async def notificar(_s: Any, cuenta: UUID, tipo: str, titulo: str, cuerpo: str,
                        *_: Any) -> bool:  # fmt: skip
        r.notificadas.append((cuenta, tipo, titulo))
        cuerpos.append(cuerpo)
        return True

    monkeypatch.setattr(r, "notificar", notificar)
    monkeypatch.setattr(servicio, "notificar_rol", r.notificar_rol)
    ev = _ev("caja.diferencia_registrada", turno_caja_id="t", sede_id="s",
             diferencia_centimos=-600)  # fmt: skip
    await suscriptores.diferencia_de_caja(SESION, ev)
    assert {c for c, _, _ in r.notificadas} == {f1, f2}
    assert all(t == "caja.diferencia_registrada" for _, t, _ in r.notificadas)
    assert (
        cuerpos[0]
        == "Un turno de caja cerró con una diferencia de S/ -6.00 respecto de lo esperado."
    )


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


async def test_funcion_cancelada_bandeja_y_correo_con_la_clave_de_la_opcion(reg: Registro) -> None:
    """T-041: una opcion, un aviso; la clave es la de la opcion (CB-61)."""
    cuenta, compra, opcion = uuid4(), uuid4(), uuid4()
    datos: dict[str, Any] = {"compra_id": compra, "opcion_id": opcion, "monto_centimos": 3600,
             "vence_en": AHORA + timedelta(hours=48), "sugerida": True, "ahora": AHORA}  # fmt: skip
    await suscriptores.avisar_funcion_cancelada(SESION, cuenta_id=cuenta, **datos)
    await suscriptores.avisar_funcion_cancelada(SESION, cuenta_id=cuenta, **datos)
    clave = f"funcion.cancelada:{opcion}"
    # El repositorio es quien descarta la segunda (ON CONFLICT): aqui las dos piden la misma clave.
    assert reg.notificadas == [(cuenta, "funcion.cancelada", clave)] * 2
    assert reg.correos == [(cuenta, "funcion_cancelada", f"{clave}:funcion_cancelada")] * 2


async def test_funcion_cancelada_sin_cuenta_solo_correo_de_entrega(reg: Registro) -> None:
    compra, opcion = uuid4(), uuid4()
    reg.correo_entrega = "taquilla@ejemplo.pe"
    await suscriptores.avisar_funcion_cancelada(
        SESION, cuenta_id=None, compra_id=compra, opcion_id=opcion, monto_centimos=1550,
        vence_en=AHORA, sugerida=False, ahora=AHORA,
    )  # fmt: skip
    assert reg.notificadas == [] and reg.correos == []
    ((destino, plantilla, _, datos),) = reg.a_destino
    assert (destino, plantilla, datos["opcion_id"]) == ("taquilla@ejemplo.pe", "funcion_cancelada",
                                                       str(opcion))  # fmt: skip
    reg.correo_entrega = None
    await suscriptores.avisar_funcion_cancelada(
        SESION, cuenta_id=None, compra_id=compra, opcion_id=uuid4(), monto_centimos=1550,
        vence_en=AHORA, sugerida=False, ahora=AHORA,
    )  # fmt: skip
    assert len(reg.a_destino) == 1  # sin correo de entrega no hay a quien escribir


def test_el_correo_funcion_cancelada_lleva_el_enlace_la_fecha_y_la_sugerida() -> None:
    armado = plantillas.armar(
        "funcion_cancelada", **{**VALORES, "sugerida": "La función se reprogramó para el 22/11."}
    )
    assert "cancel" in armado.asunto.lower()
    assert "https://x/compras" in armado.texto and 'href="https://x/compras"' in armado.html
    assert "21/11/2026 12:00" in armado.texto and "reprogramó" in armado.texto


# --- reclamo.registrado (T-047) ------------------------------------------------------------


@pytest.mark.parametrize("con_cuenta", [True, False])
async def test_reclamo_registrado_constancia_y_aviso_a_la_sede(
    reg: Registro, monkeypatch: pytest.MonkeyPatch, con_cuenta: bool
) -> None:
    """E08 §1.2: correo de constancia al reclamante (bandeja solo si tiene cuenta) y bandeja a los
    supervisores de la sede. Ni el correo ni el nombre van en ``datos``."""
    cliente, sup = uuid4(), uuid4()
    reg.rol = [sup]
    sede = uuid4()

    async def reclamante(_s: Any, _id: UUID) -> servicio.Reclamante:
        return servicio.Reclamante(
            cuenta_id=cliente if con_cuenta else None, correo="zoraida@ejemplo.pe",
            numero="LR-2026-000017", clase="queja", vence="10/12/2026",
        )  # fmt: skip

    monkeypatch.setattr(servicio, "reclamante", reclamante)
    rid = uuid4()
    ev = _ev("reclamo.registrado", reclamo_id=str(rid), sede_id=str(sede))
    await suscriptores.SUSCRIPTORES[ev.tipo](SESION, ev)
    destinos = [(d, p) for d, p, _, _ in reg.a_destino]
    assert destinos == [("zoraida@ejemplo.pe", "reclamo_constancia")]
    assert reg.a_destino[0][3] == {"reclamo_id": str(rid), "numero": "LR-2026-000017"}
    a_cliente = [n for n in reg.notificadas if n[0] == cliente]
    esperado = [(cliente, "reclamo.registrado", f"{ev.id}:{cliente}")] if con_cuenta else []
    assert a_cliente == esperado
    assert (sup, "reclamo.registrado", f"{ev.id}:sede:{sup}") in reg.notificadas
    assert reg.sede_de_rol == sede


def test_el_aviso_de_la_sede_no_habla_de_vencimiento() -> None:
    """La prueba de ``vigilar_reclamos`` distingue el aviso de "por vencer" por "venc"."""
    titulo, cuerpo, _ = suscriptores.MENSAJES["reclamo.registrado.sede"]
    assert "venc" not in (titulo + cuerpo).lower()
    titulo, cuerpo, _ = suscriptores.MENSAJES["reclamo.por_vencer"]
    assert "venc" in (titulo + cuerpo).lower()
