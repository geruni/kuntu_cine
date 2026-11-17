"""``kuntur_lectura`` (V03 §1; migracion 0021): lee todo y no puede escribir nada."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine


async def test_kuntur_lectura_solo_lee(url_bd: str) -> None:
    motor = create_async_engine(url_bd)
    try:
        async with motor.connect() as c:
            fila = (
                await c.execute(
                    text(
                        "SELECT has_table_privilege('kuntur_lectura', 'parametro', 'SELECT'), "
                        "has_table_privilege('kuntur_lectura', 'auditoria', 'SELECT'), "
                        "has_table_privilege('kuntur_lectura', 'compra', 'INSERT'), "
                        "has_table_privilege('kuntur_lectura', 'compra', 'UPDATE'), "
                        "has_table_privilege('kuntur_lectura', 'compra', 'DELETE'), "
                        "has_table_privilege('kuntur_lectura', 'compra', 'TRUNCATE'), "
                        "has_table_privilege('kuntur_lectura', 'alembic_version', 'SELECT')"
                    )
                )
            ).one()
            assert tuple(fila) == (True, True, False, False, False, False, False)
            ajustes = (
                (
                    await c.execute(
                        text(
                            "SELECT unnest(setconfig) FROM pg_db_role_setting s "
                            "JOIN pg_roles r ON r.oid = s.setrole "
                            "WHERE r.rolname = 'kuntur_lectura'"
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert "default_transaction_read_only=on" in ajustes
            # Una tabla nueva de kuntur_migraciones tambien se puede leer (privilegios por omision).
            nuevas = (
                await c.execute(
                    text(
                        "SELECT count(*) FROM pg_class c "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'public' AND c.relkind = 'r' "
                        "AND c.relname <> 'alembic_version' "
                        # Solo las de las migraciones: otras pruebas crean tablas de paso como
                        # superusuario (t002), a las que no alcanzan los privilegios por omision.
                        "AND pg_get_userbyid(c.relowner) = 'kuntur_migraciones' "
                        "AND NOT has_table_privilege('kuntur_lectura', c.oid, 'SELECT')"
                    )
                )
            ).scalar_one()
            assert nuevas == 0
            await c.execute(text("SET ROLE kuntur_lectura"))
            assert (await c.execute(text("SELECT count(*) >= 0 FROM parametro"))).scalar_one()
            with pytest.raises(DBAPIError):
                await c.execute(text("DELETE FROM sesion"))
    finally:
        await motor.dispose()
