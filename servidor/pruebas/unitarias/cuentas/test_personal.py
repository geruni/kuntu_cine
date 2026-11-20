"""Permisos (E10 §3, §4), contrasenas (Argon2id) y TOTP (RFC 6238)."""

import uuid
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlparse

import pytest

from kuntur.auditoria.dominio import ROLES
from kuntur.cuentas import contrasenas, permisos, totp
from kuntur.cuentas.acceso import exigir_permiso, exigir_sede
from kuntur.cuentas.dominio import Usuario
from kuntur.plataforma.errores import ErrorDeNegocio

# E02 §5, copiados a mano: si permisos.py pierde o inventa uno, esta prueba lo nota.
PERMISOS_E02 = {
    "taquilla.vender", "caja.operar", "ingreso.validar", "aforo.ver", "lectores.ver",
    "catalogo.administrar", "sede.administrar", "pelicula.administrar", "funcion.cancelar",
    "asiento.bloquear", "precio.administrar", "preventa.administrar", "parametro.administrar",
    "panel.ver", "pronostico.ver", "cortesia.emitir", "aprobacion.resolver", "reembolso.manual",
    "conciliacion.gestionar", "reporte.exportar", "auditoria.ver", "personal.administrar",
    "reclamo.gestionar", "antifraude.ver",
}  # fmt: skip

SEDE_A, SEDE_B = uuid.uuid4(), uuid.uuid4()
AHORA = datetime(2026, 11, 12, tzinfo=UTC)


def _usuario(rol: str, sede: uuid.UUID | None = None, *, mfa: bool = True) -> Usuario:
    return Usuario(
        cuenta_id=uuid.uuid4(),
        sesion_id=uuid.uuid4(),
        tipo="cliente" if rol == "cliente" else "personal",
        rol=rol,
        sede_id=sede,
        mfa_verificado_en=AHORA if mfa else None,
        debe_cambiar_contrasena=False,
    )


def test_la_matriz_tiene_exactamente_los_permisos_y_roles_de_E02() -> None:
    assert set(permisos.PERMISOS) == PERMISOS_E02
    roles = {r for por_rol in permisos.PERMISOS.values() for r in por_rol}
    assert roles <= set(permisos.ROLES_PERSONAL) <= ROLES
    assert "cliente" not in roles


@pytest.mark.parametrize(
    ("permiso", "rol", "esperado"),
    [
        ("taquilla.vender", "cajero", "sede"),
        ("taquilla.vender", "supervisor_sede", None),
        ("aforo.ver", "gerencia_comercial", "todas"),
        ("aforo.ver", "operaciones", "sede"),
        ("sede.administrar", "operaciones", "todas"),
        ("parametro.administrar", "gerencia_comercial", "todas"),
        ("parametro.administrar", "cajero", None),
        ("personal.administrar", "admin_ti", "todas"),
        ("personal.administrar", "gerencia_comercial", None),
        ("precio.administrar", "admin_ti", None),
        ("auditoria.ver", "finanzas", "todas"),
        ("reclamo.gestionar", "supervisor_sede", "sede"),
        ("panel.ver", "cliente", None),
    ],
)
def test_alcance_segun_E10(permiso: str, rol: str, esperado: str | None) -> None:
    assert permisos.alcance(permiso, rol) == esperado


def test_permiso_inexistente_es_error_de_programacion() -> None:
    with pytest.raises(KeyError):
        permisos.alcance("todo.poder", "admin_ti")


def _codigo(accion: object) -> str:
    with pytest.raises(ErrorDeNegocio) as e:
        accion()  # type: ignore[operator]
    return e.value.codigo


def test_exigir_permiso_con_sede() -> None:
    cajero = _usuario("cajero", SEDE_A)
    exigir_permiso(cajero, "taquilla.vender", SEDE_A)
    assert _codigo(lambda: exigir_permiso(cajero, "taquilla.vender", SEDE_B)) == "SIN_PERMISO"
    assert _codigo(lambda: exigir_permiso(cajero, "taquilla.vender", None)) == "SIN_PERMISO"
    assert _codigo(lambda: exigir_permiso(cajero, "panel.ver")) == "SIN_PERMISO"
    gerente = _usuario("gerencia_comercial")
    exigir_permiso(gerente, "aforo.ver", SEDE_B)  # todas las sedes
    exigir_sede(gerente, "aforo.ver", None)


def test_sin_segundo_factor_es_mfa_requerido_antes_que_el_rol() -> None:
    sin_mfa = _usuario("cajero", SEDE_A, mfa=False)
    assert _codigo(lambda: exigir_permiso(sin_mfa, "taquilla.vender", SEDE_A)) == "MFA_REQUERIDO"
    assert _codigo(lambda: exigir_permiso(sin_mfa, "panel.ver")) == "MFA_REQUERIDO"


def test_el_cliente_no_tiene_permisos() -> None:
    assert _codigo(lambda: exigir_permiso(_usuario("cliente"), "panel.ver")) == "SIN_PERMISO"


# --- contrasenas -------------------------------------------------------------------------


def test_argon2id_con_los_parametros_de_E10() -> None:
    h = contrasenas.cifrar("Una-Contrasena-Larga")
    assert h.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert contrasenas.coincide("Una-Contrasena-Larga", h)
    assert not contrasenas.coincide("una-contrasena-larga", h)
    assert not contrasenas.coincide("x", "no-es-un-hash")
    assert contrasenas.cifrar("Una-Contrasena-Larga") != h  # sal aleatoria


@pytest.mark.parametrize(
    ("contrasena", "valida"),
    [
        ("corta-11ch!", False),
        ("Password1234", False),
        ("QWERTY123456", False),
        ("kunturcines2026", False),
        ("Kuntur-Prueba-2026!", True),
        ("una frase larga y rara", True),
    ],
)
def test_contrasena_minimo_12_y_no_comun(contrasena: str, valida: bool) -> None:
    assert (contrasenas.motivo_invalida(contrasena) is None) is valida


# --- TOTP --------------------------------------------------------------------------------


def test_vector_de_RFC_6238() -> None:
    # RFC 6238, apendice B (SHA-1): T = 59 → 94287082; con 6 digitos, los 6 ultimos.
    secreto = b"12345678901234567890"
    assert totp.codigo_en(secreto, 59 // 30) == "287082"
    assert totp.codigo_en(secreto, 1111111109 // 30) == "081804"


def test_tolerancia_de_un_paso_y_sin_reutilizar() -> None:
    secreto = totp.nuevo_secreto()
    ahora = 1_800_000_000.0
    paso = int(ahora // 30)
    for desplazamiento in (-1, 0, 1):
        codigo = totp.codigo_en(secreto, paso + desplazamiento)
        assert totp.paso_valido(secreto, codigo, ahora, None) == paso + desplazamiento
    assert totp.paso_valido(secreto, totp.codigo_en(secreto, paso - 2), ahora, None) is None
    assert totp.paso_valido(secreto, totp.codigo_en(secreto, paso + 2), ahora, None) is None
    codigo = totp.codigo_en(secreto, paso)
    assert totp.paso_valido(secreto, codigo, ahora, paso) is None  # ya usado
    assert totp.paso_valido(secreto, codigo, ahora, paso - 1) == paso
    assert totp.paso_valido(secreto, "12345", ahora, None) is None
    assert totp.paso_valido(secreto, "abcdef", ahora, None) is None


def test_secreto_de_160_bits_y_uri_otpauth() -> None:
    secreto = totp.nuevo_secreto()
    assert len(secreto) == 20
    assert totp.desde_base32(totp.en_base32(secreto)) == secreto
    uri = urlparse(totp.uri_otpauth(secreto, "ana@kuntur.pe"))
    assert uri.scheme == "otpauth"
    assert uri.netloc == "totp"
    consulta = parse_qs(uri.query)
    assert consulta["secret"] == [totp.en_base32(secreto)]
    assert consulta["issuer"] == ["Kuntur Cines"]
    assert (consulta["digits"], consulta["period"]) == (["6"], ["30"])


def test_permisos_de_un_rol_salen_de_la_matriz() -> None:
    # T-051: la web muestra pantallas con esta lista; debe coincidir con `alcance`.
    for rol in permisos.ROLES_PERSONAL:
        esperados = sorted(p for p in PERMISOS_E02 if permisos.alcance(p, rol) is not None)
        assert permisos.permisos_de(rol) == esperados
    assert permisos.permisos_de("finanzas") == [
        "antifraude.ver", "auditoria.ver", "conciliacion.gestionar", "reclamo.gestionar",
        "reembolso.manual", "reporte.exportar",
    ]  # fmt: skip
    assert permisos.permisos_de("cliente") == []
