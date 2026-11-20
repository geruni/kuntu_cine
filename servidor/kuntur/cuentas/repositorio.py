"""SQL de ``cuentas`` (E06 §2). Unico lugar que toca sus tablas."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cuentas.dominio import CodigoGuardado

# --- codigo_acceso -----------------------------------------------------------------------


async def insertar_codigo(
    sesion: AsyncSession,
    codigo_id: UUID,
    correo: str,
    codigo_hash: bytes,
    vence_en: datetime,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO codigo_acceso (id, correo, codigo_hash, vence_en, creado_en) "
            "VALUES (:id, :correo, :h, :vence, :ahora)"
        ),
        {"id": codigo_id, "correo": correo, "h": codigo_hash, "vence": vence_en, "ahora": ahora},
    )


_ULTIMO_CODIGO = (
    "SELECT id, codigo_hash, vence_en, intentos, usado_en FROM codigo_acceso "
    "WHERE correo = :correo ORDER BY creado_en DESC, id DESC LIMIT 1"
)
_ULTIMO_CODIGO_BLOQUEADO = _ULTIMO_CODIGO + " FOR UPDATE"


async def ultimo_codigo(
    sesion: AsyncSession, correo: str, *, bloquear: bool = True
) -> tuple[UUID, CodigoGuardado] | None:
    """El codigo mas reciente del correo, bloqueado. Solo ese vale: pedir otro anula el anterior."""
    fila = (
        await sesion.execute(
            text(_ULTIMO_CODIGO_BLOQUEADO if bloquear else _ULTIMO_CODIGO),
            {"correo": correo},
        )
    ).one_or_none()
    if fila is None:
        return None
    return fila.id, CodigoGuardado(
        codigo_hash=bytes(fila.codigo_hash),
        vence_en=fila.vence_en,
        intentos=fila.intentos,
        usado_en=fila.usado_en,
    )


async def sumar_intento(sesion: AsyncSession, codigo_id: UUID) -> None:
    await sesion.execute(
        text("UPDATE codigo_acceso SET intentos = intentos + 1 WHERE id = :id"), {"id": codigo_id}
    )


async def marcar_codigo_usado(sesion: AsyncSession, codigo_id: UUID, ahora: datetime) -> bool:
    resultado = await sesion.execute(
        text("UPDATE codigo_acceso SET usado_en = :ahora WHERE id = :id AND usado_en IS NULL"),
        {"id": codigo_id, "ahora": ahora},
    )
    return bool(getattr(resultado, "rowcount", 0))


# --- cuenta ------------------------------------------------------------------------------


async def cuenta_cliente_por_correo(sesion: AsyncSession, correo: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT id, estado, bloqueada_hasta FROM cuenta "
                "WHERE tipo = 'cliente' AND correo = :correo AND estado <> 'eliminada'"
            ),
            {"correo": correo},
        )
    ).one_or_none()


async def insertar_cuenta_cliente(
    sesion: AsyncSession, cuenta_id: UUID, correo: str, nombre: str, ahora: datetime
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO cuenta (id, tipo, correo, nombre, estado, declaro_mayor_edad_en, "
            "creado_en, ultimo_acceso_en) "
            "VALUES (:id, 'cliente', :correo, :nombre, 'activa', :ahora, :ahora, :ahora)"
        ),
        {"id": cuenta_id, "correo": correo, "nombre": nombre, "ahora": ahora},
    )


async def registrar_acceso(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    await sesion.execute(
        text("UPDATE cuenta SET ultimo_acceso_en = :ahora WHERE id = :id"),
        {"id": cuenta_id, "ahora": ahora},
    )


async def vista_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT c.id, c.tipo, c.correo, c.nombre, c.creado_en, p.rol, p.sede_id, "
                "EXISTS (SELECT 1 FROM credencial_passkey k WHERE k.cuenta_id = c.id) "
                "  AS tiene_passkey "
                "FROM cuenta c LEFT JOIN personal p ON p.cuenta_id = c.id WHERE c.id = :id"
            ),
            {"id": cuenta_id},
        )
    ).one_or_none()


async def actualizar_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, cambios: dict[str, str | bytes]
) -> None:
    # Las columnas vienen del servicio (nombre, telefono_cifrado), nunca del cliente.
    columnas = {"nombre", "telefono_cifrado"}
    if not cambios or not set(cambios) <= columnas:
        raise ValueError("columnas de cuenta no permitidas")
    asignaciones = ", ".join(f"{c} = :{c}" for c in sorted(cambios))
    await sesion.execute(
        text(f"UPDATE cuenta SET {asignaciones} WHERE id = :id"),  # noqa: S608
        {**cambios, "id": cuenta_id},
    )


# --- documentos legales y consentimientos ------------------------------------------------


async def documento_vigente(sesion: AsyncSession, tipo: str, ahora: datetime) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT tipo, version, contenido_md, vigente_desde FROM documento_legal "
                "WHERE tipo = :tipo AND vigente_desde <= :ahora "
                "ORDER BY vigente_desde DESC LIMIT 1"
            ),
            {"tipo": tipo, "ahora": ahora},
        )
    ).one_or_none()


async def insertar_consentimiento(
    sesion: AsyncSession,
    consentimiento_id: UUID,
    cuenta_id: UUID,
    tipo: str,
    version: str,
    otorgado: bool,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO consentimiento (id, cuenta_id, tipo, version, otorgado, registrado_en) "
            "VALUES (:id, :cuenta, :tipo, :version, :otorgado, :ahora)"
        ),
        {
            "id": consentimiento_id,
            "cuenta": cuenta_id,
            "tipo": tipo,
            "version": version,
            "otorgado": otorgado,
            "ahora": ahora,
        },
    )


async def consentimientos_vigentes(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    """El ultimo registro de cada tipo (la tabla es un historial: solo se inserta)."""
    filas = await sesion.execute(
        text(
            "SELECT DISTINCT ON (tipo) tipo, version, otorgado, registrado_en FROM consentimiento "
            "WHERE cuenta_id = :c ORDER BY tipo, registrado_en DESC, id DESC"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


# --- sesion ------------------------------------------------------------------------------


async def insertar_sesion(
    sesion: AsyncSession,
    *,
    sesion_id: UUID,
    cuenta_id: UUID,
    token_hash: bytes,
    metodo: str,
    mfa_verificado_en: datetime | None,
    dispositivo: str,
    ahora: datetime,
    vence_en: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO sesion (id, cuenta_id, token_hash, metodo, mfa_verificado_en, "
            "dispositivo, creado_en, ultimo_uso_en, vence_en) "
            "VALUES (:id, :cuenta, :h, :metodo, :mfa, :dispositivo, :ahora, :ahora, :vence)"
        ),
        {
            "id": sesion_id,
            "cuenta": cuenta_id,
            "h": token_hash,
            "metodo": metodo,
            "mfa": mfa_verificado_en,
            "dispositivo": dispositivo,
            "ahora": ahora,
            "vence": vence_en,
        },
    )


async def sesion_por_hash(sesion: AsyncSession, token_hash: bytes) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT s.id, s.cuenta_id, s.mfa_verificado_en, s.vence_en, s.ultimo_uso_en, "
                "s.revocada_en, c.tipo, c.estado, p.rol, p.sede_id, p.activo, "
                "p.debe_cambiar_contrasena "
                "FROM sesion s JOIN cuenta c ON c.id = s.cuenta_id "
                "LEFT JOIN personal p ON p.cuenta_id = c.id WHERE s.token_hash = :h"
            ),
            {"h": token_hash},
        )
    ).one_or_none()


async def renovar_sesion(
    sesion: AsyncSession, sesion_id: UUID, ahora: datetime, vence_en: datetime
) -> None:
    await sesion.execute(
        text(
            "UPDATE sesion SET ultimo_uso_en = :ahora, vence_en = :vence "
            "WHERE id = :id AND revocada_en IS NULL"
        ),
        {"id": sesion_id, "ahora": ahora, "vence": vence_en},
    )


async def revocar_sesion(
    sesion: AsyncSession, sesion_id: UUID, cuenta_id: UUID, ahora: datetime
) -> bytes | None:
    """Revoca una sesion activa de la cuenta. Devuelve su ``token_hash`` (para la cache)."""
    fila = (
        await sesion.execute(
            text(
                "UPDATE sesion SET revocada_en = :ahora "
                "WHERE id = :id AND cuenta_id = :c AND revocada_en IS NULL AND vence_en > :ahora "
                "RETURNING token_hash"
            ),
            {"id": sesion_id, "c": cuenta_id, "ahora": ahora},
        )
    ).one_or_none()
    return None if fila is None else bytes(fila.token_hash)


async def revocar_sesiones_de(
    sesion: AsyncSession, cuenta_id: UUID, ahora: datetime, *, salvo: UUID | None = None
) -> list[bytes]:
    filas = await sesion.execute(
        text(
            "UPDATE sesion SET revocada_en = :ahora "
            "WHERE cuenta_id = :c AND revocada_en IS NULL "
            "AND (CAST(:salvo AS uuid) IS NULL OR id <> :salvo) RETURNING token_hash"
        ),
        {"c": cuenta_id, "ahora": ahora, "salvo": salvo},
    )
    return [bytes(f.token_hash) for f in filas]


async def sesiones_activas(
    sesion: AsyncSession, cuenta_id: UUID, ahora: datetime
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, dispositivo, creado_en, ultimo_uso_en FROM sesion "
            "WHERE cuenta_id = :c AND revocada_en IS NULL AND vence_en > :ahora "
            "ORDER BY creado_en, id"
        ),
        {"c": cuenta_id, "ahora": ahora},
    )
    return list(filas)


# --- altas masivas (semilla y POST /api/prueba/sesiones) ---------------------------------


async def clientes_por_correos(sesion: AsyncSession, correos: Sequence[str]) -> dict[str, UUID]:
    filas = await sesion.execute(
        text(
            "SELECT id, correo::text AS correo FROM cuenta WHERE tipo = 'cliente' "
            "AND estado <> 'eliminada' AND correo = ANY(CAST(:correos AS citext[]))"
        ),
        {"correos": list(correos)},
    )
    return {f.correo: f.id for f in filas}


async def insertar_clientes_masivo(
    sesion: AsyncSession,
    ids: Sequence[UUID],
    correos: Sequence[str],
    nombres: Sequence[str],
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO cuenta (id, tipo, correo, nombre, estado, declaro_mayor_edad_en, "
            "creado_en) SELECT i, 'cliente', c, n, 'activa', :ahora, :ahora "
            "FROM unnest(CAST(:ids AS uuid[]), CAST(:correos AS citext[]), "
            "CAST(:nombres AS text[])) AS t(i, c, n)"
        ),
        {"ids": list(ids), "correos": list(correos), "nombres": list(nombres), "ahora": ahora},
    )


async def insertar_consentimientos_masivo(
    sesion: AsyncSession,
    ids: Sequence[UUID],
    cuentas: Sequence[UUID],
    tipos: Sequence[str],
    versiones: Sequence[str],
    otorgados: Sequence[bool],
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO consentimiento (id, cuenta_id, tipo, version, otorgado, registrado_en) "
            "SELECT i, c, t, v, o, :ahora FROM unnest(CAST(:ids AS uuid[]), "
            "CAST(:cuentas AS uuid[]), CAST(:tipos AS text[]), CAST(:versiones AS text[]), "
            "CAST(:otorgados AS boolean[])) AS x(i, c, t, v, o)"
        ),
        {
            "ids": list(ids),
            "cuentas": list(cuentas),
            "tipos": list(tipos),
            "versiones": list(versiones),
            "otorgados": list(otorgados),
            "ahora": ahora,
        },
    )


async def insertar_sesiones_masivo(
    sesion: AsyncSession,
    *,
    ids: Sequence[UUID],
    cuentas: Sequence[UUID],
    hashes: Sequence[bytes],
    metodo: str,
    mfa_verificado_en: datetime | None,
    dispositivo: str,
    ahora: datetime,
    vence_en: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO sesion (id, cuenta_id, token_hash, metodo, mfa_verificado_en, "
            "dispositivo, creado_en, ultimo_uso_en, vence_en) "
            "SELECT i, c, h, :metodo, :mfa, :dispositivo, :ahora, :ahora, :vence "
            "FROM unnest(CAST(:ids AS uuid[]), CAST(:cuentas AS uuid[]), "
            "CAST(:hashes AS bytea[])) AS x(i, c, h)"
        ),
        {
            "ids": list(ids),
            "cuentas": list(cuentas),
            "hashes": list(hashes),
            "metodo": metodo,
            "mfa": mfa_verificado_en,
            "dispositivo": dispositivo,
            "ahora": ahora,
            "vence": vence_en,
        },
    )


# --- personal (T-010) --------------------------------------------------------------------

_COLUMNAS_PERSONAL = (
    "c.id, c.correo::text AS correo, c.nombre, c.estado, c.bloqueada_hasta, c.creado_en, "
    "c.ultimo_acceso_en, p.rol, p.sede_id, p.contrasena_hash, p.debe_cambiar_contrasena, "
    "p.totp_secreto_cifrado, p.totp_confirmado_en, p.totp_ultimo_paso, p.activo"
)


async def personal_por_correo(sesion: AsyncSession, correo: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS_PERSONAL} FROM cuenta c JOIN personal p ON p.cuenta_id = c.id "  # noqa: S608
                "WHERE c.tipo = 'personal' AND c.correo = :correo AND c.estado <> 'eliminada'"
            ),
            {"correo": correo},
        )
    ).one_or_none()


async def personal_bloqueado(sesion: AsyncSession, cuenta_id: UUID) -> Row[Any] | None:
    """La fila de personal, bloqueada para cambiarla (``FOR UPDATE``)."""
    return (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS_PERSONAL} FROM cuenta c JOIN personal p ON p.cuenta_id = c.id "  # noqa: S608
                "WHERE c.id = :id AND c.tipo = 'personal' AND c.estado <> 'eliminada' "
                "FOR UPDATE OF p"
            ),
            {"id": cuenta_id},
        )
    ).one_or_none()


async def guardar_secreto_totp(sesion: AsyncSession, cuenta_id: UUID, cifrado: bytes) -> None:
    await sesion.execute(
        text(
            "UPDATE personal SET totp_secreto_cifrado = :s, totp_confirmado_en = NULL, "
            "totp_ultimo_paso = NULL WHERE cuenta_id = :id"
        ),
        {"id": cuenta_id, "s": cifrado},
    )


async def usar_paso_totp(sesion: AsyncSession, cuenta_id: UUID, paso: int, ahora: datetime) -> None:
    await sesion.execute(
        text(
            "UPDATE personal SET totp_ultimo_paso = :paso, "
            "totp_confirmado_en = COALESCE(totp_confirmado_en, :ahora) WHERE cuenta_id = :id"
        ),
        {"id": cuenta_id, "paso": paso, "ahora": ahora},
    )


async def cambiar_contrasena(sesion: AsyncSession, cuenta_id: UUID, nuevo_hash: str) -> None:
    await sesion.execute(
        text(
            "UPDATE personal SET contrasena_hash = :h, debe_cambiar_contrasena = false "
            "WHERE cuenta_id = :id"
        ),
        {"id": cuenta_id, "h": nuevo_hash},
    )


async def insertar_personal(
    sesion: AsyncSession,
    *,
    cuenta_id: UUID,
    correo: str,
    nombre: str,
    rol: str,
    sede_id: UUID | None,
    contrasena_hash: str,
    debe_cambiar_contrasena: bool,
    totp_secreto_cifrado: bytes | None,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO cuenta (id, tipo, correo, nombre, estado, creado_en) "
            "VALUES (:id, 'personal', :correo, :nombre, 'activa', :ahora)"
        ),
        {"id": cuenta_id, "correo": correo, "nombre": nombre, "ahora": ahora},
    )
    await sesion.execute(
        text(
            "INSERT INTO personal (cuenta_id, rol, sede_id, contrasena_hash, "
            "debe_cambiar_contrasena, totp_secreto_cifrado, totp_confirmado_en) "
            "VALUES (:id, :rol, :sede, :h, :debe, :secreto, :confirmado)"
        ),
        {
            "id": cuenta_id,
            "rol": rol,
            "sede": sede_id,
            "h": contrasena_hash,
            "debe": debe_cambiar_contrasena,
            "secreto": totp_secreto_cifrado,
            "confirmado": None if totp_secreto_cifrado is None else ahora,
        },
    )


async def listar_personal(
    sesion: AsyncSession, limite: int, despues_de: UUID | None
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS_PERSONAL} FROM cuenta c JOIN personal p ON p.cuenta_id = c.id "  # noqa: S608
            "WHERE c.tipo = 'personal' AND c.estado <> 'eliminada' "
            "AND (CAST(:despues AS uuid) IS NULL OR c.id > :despues) ORDER BY c.id LIMIT :limite"
        ),
        {"despues": despues_de, "limite": limite},
    )
    return list(filas)


async def actualizar_personal(
    sesion: AsyncSession, cuenta_id: UUID, rol: str, sede_id: UUID | None, activo: bool
) -> None:
    await sesion.execute(
        text(
            "UPDATE personal SET rol = :rol, sede_id = :sede, activo = :activo "
            "WHERE cuenta_id = :id"
        ),
        {"id": cuenta_id, "rol": rol, "sede": sede_id, "activo": activo},
    )


async def restablecer_mfa(sesion: AsyncSession, cuenta_id: UUID) -> None:
    await sesion.execute(
        text(
            "UPDATE personal SET totp_secreto_cifrado = NULL, totp_confirmado_en = NULL, "
            "totp_ultimo_paso = NULL WHERE cuenta_id = :id"
        ),
        {"id": cuenta_id},
    )


async def hash_de_sesion(sesion: AsyncSession, sesion_id: UUID) -> bytes | None:
    fila = (
        await sesion.execute(
            text("SELECT token_hash FROM sesion WHERE id = :id"), {"id": sesion_id}
        )
    ).one_or_none()
    return None if fila is None else bytes(fila.token_hash)


async def ids_por_correo(sesion: AsyncSession, correos: Sequence[str]) -> dict[str, UUID]:
    """Cuentas vivas (clientes y personal) por correo. Para la semilla de pruebas."""
    filas = await sesion.execute(
        text(
            "SELECT correo::text AS correo, id FROM cuenta WHERE estado <> 'eliminada' "
            "AND correo = ANY(CAST(:c AS citext[]))"
        ),
        {"c": list(correos)},
    )
    return {f.correo: f.id for f in filas}


# --- credencial_passkey (T-015) ----------------------------------------------------------


async def credenciales_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[bytes]:
    filas = await sesion.execute(
        text("SELECT credencial_id FROM credencial_passkey WHERE cuenta_id = :c"), {"c": cuenta_id}
    )
    return [bytes(f.credencial_id) for f in filas]


async def insertar_credencial(
    sesion: AsyncSession,
    *,
    credencial: UUID,
    cuenta_id: UUID,
    credencial_id: bytes,
    clave_publica: bytes,
    contador: int,
    nombre: str,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO credencial_passkey "
            "(id, cuenta_id, credencial_id, clave_publica, contador, nombre, creado_en) "
            "VALUES (:id, :cuenta, :cred, :clave, :contador, :nombre, :ahora)"
        ),
        {
            "id": credencial,
            "cuenta": cuenta_id,
            "cred": credencial_id,
            "clave": clave_publica,
            "contador": contador,
            "nombre": nombre,
            "ahora": ahora,
        },
    )


async def credencial_para_acceso(sesion: AsyncSession, credencial_id: bytes) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT p.id, p.cuenta_id, p.clave_publica, p.contador, c.estado, "
                "c.bloqueada_hasta, c.correo::text AS correo "
                "FROM credencial_passkey p JOIN cuenta c ON c.id = p.cuenta_id "
                "WHERE p.credencial_id = :cred AND c.tipo = 'cliente' AND c.estado <> 'eliminada'"
            ),
            {"cred": credencial_id},
        )
    ).one_or_none()


async def actualizar_contador(
    sesion: AsyncSession, credencial: UUID, anterior: int, nuevo: int, ahora: datetime
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE credencial_passkey SET contador = :nuevo, ultimo_uso_en = :ahora "
            "WHERE id = :id AND contador = :anterior"
        ),
        {"id": credencial, "nuevo": nuevo, "anterior": anterior, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def listar_credenciales(sesion: AsyncSession, cuenta_id: UUID) -> Sequence[Row[Any]]:
    return (
        await sesion.execute(
            text(
                "SELECT id, nombre, creado_en, ultimo_uso_en FROM credencial_passkey "
                "WHERE cuenta_id = :c ORDER BY creado_en, id"
            ),
            {"c": cuenta_id},
        )
    ).all()


async def borrar_credencial(sesion: AsyncSession, cuenta_id: UUID, credencial: UUID) -> bool:
    r = await sesion.execute(
        text("DELETE FROM credencial_passkey WHERE id = :id AND cuenta_id = :c"),
        {"id": credencial, "c": cuenta_id},
    )
    return bool(getattr(r, "rowcount", 0))


async def cliente_por_correo(sesion: AsyncSession, correo: str) -> UUID | None:
    valor = (
        await sesion.execute(
            text(
                "SELECT id FROM cuenta WHERE tipo = 'cliente' AND estado <> 'eliminada' "
                "AND correo = CAST(:c AS citext)"
            ),
            {"c": correo},
        )
    ).scalar_one_or_none()
    return None if valor is None else UUID(str(valor))


async def correo_activo(sesion: AsyncSession, cuenta_id: UUID) -> str | None:
    valor = (
        await sesion.execute(
            text("SELECT correo FROM cuenta WHERE id = :id AND estado = 'activa'"),
            {"id": cuenta_id},
        )
    ).scalar_one_or_none()
    return None if valor is None else str(valor)


async def personal_activo_con_rol(
    sesion: AsyncSession, rol: str, sede_id: UUID | None = None
) -> list[UUID]:
    filas = await sesion.execute(
        text(
            "SELECT p.cuenta_id FROM personal p JOIN cuenta c ON c.id = p.cuenta_id "
            "WHERE p.rol = :rol AND p.activo AND c.estado = 'activa' "
            "AND (CAST(:sede AS uuid) IS NULL OR p.sede_id = :sede) ORDER BY p.cuenta_id"
        ),
        {"rol": rol, "sede": sede_id},
    )
    return list(filas.scalars())


# --- derechos del titular (T-048, E10 §7.2) ----------------------------------------------


_CUENTA_TITULAR = (
    "SELECT id, tipo, correo::text AS correo, nombre, dni_cifrado, telefono_cifrado, estado, "
    "declaro_mayor_edad_en, creado_en, ultimo_acceso_en FROM cuenta WHERE id = :id"
)
_CUENTA_TITULAR_BLOQUEADA = _CUENTA_TITULAR + " FOR UPDATE"


async def cuenta_del_titular(
    sesion: AsyncSession, cuenta_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    """La fila completa de ``cuenta`` (con lo cifrado aun cifrado). ``bloquear``: ``FOR UPDATE``,
    que ademas espera a quien este insertando algo que la referencia (``FOR KEY SHARE``)."""
    return (
        await sesion.execute(
            text(_CUENTA_TITULAR_BLOQUEADA if bloquear else _CUENTA_TITULAR),
            {"id": cuenta_id},
        )
    ).one_or_none()


async def historial_consentimientos(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT tipo, version, otorgado, registrado_en FROM consentimiento "
            "WHERE cuenta_id = :c ORDER BY registrado_en, id"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


async def sesiones_de(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    """Todas las sesiones de la cuenta, tambien las cerradas o vencidas. Sin ``token_hash``."""
    filas = await sesion.execute(
        text(
            "SELECT id, metodo, dispositivo, creado_en, ultimo_uso_en, vence_en, revocada_en "
            "FROM sesion WHERE cuenta_id = :c ORDER BY creado_en, id"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


async def anonimizar_cuenta(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> bool:
    """``activa → eliminada`` (E10 §7.2). Falso si la cuenta ya no estaba activa."""
    r = await sesion.execute(
        text(
            "UPDATE cuenta SET correo = NULL, nombre = NULL, dni_cifrado = NULL, "
            "dni_indice = NULL, telefono_cifrado = NULL, estado = 'eliminada', "
            "eliminada_en = :ahora WHERE id = :id AND estado = 'activa' RETURNING id"
        ),
        {"id": cuenta_id, "ahora": ahora},
    )
    return r.scalar_one_or_none() is not None


async def borrar_sesiones_de(sesion: AsyncSession, cuenta_id: UUID) -> list[bytes]:
    """Borra todas las sesiones de la cuenta y devuelve sus ``token_hash`` (para la cache)."""
    filas = await sesion.execute(
        text("DELETE FROM sesion WHERE cuenta_id = :c RETURNING token_hash"), {"c": cuenta_id}
    )
    return [bytes(f.token_hash) for f in filas]


async def borrar_credenciales_de(sesion: AsyncSession, cuenta_id: UUID) -> int:
    r = await sesion.execute(
        text("DELETE FROM credencial_passkey WHERE cuenta_id = :c"), {"c": cuenta_id}
    )
    return int(getattr(r, "rowcount", 0) or 0)


async def borrar_codigos_de(sesion: AsyncSession, correo: str) -> int:
    r = await sesion.execute(
        text("DELETE FROM codigo_acceso WHERE correo = CAST(:c AS citext)"), {"c": correo}
    )
    return int(getattr(r, "rowcount", 0) or 0)
