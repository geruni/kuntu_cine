"""Bandeja, ``correo_saliente`` y ``enviar_correos`` con PostgreSQL, Redis y el simulador reales
(T-027; E08 §1.2 y §2, E06 §11; RF-CLI-13, RF-CLI-14, F19)."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pytest

from kuntur.notificaciones import fachada as notificaciones
from kuntur.notificaciones import servicio
from kuntur.notificaciones.puertos import Adjunto
from kuntur.plataforma.errores import ErrorDeProveedor
from pruebas.integracion.compras.test_compras import _cliente, _uno
from pruebas.integracion.compras.test_comprobantes import _completada, _trabajo
from pruebas.integracion.cuentas.conftest import Sistema
from pruebas.integracion.pagos.conftest import Simulador


@dataclass
class Cartero:
    """Hace de ``ServicioCorreo``: guarda lo enviado o falla como se le pida."""

    enviados: list[dict[str, Any]] = field(default_factory=list)
    fallar: ErrorDeProveedor | None = None

    async def enviar(
        self,
        *,
        destino: str,
        asunto: str,
        html: str,
        texto: str,
        adjuntos: list[Adjunto],
        clave_idempotencia: str,
    ) -> None:
        if self.fallar is not None:
            raise self.fallar
        self.enviados.append(
            {"destino": destino, "asunto": asunto, "texto": texto, "adjuntos": adjuntos,
             "clave": clave_idempotencia}
        )  # fmt: skip


@dataclass
class Espia:
    publicados: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)

    async def publicar(self, canal: str, tipo: str, datos: dict[str, Any]) -> None:
        self.publicados.append((canal, tipo, dict(datos)))


@pytest.fixture
def cartero(sistema: Sistema, monkeypatch: pytest.MonkeyPatch) -> Cartero:
    c = Cartero()
    sistema.app.state.correo = c
    return c


@pytest.fixture
def espia(monkeypatch: pytest.MonkeyPatch) -> Espia:
    e = Espia()
    monkeypatch.setattr(servicio.config(), "vivo", e)
    return e


async def test_compra_completada_una_notificacion_un_aviso_y_dos_correos_aunque_se_repita(
    sistema: Sistema, simulador: Simulador, cartero: Cartero, espia: Espia
) -> None:
    correo = "ntf.feliz@prueba.kuntur"
    n, c = await _completada(sistema, simulador, correo, ["E-1", "E-2"])
    # F19: el despachador cae tras un suscriptor (el del primer evento del lote) y lo reintenta.
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"outbox_antes_de_marcar": "abortar:una_vez"}}
    )
    assert r.status_code == 200
    await _trabajo(sistema, "despachar_outbox")
    await sistema.avanzar(3)
    await _trabajo(sistema, "despachar_outbox")

    bandeja = (await n.get("/yo/notificaciones")).json()
    (nt,) = bandeja["items"]
    assert (nt["tipo"], nt["leida_en"], bandeja["no_leidas"]) == ("compra.completada", None, 1)
    assert nt["datos"]["compra_id"] == c["id"]
    cuenta = await _uno(sistema, "SELECT id FROM cuenta WHERE correo = :c", c=correo)
    assert espia.publicados == [
        (f"cuenta:{cuenta}", "notificacion.nueva",
         {"id": nt["id"], "tipo": "compra.completada", "titulo": nt["titulo"]})
    ]  # fmt: skip

    await _trabajo(sistema, "emitir_comprobantes")
    await _trabajo(sistema, "despachar_outbox")  # comprobante.emitido
    await _trabajo(sistema, "enviar_correos")
    await _trabajo(sistema, "enviar_correos")  # repetir no reenvia
    assert sorted(m["clave"].split(":")[1] for m in cartero.enviados) == [
        "compra_completada", "comprobante_emitido",
    ]  # fmt: skip
    entradas = next(m for m in cartero.enviados if "compra_completada" in m["clave"])
    pdf = next(m for m in cartero.enviados if "comprobante_emitido" in m["clave"])
    assert {m["destino"] for m in cartero.enviados} == {correo}
    assert c["codigo"] in entradas["asunto"] and "E-1, E-2" in entradas["texto"]
    assert entradas["adjuntos"] == []
    (adjunto,) = pdf["adjuntos"]
    assert adjunto.nombre == "B001-1.pdf" and adjunto.contenido.startswith(b"%PDF")
    crudos = "SELECT string_agg(encode(destino_cifrado, 'escape'), '') FROM correo_saliente"
    assert correo not in (await _uno(sistema, crudos))
    assert await _uno(sistema, "SELECT count(*) FROM correo_saliente WHERE estado = 'enviado'") == 2

    # Leer: baja no_leidas, es idempotente y la de otra cuenta no existe.
    assert (await n.post(f"/yo/notificaciones/{nt['id']}/lectura")).status_code == 204
    primera = (await n.get("/yo/notificaciones")).json()
    assert primera["no_leidas"] == 0 and primera["items"][0]["leida_en"]
    assert (await n.post(f"/yo/notificaciones/{nt['id']}/lectura")).status_code == 204
    assert (await n.get("/yo/notificaciones")).json()["items"][0]["leida_en"] == (
        primera["items"][0]["leida_en"]
    )
    otro, _ = await _cliente(sistema, "ntf.otro@prueba.kuntur")
    assert (await otro.post(f"/yo/notificaciones/{nt['id']}/lectura")).status_code == 404
    assert (await otro.get("/yo/notificaciones")).json() == {
        "items": [], "no_leidas": 0, "cursor_siguiente": None,
    }  # fmt: skip


async def test_correo_que_falla_reintenta_y_queda_fallido(
    sistema: Sistema, simulador: Simulador, cartero: Cartero
) -> None:
    await _completada(sistema, simulador, "ntf.falla@prueba.kuntur", ["F-1", "F-2"])
    await _trabajo(sistema, "despachar_outbox")
    estado = "SELECT estado || ':' || intentos FROM correo_saliente"
    cartero.fallar = ErrorDeProveedor(reintentable=True)
    await _trabajo(sistema, "enviar_correos")
    assert await _uno(sistema, estado) == "pendiente:1"
    await _trabajo(sistema, "enviar_correos")  # todavia en espera (2 s)
    assert await _uno(sistema, estado) == "pendiente:1"
    for _ in range(9):
        await sistema.avanzar(301)
        await _trabajo(sistema, "enviar_correos")
    assert await _uno(sistema, estado) == "fallido:10"
    assert cartero.enviados == []


async def test_direccion_rechazada_no_se_reintenta(
    sistema: Sistema, simulador: Simulador, cartero: Cartero
) -> None:
    await _completada(sistema, simulador, "ntf.rechazo@prueba.kuntur", ["G-1", "G-2"])
    await _trabajo(sistema, "despachar_outbox")
    cartero.fallar = ErrorDeProveedor(reintentable=False)
    await _trabajo(sistema, "enviar_correos")
    sql = "SELECT estado || ':' || intentos FROM correo_saliente"
    assert await _uno(sistema, sql) == "fallido:1"


async def test_avisar_a_finanzas_llega_a_cada_persona_una_vez(
    sistema: Sistema, espia: Espia
) -> None:
    fin = await sistema.personal("finanzas@prueba.kuntur")
    ahora = datetime.now(UTC)
    for _ in range(2):
        async with sistema.bd.transaccion() as s:
            await notificaciones.avisar_finanzas(
                s, "reembolso.requiere_revision", {"reembolso_id": "r1"}, "prueba:r1", ahora
            )
    bandeja = (await fin.get("/yo/notificaciones")).json()
    assert [x["tipo"] for x in bandeja["items"]] == ["reembolso.requiere_revision"]
    personas = await _uno(
        sistema,
        "SELECT count(*) FROM personal WHERE rol = 'finanzas' AND activo",
    )
    assert await _uno(sistema, "SELECT count(*) FROM notificacion") == personas
    assert len(espia.publicados) == personas

    # Revertida, no deja nada ni avisa.
    with pytest.raises(RuntimeError):
        async with sistema.bd.transaccion() as s:
            await notificaciones.avisar_finanzas(
                s, "comprobante.rechazado", {"comprobante_id": "c", "tipo": "boleta"},
                f"prueba:{uuid.uuid4()}", ahora,
            )  # fmt: skip
            raise RuntimeError("se revierte")
    assert await _uno(sistema, "SELECT count(*) FROM notificacion") == personas
    assert len(espia.publicados) == personas


async def test_bandeja_paginada(sistema: Sistema, espia: Espia) -> None:
    n, cuenta = await _cliente(sistema, "ntf.pagina@prueba.kuntur")
    ahora = datetime.now(UTC)
    async with sistema.bd.transaccion() as s:
        for i in range(3):
            await servicio.notificar(s, cuenta, "aprobacion.resuelta", f"t{i}", "c", {}, f"k{i}",
                                     ahora.replace(microsecond=i))  # fmt: skip
    r = (await n.get("/yo/notificaciones", params={"limite": 2})).json()
    assert [x["titulo"] for x in r["items"]] == ["t2", "t1"] and r["no_leidas"] == 3
    r = (await n.get("/yo/notificaciones", params={"cursor": r["cursor_siguiente"]})).json()
    assert [x["titulo"] for x in r["items"]] == ["t0"] and r["cursor_siguiente"] is None
    assert (await n.get("/yo/notificaciones", params={"cursor": "!!"})).status_code == 422
