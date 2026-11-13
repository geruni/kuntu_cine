"""Forma canonica y hash de la auditoria (E09 §12)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta, timezone

import pytest

from kuntur.auditoria.dominio import (
    HASH_INICIAL,
    SISTEMA,
    Actor,
    encadenar,
    forma_canonica,
    normalizar_datos,
)

ACTOR = uuid.UUID("0193a000-0000-7000-8000-000000000001")


def _canon(**cambios: object) -> bytes:
    base: dict[str, object] = {
        "seq": 1,
        "ocurrido_en": datetime(2026, 11, 12, 19, 30, tzinfo=UTC),
        "actor_id": ACTOR,
        "actor_rol": "gerencia_comercial",
        "sede_id": None,
        "accion": "parametro.modificado",
        "entidad": "parametro",
        "entidad_id": "apartado_duracion_seg",
        "datos": {"despues": 120, "antes": 480, "clave": "apartado_duracion_seg"},
    }
    base.update(cambios)
    return forma_canonica(**base)  # type: ignore[arg-type]


def test_forma_canonica_exacta() -> None:
    assert _canon() == (
        b'{"accion":"parametro.modificado","actor_id":"0193a000-0000-7000-8000-000000000001",'
        b'"actor_rol":"gerencia_comercial","datos":{"antes":480,"clave":"apartado_duracion_seg",'
        b'"despues":120},"entidad":"parametro","entidad_id":"apartado_duracion_seg",'
        b'"ocurrido_en":"2026-11-12T19:30:00.000000+00:00","sede_id":null,"seq":1}'
    )


def test_la_zona_de_la_fecha_no_cambia_el_canon() -> None:
    lima = timezone(timedelta(hours=-5))
    assert _canon(ocurrido_en=datetime(2026, 11, 12, 14, 30, tzinfo=lima)) == _canon()
    with pytest.raises(ValueError):
        _canon(ocurrido_en=datetime(2026, 11, 12, 19, 30))  # noqa: DTZ001


def test_texto_no_ascii_en_utf8() -> None:
    assert "Señal".encode() in _canon(datos={"nombre_sala": "Señal"})


def test_encadenar_es_sha256_del_anterior_mas_canon() -> None:
    canon = _canon()
    assert encadenar(HASH_INICIAL, canon) == hashlib.sha256(bytes(32) + canon).digest()
    assert encadenar(b"\x01" * 32, canon) != encadenar(HASH_INICIAL, canon)


def test_cualquier_cambio_cambia_el_hash() -> None:
    original = encadenar(HASH_INICIAL, _canon())
    for cambio in (
        {"seq": 2},
        {"actor_rol": "admin_ti"},
        {"datos": {"antes": 480, "despues": 121, "clave": "apartado_duracion_seg"}},
        {"ocurrido_en": datetime(2026, 11, 12, 19, 30, 0, 1, tzinfo=UTC)},
    ):
        assert encadenar(HASH_INICIAL, _canon(**cambio)) != original


def test_datos_no_admiten_float() -> None:
    with pytest.raises(TypeError):
        normalizar_datos({"monto": 18.5})
    with pytest.raises(TypeError):
        normalizar_datos({"lista": [{"x": 1.0}]})
    assert normalizar_datos({"id": ACTOR, "monto_centimos": 1850}) == {
        "id": str(ACTOR),
        "monto_centimos": 1850,
    }


def test_actor_valida_rol() -> None:
    assert SISTEMA.rol == "sistema"
    with pytest.raises(ValueError):
        Actor(id=ACTOR, rol="gerente")
    with pytest.raises(ValueError):
        Actor(id=ACTOR, rol="sistema")
