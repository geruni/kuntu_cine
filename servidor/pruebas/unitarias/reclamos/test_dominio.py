"""Plazo en dias habiles, numero, codigo de seguimiento y hoja de reclamacion (T-047)."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from kuntur.plataforma.cripto import Firmador
from kuntur.plataforma.reloj import ZONA_LIMA
from kuntur.reclamos import dominio
from kuntur.reclamos.esquemas import PedidoReclamo, PedidoRespuesta

FIRMADOR = Firmador(b"k" * 32)


@pytest.mark.parametrize(
    ("desde", "n", "esperado"),
    [
        (date(2026, 11, 19), 1, date(2026, 11, 20)),  # jueves → viernes
        (date(2026, 11, 20), 1, date(2026, 11, 23)),  # viernes → lunes
        (date(2026, 11, 21), 1, date(2026, 11, 23)),  # sabado → lunes
        (date(2026, 11, 19), 15, date(2026, 12, 10)),
        (date(2026, 11, 21), 15, date(2026, 12, 11)),  # desde un sabado: mas de 15 corridos
    ],
)
def test_sumar_dias_habiles(desde: date, n: int, esperado: date) -> None:
    assert dominio.sumar_dias_habiles(desde, n) == esperado


def test_vence_a_la_misma_hora_de_lima() -> None:
    registrado = datetime(2026, 11, 21, 15, 0, tzinfo=UTC)  # sabado 10:00 en Lima
    vence = dominio.vence_en(registrado, 15).astimezone(ZONA_LIMA)
    assert vence.date() == date(2026, 12, 11) and (vence.hour, vence.minute) == (10, 0)


@pytest.mark.parametrize(
    ("ahora_lima", "limite"),
    [
        (datetime(2026, 12, 9, 8, 0, tzinfo=ZONA_LIMA), date(2026, 12, 11)),
        (datetime(2026, 12, 11, 8, 0, tzinfo=ZONA_LIMA), date(2026, 12, 15)),
        (datetime(2026, 12, 12, 8, 0, tzinfo=ZONA_LIMA), date(2026, 12, 15)),
    ],
)
def test_limite_por_vencer(ahora_lima: datetime, limite: date) -> None:
    """Miercoles: los que vencen el jueves. Viernes y sabado: los del lunes (sin repetir)."""
    assert dominio.limite_por_vencer(ahora_lima) == datetime.combine(
        limite, datetime.min.time(), ZONA_LIMA
    )


def test_numero_y_codigo() -> None:
    assert dominio.formatear_numero(2026, 17) == "LR-2026-000017"
    with pytest.raises(ValueError, match="agotaron"):
        dominio.formatear_numero(2026, 1_000_000)
    codigo = dominio.nuevo_codigo_seguimiento()
    assert len(codigo) == 14 and codigo.count("-") == 2
    guardado = dominio.hash_codigo(FIRMADOR, "LR-2026-000017", codigo)
    assert dominio.codigo_valido(FIRMADOR, "LR-2026-000017", codigo.replace("-", ""), guardado)
    assert not dominio.codigo_valido(FIRMADOR, "LR-2026-000018", codigo, guardado)
    assert not dominio.codigo_valido(FIRMADOR, "LR-2026-000017", codigo[:-1] + "x", guardado)
    assert not dominio.codigo_valido(FIRMADOR, "LR-2026-000017", None, guardado)


def _hoja(**cambios: Any) -> dict[str, Any]:
    c: dict[str, Any] = {
        "tipo": "reclamo", "sede_id": str(uuid4()), "nombre": "Zoraida Quispe",
        "doc_tipo": "dni", "doc_numero": "41234567", "domicilio": "Jr. Las Retamas 123",
        "telefono": "987654321", "correo": "Zoraida@Ejemplo.pe", "bien_tipo": "servicio",
        "monto_reclamado": "18.00", "descripcion": "Empezo tarde.", "pedido": "Devolucion.",
    }  # fmt: skip
    c.update(cambios)
    return c


def test_hoja_valida() -> None:
    p = PedidoReclamo.model_validate(_hoja(telefono="  ", codigo_compra=""))
    assert p.correo == "zoraida@ejemplo.pe" and p.telefono is None and p.codigo_compra is None
    assert p.centimos() == 1800 and p.errores_de_coherencia() == []


@pytest.mark.parametrize(
    "cambio",
    [
        {"tipo": "sugerencia"}, {"bien_tipo": "otro"}, {"monto_reclamado": "18.5"},
        {"monto_reclamado": "0.00"}, {"descripcion": "   "}, {"campo_desconocido": 1},
        {"correo": "no-es-correo"}, {"telefono": "abc"},
    ],
)  # fmt: skip
def test_hoja_invalida(cambio: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        PedidoReclamo.model_validate(_hoja(**cambio))


def test_coherencia_nombra_el_campo() -> None:
    p = PedidoReclamo.model_validate(_hoja(doc_numero="123", es_menor=True))
    assert {e["campo"] for e in p.errores_de_coherencia()} == {"doc_numero", "apoderado_nombre"}


def test_respuesta_de_al_menos_20() -> None:
    with pytest.raises(ValidationError):
        PedidoRespuesta.model_validate({"respuesta": "  Muy corta, 19 car.   "})
    assert PedidoRespuesta.model_validate({"respuesta": " " + "x" * 20}).respuesta == "x" * 20
