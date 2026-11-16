"""Partes de la fila sin Redis: traduccion de respuestas, argumentos, ambitos y el 503."""

import json
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kuntur.fila import servicio
from kuntur.fila.servicio import GENERAL, Configuracion
from kuntur.plataforma import errores

AHORA = datetime(2026, 11, 17, 15, 0, tzinfo=UTC)
CFG = Configuracion(ritmo_general_por_min=500, max_activos=2000, pase_ms=600_000, sondeo_seg=6)
ESTADO = [b"estado", b"abierta", b"admitidos_hasta", b"12", b"ritmo_por_min", b"500",
          b"fichas", b"3.5", b"abre_en_ms", b"0"]  # fmt: skip


def test_turno_admitido_trae_ordinal_vencimiento_y_estado_de_la_fila() -> None:
    vence = int(AHORA.timestamp() * 1000) + 600_000
    t = servicio.turno(GENERAL, [b"ADMITIDO", b"12", str(vence).encode(), ESTADO], CFG, AHORA)
    assert t["estado_turno"] == "admitido"
    assert t["ordinal"] == 12
    assert t["pase_vence_en"] == "2026-11-17T10:10:00-05:00"
    assert t["fila"] == {
        "ambito": GENERAL,
        "estado": "abierta",
        "en_pausa": False,
        "abre_en": None,
        "admitidos_hasta": 12,
        "ritmo_por_min": 500,
        "sondeo_seg": 6,
        "generado_en": "2026-11-17T10:00:00-05:00",
    }


def test_turno_antes_de_apertura_no_tiene_ordinal() -> None:
    abre = int(AHORA.timestamp() * 1000) + 3_600_000
    estado = [b"estado", b"programada", b"abre_en_ms", str(abre).encode()]
    t = servicio.turno("preventa-x", [b"ANTES_DE_APERTURA", b"", b"", estado], CFG, AHORA)
    assert t["estado_turno"] == "antes_de_apertura"
    assert t["ordinal"] is None and t["pase_vence_en"] is None
    assert t["fila"]["abre_en"] == "2026-11-17T11:00:00-05:00"
    assert t["fila"]["admitidos_hasta"] == 0


def test_argumentos_general_usa_el_ritmo_del_parametro() -> None:
    args = servicio._argumentos(GENERAL, CFG, AHORA, 99, "c")
    assert args == [str(int(AHORA.timestamp() * 1000)), "1", "500", "2000", "600000", "c"]
    otro = servicio._argumentos("preventa-x", CFG, AHORA, 99, "1")
    assert otro[1:3] == ["0", "99"]


def test_claves_ponen_primero_las_propias_y_despues_los_activos_de_los_demas() -> None:
    claves = servicio._claves(GENERAL, [GENERAL, "preventa-a"])
    assert claves[:6] == [f"kc:fila:general:{p}" for p in
                          ("estado", "seq", "previa", "espera", "turnos", "activos")]  # fmt: skip
    assert claves[6:] == ["kc:fila:preventa-a:activos"]


async def test_solo_general_existe_hasta_las_preventas() -> None:
    assert await servicio.existe_ambito(None, GENERAL)  # type: ignore[arg-type]
    assert not await servicio.existe_ambito(None, f"preventa-{uuid.uuid4()}")  # type: ignore[arg-type]
    assert not await servicio.existe_ambito(None, "cualquiera")  # type: ignore[arg-type]


def test_servicio_no_disponible_es_503_con_retry_after() -> None:
    app = FastAPI()
    errores.instalar(app)

    @app.get("/x")
    async def x() -> None:
        raise errores.ServicioNoDisponible(5, "La fila no responde.")

    r = TestClient(app).get("/x")
    assert r.status_code == 503
    assert r.headers["retry-after"] == "5"
    assert r.headers["content-type"].startswith("application/problem+json")
    cuerpo = json.loads(r.text)
    assert cuerpo["status"] == 503
    assert cuerpo["codigo"] == "ERROR_INTERNO"  # E02 §11 no tiene otro (duda 193)
