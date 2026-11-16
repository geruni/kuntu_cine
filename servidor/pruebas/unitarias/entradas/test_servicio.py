"""Piezas puras de ``entradas.servicio``: la carga desde las filas, RN-31, el orden y el kid."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from kuntur.entradas import servicio

AHORA = datetime(2026, 11, 19, 15, 0, tzinfo=UTC)


def _entrada(**c: object) -> SimpleNamespace:
    base = {
        "id": uuid4(),
        "funcion_id": uuid4(),
        "asiento_etiqueta": "F-12",
        "es_cortesia": False,
        "requiere_documento": True,
        "emitida_en": AHORA,
        "estado": "vigente",
        "tipo_entrada": "adulto",
    }
    return SimpleNamespace(**{**base, **c})


def _funcion(**c: object) -> SimpleNamespace:
    base = {
        "sede_codigo": "LOL",
        "sala_numero": 3,
        "clasificacion": "M18",
        "inicia_en": AHORA + timedelta(hours=4),
        "termina_en": AHORA + timedelta(hours=6),
        "estado": "en_venta",
    }
    return SimpleNamespace(**{**base, **c})


def test_carga_de_las_filas() -> None:
    e, f = _entrada(), _funcion()
    c = servicio.carga_de(e, f, SimpleNamespace(abreviatura="NI"))
    assert (c.e, c.f, c.s, c.l, c.a, c.t, c.d) == (e.id, e.funcion_id, "LOL", 3, "F-12", "NI", 3)
    assert c.i == int((AHORA + timedelta(hours=4)).timestamp())
    assert c.m == int(AHORA.timestamp())


def test_cortesia_lleva_co() -> None:
    c = servicio.carga_de(
        _entrada(es_cortesia=True, requiere_documento=False),
        _funcion(clasificacion="APT"),
        SimpleNamespace(abreviatura="AD"),
    )
    assert (c.t, c.d) == ("CO", 0)


def test_revendible_rn_31() -> None:
    adulto, nino = SimpleNamespace(revendible=True), SimpleNamespace(revendible=False)
    assert servicio.revendible(_entrada(), _funcion(), adulto, AHORA)
    assert not servicio.revendible(_entrada(), _funcion(), nino, AHORA)
    assert not servicio.revendible(_entrada(es_cortesia=True), _funcion(), adulto, AHORA)
    assert not servicio.revendible(_entrada(estado="en_reventa"), _funcion(), adulto, AHORA)
    iniciada = _funcion(inicia_en=AHORA - timedelta(minutes=1))
    assert not servicio.revendible(_entrada(), iniciada, adulto, AHORA)
    assert not servicio.revendible(_entrada(), _funcion(estado="cancelada"), adulto, AHORA)
    # E09 §11.1 "su tipo es revendible (adulto)": un tipo marcado revendible que no es adulto no
    # alcanza (la entrada nueva del comprador siempre es adulto, §11.2).
    otro = SimpleNamespace(revendible=True)
    assert not servicio.revendible(_entrada(tipo_entrada="estudiante"), _funcion(), otro, AHORA)


def test_orden_por_omision_no_terminadas_primero() -> None:
    proxima = _funcion(inicia_en=AHORA + timedelta(hours=1), termina_en=AHORA + timedelta(hours=3))
    lejana = _funcion(
        inicia_en=AHORA + timedelta(days=2), termina_en=AHORA + timedelta(days=2, hours=2)
    )
    en_curso = _funcion(inicia_en=AHORA - timedelta(hours=1), termina_en=AHORA + timedelta(hours=1))
    vieja = _funcion(
        inicia_en=AHORA - timedelta(days=5),
        termina_en=AHORA - timedelta(days=5) + timedelta(hours=2),
    )
    reciente = _funcion(inicia_en=AHORA - timedelta(days=1), termina_en=AHORA - timedelta(hours=20))
    nombres = [(vieja, "V"), (lejana, "L"), (reciente, "R"), (proxima, "P"), (en_curso, "C")]
    pares = [(f, _entrada(asiento_etiqueta=n)) for f, n in nombres]
    orden = [e.asiento_etiqueta for e in servicio._orden_por_omision(pares, AHORA)]
    assert orden == ["C", "P", "L", "R", "V"]


def test_siguiente_kid() -> None:
    assert servicio._siguiente_kid([]) == "k1"
    assert servicio._siguiente_kid(["k1", "k2", "otro"]) == "k3"
    assert servicio._siguiente_kid(["k10", "k9"]) == "k11"
