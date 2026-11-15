"""T-025 en el mundo en memoria: el reembolso de la rama ``reembolsando``, la cancelacion por el
cliente (E09 §7) y el suscriptor de ``reembolso.completado`` (E09 §5.8)."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from kuntur.compras import eventos, flujo
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio
from pruebas.unitarias.compras.mundo import Mundo, Sesion


@pytest.fixture
def m(monkeypatch: pytest.MonkeyPatch) -> Mundo:
    mundo = Mundo()
    mundo.instalar(monkeypatch)
    return mundo


async def _completada(m: Mundo, etiquetas: list[str] | None = None) -> dict[str, Any]:
    c = await m.comprar(etiquetas)
    r = await m.pagar(c["id"])
    assert r.compra["estado"] == "completada"
    return dict(r.compra)


async def _cancelar(m: Mundo, compra_id: str, usuario: Any = None) -> Any:
    return await flujo.cancelar(
        Sesion(),  # type: ignore[arg-type]
        m.entorno,
        usuario or m.usuario(),
        UUID(compra_id),
        m.reloj.ahora(),
    )


async def _error(coro: Any) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        await coro
    return e.value.codigo


def _evento(datos: dict[str, Any], m: Mundo) -> outbox.Evento:
    return outbox.Evento(
        id=uuid4(), tipo="reembolso.completado", agregado_id="r", datos=datos, traza_id=None,
        creado_en=m.reloj.ahora(), intentos=0,
    )  # fmt: skip


def _completar(m: Mundo, r: Any) -> outbox.Evento:
    r.estado, r.completado_en = "completado", m.reloj.ahora()
    return _evento(
        {"reembolso_id": str(r.id), "compra_id": str(r.compra_id), "motivo": r.motivo,
         "monto_centimos": r.monto_centimos},
        m,
    )  # fmt: skip


async def test_reembolsando_crea_el_reembolso_por_el_total_en_la_misma_transaccion(
    m: Mundo,
) -> None:
    c = await m.comprar()
    m.pasarela.resultado = None
    await m.pagar(c["id"])
    (intento,) = m.intentos.values()
    await m._liberar(None, m.compra(c["id"]).apartado_id, "vencido", None)
    cargo = m.pasarela.cargos[intento.id]
    await flujo.procesar_resultado_pago(m.entorno, intento.id, cargo, "conciliacion")
    (r,) = m.reembolsos
    assert (r.motivo, r.monto_centimos, r.clave_idempotencia, r.entradas) == (
        "falla_post_cobro", 3600, f"falla:{c['id']}", [],
    )  # fmt: skip
    vista = (await flujo.ver(Sesion(), m.entorno, m.usuario(), UUID(c["id"])))["reembolsos"]  # type: ignore[arg-type]
    assert [(x["motivo"], x["monto"], x["estado"]) for x in vista] == [
        ("falla_post_cobro", "36.00", "pendiente")
    ]
    # Al completarse, la compra pasa a reembolsada una sola vez.
    evento = _completar(m, r)
    for _ in range(2):
        await flujo.al_completar_reembolso(Sesion(), evento)  # type: ignore[arg-type]
    assert m.compra(c["id"]).estado == "reembolsada"
    assert m.eventos.count("compra.reembolsada") == 1


async def test_cancelar_anula_libera_y_pide_el_reembolso_del_total(m: Mundo) -> None:
    c = await _completada(m, ["E-1", "E-2"])
    vista, avisos = await _cancelar(m, c["id"])
    assert {e["estado"] for e in vista["entradas"]} == {"anulada"}
    assert all(m.estados[m.asientos[e].id].estado == "libre" for e in ("E-1", "E-2"))
    (r,) = m.reembolsos
    assert (r.motivo, r.monto_centimos, r.clave_idempotencia, r.medio) == (
        "cancelacion_cliente", 3600, f"cancelacion:{c['id']}", "yape",
    )  # fmt: skip
    assert len(r.entradas) == 2 and r.solicitado_por == m.cuenta
    assert vista["reembolsos"][0]["monto"] == "36.00"
    assert len(avisos.asientos[m.funcion.id]) == 2
    assert m.compra(c["id"]).estado == "completada"  # hasta que el reembolso se complete
    # Cancelar otra vez: ninguna entrada vigente.
    assert await _error(_cancelar(m, c["id"])) == "ESTADO_INVALIDO"
    await flujo.al_completar_reembolso(Sesion(), _completar(m, r))  # type: ignore[arg-type]
    assert m.compra(c["id"]).estado == "reembolsada"


async def test_cancelar_rechazos(m: Mundo) -> None:
    iniciada = await m.comprar(["E-1"])
    assert await _error(_cancelar(m, iniciada["id"])) == "ESTADO_INVALIDO"
    c = await _completada(m, ["E-3"])
    assert await _error(_cancelar(m, c["id"], m.usuario(uuid4()))) == "NO_ENCONTRADO"
    assert await _error(_cancelar(m, str(uuid4()))) == "NO_ENCONTRADO"
    # En reventa: primero hay que retirar la oferta.
    (e,) = [x for x in m.entradas if x.compra_id == UUID(c["id"])]
    e.estado = "en_reventa"
    assert await _error(_cancelar(m, c["id"])) == "ESTADO_INVALIDO"
    e.estado = "vigente"
    # Fuera de plazo: menos de 120 min antes del inicio (la funcion empieza en 3 h).
    m.reloj.avanzar(int(timedelta(minutes=60, seconds=1).total_seconds()))
    assert await _error(_cancelar(m, c["id"])) == "FUERA_DE_PLAZO"
    assert m.reembolsos == [] and e.estado == "vigente"


async def test_cancelar_justo_en_el_limite_se_acepta(m: Mundo) -> None:
    c = await _completada(m, ["E-1"])
    m.reloj.avanzar(60 * 60)  # justo 120 min antes del inicio (CB-29)
    vista, _ = await _cancelar(m, c["id"])
    assert vista["entradas"][0]["estado"] == "anulada"


async def test_taquilla_solo_cancela_compras_de_taquilla(m: Mundo, monkeypatch: Any) -> None:
    c = await _completada(m)
    personal = SimpleNamespace(cuenta_id=uuid4(), es_cliente=False, rol="cajero", sede_id=None)
    monkeypatch.setattr(flujo, "exigir_permiso", lambda *_a, **_k: None)
    assert await _error(_cancelar(m, c["id"], personal)) == "NO_ENCONTRADO"


async def test_suscriptor_sin_efecto_y_cancelacion_parcial(m: Mundo) -> None:
    c = await _completada(m, ["E-1", "E-2"])
    for motivo in ("pago_sin_compra", "pago_a_vendedor_reventa"):
        await flujo.al_completar_reembolso(
            Sesion(),  # type: ignore[arg-type]
            _evento({"compra_id": c["id"], "motivo": motivo}, m),
        )
    await flujo.al_completar_reembolso(Sesion(), _evento({"compra_id": None, "motivo": "x"}, m))  # type: ignore[arg-type]
    await flujo.al_completar_reembolso(
        Sesion(),  # type: ignore[arg-type]
        _evento({"compra_id": str(uuid4()), "motivo": "manual_reclamo"}, m),
    )
    assert m.compra(c["id"]).estado == "completada"
    # Un reembolso manual de una sola entrada: la otra sigue vigente → la compra sigue completada.
    e1 = next(e for e in m.entradas if e.compra_id == UUID(c["id"]))
    e1.estado, e1.motivo_anulacion = "anulada", "reembolso"
    await flujo.al_completar_reembolso(
        Sesion(),  # type: ignore[arg-type]
        _evento({"compra_id": c["id"], "motivo": "manual_reclamo"}, m),
    )
    assert m.compra(c["id"]).estado == "completada"
    # falla_post_cobro sobre una compra que no esta reembolsando: nada.
    await flujo.al_completar_reembolso(
        Sesion(),  # type: ignore[arg-type]
        _evento({"compra_id": c["id"], "motivo": "falla_post_cobro"}, m),
    )
    assert m.compra(c["id"]).estado == "completada"


def test_registrar_el_suscriptor_es_idempotente() -> None:
    registro = outbox.RegistroSuscriptores()
    eventos.registrar(registro)
    eventos.registrar(registro)
    assert registro.de("reembolso.completado") == [flujo.al_completar_reembolso]
