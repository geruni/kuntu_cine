"""Bandeja y cola de correos (E08 §2, E06 §11).

- **Idempotente:** la notificacion lleva la clave ``<evento_id>:<cuenta_id>`` y el correo
  ``<evento_id>:<plantilla>:<cuenta_id>``; un evento entregado dos veces (F19) no crea dos.
- **Ningun suscriptor envia:** encolar es insertar en ``correo_saliente`` en la transaccion de quien
  llama; lo envia ``enviar_correos`` (E08 §2 regla 5).
- **En vivo despues del ``COMMIT``:** ``notificacion.nueva`` se publica con ``bd.al_confirmar``,
  solo si la notificacion se creo de verdad (E08 §2 regla 2).
- Nunca se registran correos, nombres ni cuerpos.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

import structlog
import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas import fachada as cuentas
from kuntur.notificaciones import repositorio
from kuntur.notificaciones.puertos import Adjunto
from kuntur.plataforma import bd
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.reloj import en_lima

AAD_DESTINO = "correo_saliente.destino_cifrado"  # E10 §6: "<tabla>.<columna>"
_registro = structlog.get_logger("kuntur.notificaciones")

# Lo que un modulo de arriba (compras, comprobantes) aporta a una plantilla al enviarla: valores
# para el texto y adjuntos. ``notificaciones`` (N2) no lee sus tablas (E03 §7.3).
Contexto = Callable[[AsyncSession, UUID], Awaitable[tuple[dict[str, str], list[Adjunto]] | None]]
CuentaDeCompra = Callable[[AsyncSession, UUID], Awaitable[tuple[bool, UUID | None]]]
# El ``correo_entrega`` de una compra de taquilla sin cuenta (E08 §2 regla 1).
CorreoDeCompra = Callable[[AsyncSession, UUID], Awaitable[str | None]]


@dataclass(frozen=True)
class Reclamante:
    """A quien avisar de un reclamo (E08 §2): su correo y, si lo presento con sesion, su cuenta.
    ``clase`` es ``reclamo`` o ``queja``; ``vence`` ya viene en hora de Lima, para el texto."""

    cuenta_id: UUID | None
    correo: str = field(repr=False)
    numero: str
    clase: str
    vence: str


# Lo aporta ``reclamos`` (N7): ``notificaciones`` no lee su tabla (E03 §7.3).
ReclamanteDe = Callable[[AsyncSession, UUID], Awaitable[Reclamante | None]]


@dataclass
class _Config:
    cifrador: Cifrador | None = None
    vivo: Any = None
    url_publica: str = ""
    cuenta_de_compra: CuentaDeCompra | None = None
    correo_de_compra: CorreoDeCompra | None = None
    contextos: dict[str, Contexto] = field(default_factory=dict)
    reclamante: ReclamanteDe | None = None


_config = _Config()


def configurar(
    cifrador: Cifrador,
    vivo: Any,
    url_publica: str,
    cuenta_de_compra: CuentaDeCompra,
    contextos: Mapping[str, Contexto],
    correo_de_compra: CorreoDeCompra | None = None,
    reclamante: ReclamanteDe | None = None,
) -> None:
    """Lo llaman ``principal`` y el ``worker``; ``contextos``: ``{"compra", "comprobante"}``."""
    _config.reclamante = reclamante
    _config.cifrador = cifrador
    _config.vivo = vivo
    _config.url_publica = url_publica.rstrip("/")
    _config.cuenta_de_compra = cuenta_de_compra
    _config.correo_de_compra = correo_de_compra
    _config.contextos = dict(contextos)


def config() -> _Config:
    return _config


async def cuenta_de_compra(sesion: AsyncSession, compra_id: UUID) -> UUID | None:
    if _config.cuenta_de_compra is None:
        raise RuntimeError("notificaciones sin configurar")
    existe, cuenta = await _config.cuenta_de_compra(sesion, compra_id)
    return cuenta if existe else None


async def reclamante(sesion: AsyncSession, reclamo_id: UUID) -> Reclamante | None:
    if _config.reclamante is None:
        raise RuntimeError("notificaciones sin configurar")
    return await _config.reclamante(sesion, reclamo_id)


async def correo_de_compra(sesion: AsyncSession, compra_id: UUID) -> str | None:
    if _config.correo_de_compra is None:
        return None
    return await _config.correo_de_compra(sesion, compra_id)


# --- bandeja ---------------------------------------------------------------------------------


async def notificar(
    sesion: AsyncSession,
    cuenta_id: UUID,
    tipo: str,
    titulo: str,
    cuerpo: str,
    datos: Mapping[str, Any],
    clave: str,
    ahora: datetime,
) -> bool:
    """Crea la notificacion de bandeja (una por clave) y avisa en ``cuenta:<id>`` tras el
    ``COMMIT``. Verdadero si la creo esta llamada."""
    nid = uuid6.uuid7()
    creada = await repositorio.insertar_notificacion(
        sesion,
        {
            "id": nid,
            "cuenta_id": cuenta_id,
            "tipo": tipo,
            "titulo": titulo,
            "cuerpo": cuerpo,
            "datos": dict(datos),
            "clave": clave,
            "creado_en": ahora,
        },
    )
    if creada and _config.vivo is not None:
        vivo = _config.vivo

        async def avisar() -> None:
            await vivo.publicar(
                f"cuenta:{cuenta_id}", "notificacion.nueva", {"id": str(nid), "tipo": tipo,
                                                               "titulo": titulo},
            )  # fmt: skip

        bd.al_confirmar(sesion, avisar)
    return creada


async def notificar_rol(
    sesion: AsyncSession,
    rol: str,
    tipo: str,
    titulo: str,
    cuerpo: str,
    datos: Mapping[str, Any],
    clave_base: str,
    ahora: datetime,
    *,
    excepto: UUID | None = None,
    sede_id: UUID | None = None,
) -> list[UUID]:
    """A todo el personal activo con ``rol`` (salvo ``excepto``; con ``sede_id``, solo el de esa
    sede). Devuelve a quienes."""
    destinatarios = [c for c in await cuentas.cuentas_con_rol(sesion, rol, sede_id) if c != excepto]
    for cuenta_id in destinatarios:
        await notificar(
            sesion, cuenta_id, tipo, titulo, cuerpo, datos, f"{clave_base}:{cuenta_id}", ahora
        )
    return destinatarios


async def vista_bandeja(
    sesion: AsyncSession, cuenta_id: UUID, limite: int, cursor: tuple[datetime, UUID] | None
) -> tuple[dict[str, Any], tuple[datetime, UUID] | None]:
    filas = await repositorio.de_cuenta(sesion, cuenta_id, limite + 1, cursor)
    siguiente = None
    if len(filas) > limite:
        filas = filas[:limite]
        siguiente = (filas[-1].creado_en, filas[-1].id)
    return {
        "items": [
            {
                "id": str(f.id),
                "tipo": f.tipo,
                "titulo": f.titulo,
                "cuerpo": f.cuerpo,
                "datos": f.datos,
                "leida_en": None if f.leida_en is None else en_lima(f.leida_en),
                "creado_en": en_lima(f.creado_en),
            }
            for f in filas
        ],
        "no_leidas": await repositorio.no_leidas(sesion, cuenta_id),
    }, siguiente


# --- correo ----------------------------------------------------------------------------------


async def encolar_correo(
    sesion: AsyncSession,
    cuenta_id: UUID,
    plantilla: str,
    datos: Mapping[str, Any],
    clave: str,
    ahora: datetime,
) -> bool:
    """Correo ``pendiente`` al correo de la cuenta. ``datos`` solo lleva ids y montos."""
    if _config.cifrador is None:
        raise RuntimeError("notificaciones sin configurar")
    destino = await cuentas.correo_de(sesion, cuenta_id)
    if destino is None:
        return False  # cuenta eliminada o bloqueada: no hay a quien escribir
    return await repositorio.insertar_correo(
        sesion,
        {
            "id": uuid6.uuid7(),
            "cuenta_id": cuenta_id,
            "destino_cifrado": _config.cifrador.cifrar(destino, AAD_DESTINO),
            "plantilla": plantilla,
            "datos": dict(datos),
            "clave": clave,
            "ahora": ahora,
        },
    )


def destino_en_claro(cifrado: bytes) -> str:
    if _config.cifrador is None:
        raise RuntimeError("notificaciones sin configurar")
    return _config.cifrador.descifrar(cifrado, AAD_DESTINO)


async def encolar_correo_a(
    sesion: AsyncSession,
    destino: str,
    plantilla: str,
    datos: Mapping[str, Any],
    clave: str,
    ahora: datetime,
) -> bool:
    """Correo ``pendiente`` a una direccion sin cuenta (``correo_entrega`` de taquilla). El destino
    se guarda cifrado, igual que en ``encolar_correo``, y nunca se registra."""
    if _config.cifrador is None:
        raise RuntimeError("notificaciones sin configurar")
    return await repositorio.insertar_correo(
        sesion,
        {
            "id": uuid6.uuid7(),
            "cuenta_id": None,
            "destino_cifrado": _config.cifrador.cifrar(destino, AAD_DESTINO),
            "plantilla": plantilla,
            "datos": dict(datos),
            "clave": clave,
            "ahora": ahora,
        },
    )
