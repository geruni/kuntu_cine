"""Modelos de entrada de ``cuentas`` (E07 §3)."""

from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

from kuntur.cuentas.dominio import normalizar_correo
from kuntur.plataforma.esquemas import EsquemaEntrada


class _ConCorreo(EsquemaEntrada):
    correo: str = Field(max_length=254)

    @field_validator("correo")
    @classmethod
    def _correo(cls, valor: str) -> str:
        normal = normalizar_correo(valor)
        if normal is None:
            raise ValueError("No es un correo valido")
        return normal


class PedidoCodigo(_ConCorreo):
    pass


class PedidoSesion(_ConCorreo):
    codigo: str = Field(pattern=r"^\d{6}$")


class Consentimientos(EsquemaEntrada):
    terminos: str = Field(min_length=1, max_length=40)
    privacidad: str = Field(min_length=1, max_length=40)
    marketing: bool = False


class PedidoRegistro(EsquemaEntrada):
    token_registro: str = Field(min_length=1, max_length=1000)
    nombre: str = Field(min_length=1, max_length=100)
    # RN-43: la declaracion es obligatoria y solo puede ser verdadera.
    declara_mayor_edad: Literal[True]
    consentimientos: Consentimientos

    @field_validator("nombre")
    @classmethod
    def _nombre(cls, valor: str) -> str:
        limpio = " ".join(valor.split())
        if not limpio:
            raise ValueError("El nombre no puede estar vacio")
        return limpio


class PedidoCambioCuenta(EsquemaEntrada):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    telefono: str | None = Field(default=None, max_length=20)


class PedidoMarketing(EsquemaEntrada):
    otorgado: bool


class PedidoIngresoPersonal(_ConCorreo):
    contrasena: str = Field(min_length=1, max_length=200)


class PedidoTotp(EsquemaEntrada):
    codigo: str = Field(pattern=r"^\d{6}$")


class PedidoBorrado(EsquemaEntrada):
    """``DELETE /yo``: el codigo de acceso pedido en los ultimos 10 min (E10 §2.3)."""

    codigo: str = Field(pattern=r"^\d{6}$")


class PedidoContrasena(EsquemaEntrada):
    actual: str = Field(min_length=1, max_length=200)
    nueva: str = Field(min_length=1, max_length=200)


class PedidoNuevoPersonal(_ConCorreo):
    nombre: str = Field(min_length=1, max_length=100)
    rol: str = Field(max_length=40)
    sede_id: UUID | None = None
    contrasena_inicial: str = Field(min_length=1, max_length=200)


class PedidoCambioPersonal(EsquemaEntrada):
    """Solo cambia lo que viene; ``sede_id: null`` explicito quita la sede."""

    rol: str | None = Field(default=None, max_length=40)
    sede_id: UUID | None = None
    activo: bool | None = None


# --- llaves de acceso (T-015) ------------------------------------------------------------
# E07 §3 dice "respuesta del autenticador": se usa la serializacion estandar de WebAuthn
# (PublicKeyCredential.toJSON, en base64url), con sus nombres en ingles. `response` y
# `clientExtensionResults` las valida la libreria `webauthn`, no este modelo.


class _RespuestaAutenticador(EsquemaEntrada):
    id: str = Field(min_length=1, max_length=1024)
    raw_id: str = Field(alias="rawId", min_length=1, max_length=1024)
    type: Literal["public-key"]
    response: dict[str, Any]
    client_extension_results: dict[str, Any] = Field(
        default_factory=dict, alias="clientExtensionResults"
    )
    authenticator_attachment: str | None = Field(
        default=None, alias="authenticatorAttachment", max_length=40
    )

    def credencial(self) -> dict[str, Any]:
        """La respuesta como la espera `webauthn`, sin los campos propios de Kuntur."""
        return self.model_dump(by_alias=True, exclude={"nombre"}, exclude_none=True)


class PedidoRegistroPasskey(_RespuestaAutenticador):
    nombre: str = Field(min_length=1, max_length=60)


class PedidoAccesoPasskey(_RespuestaAutenticador):
    pass


class PedidoVacio(EsquemaEntrada):
    pass
