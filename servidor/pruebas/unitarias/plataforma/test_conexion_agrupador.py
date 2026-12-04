"""Conexion a Neon (T-055, E11 §3, AV-15): agrupador, TLS y punto de acceso directo."""

import ssl

from sqlalchemy.engine import make_url

from kuntur.plataforma.bd import argumentos_de_motor, es_agrupador, url_directa

NEON = (
    "postgresql+asyncpg://kuntur_app:clave@ep-frio-123456-pooler.c-2.us-east-1.aws.neon.tech"
    "/kuntur?sslmode=require&channel_binding=require"
)
LOCAL = "postgresql+asyncpg://kuntur_app:clave@db:5432/kuntur"


def test_con_agrupador_se_desactiva_la_cache_de_sentencias() -> None:
    url, args = argumentos_de_motor(NEON)
    assert es_agrupador(url)
    assert args["statement_cache_size"] == 0
    assert url.query["prepared_statement_cache_size"] == "0"
    # Un nombre unico por sentencia: PgBouncer en modo transaccion reparte conexiones distintas.
    assert args["prepared_statement_name_func"]() != args["prepared_statement_name_func"]()


def test_los_parametros_de_libpq_se_quitan_y_el_tls_verifica() -> None:
    url, args = argumentos_de_motor(NEON)
    assert "sslmode" not in url.query
    assert "channel_binding" not in url.query
    contexto = args["ssl"]
    assert isinstance(contexto, ssl.SSLContext)
    assert contexto.verify_mode == ssl.CERT_REQUIRED
    assert contexto.check_hostname


def test_en_local_no_cambia_nada() -> None:
    url, args = argumentos_de_motor(LOCAL)
    assert url == make_url(LOCAL)
    assert args == {}


def test_las_migraciones_van_por_el_punto_de_acceso_directo() -> None:
    directa = url_directa(make_url(NEON))
    assert directa.host == "ep-frio-123456.c-2.us-east-1.aws.neon.tech"
    assert not es_agrupador(directa)
    assert url_directa(make_url(LOCAL)).host == "db"
