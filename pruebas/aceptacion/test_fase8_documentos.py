"""Fase 8: criterios de tipo `Doc` y la evidencia de los de tipo `Manual` (V02 §8 a §10).

Solo se leen documentos y evidencias (`docs/`, `.github/workflows/`, `infra/observabilidad/`),
nunca código. Las rutas de las evidencias son las que fija el diseño; donde el diseño no fija
el nombre del archivo o su formato, la prueba acepta varias formas razonables y lo dice en su
mensaje (dudas 107 a 110). Cada prueba falla mientras su tarea (T-052 a T-060) no esté hecha.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import pytest

from kc.config import RAIZ_REPO

pytestmark = pytest.mark.fase8

EVID = RAIZ_REPO / "docs" / "evidencias"
FLUJOS = RAIZ_REPO / ".github" / "workflows"


def _plano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _textos(carpeta: Path, patrones: tuple[str, ...] = ("*.md", "*.txt", "*.json", "*.html", "*.sarif", "*.csv")) -> dict[Path, str]:
    if not carpeta.exists():
        return {}
    return {p: p.read_text(encoding="utf-8", errors="replace") for pat in patrones for p in carpeta.rglob(pat)}


def _carpeta(*partes: str) -> Path:
    c = EVID.joinpath(*partes)
    assert c.exists() and any(c.iterdir()), f"falta la evidencia en {c.relative_to(RAIZ_REPO)}"
    return c


def _porcentaje(texto: str, *etiquetas: str) -> float | None:
    """Primer porcentaje que sigue a una de las etiquetas (en la misma línea)."""
    for linea in _plano(texto).splitlines():
        if any(e in linea for e in etiquetas):
            m = re.search(r"(\d{1,3}(?:[.,]\d+)?)\s*%", linea)
            if m:
                return float(m.group(1).replace(",", "."))
    return None


# --- T-053: CA-RNF-REN-05-1 (planes de E06 §13) ------------------------------------------------
INDICES = {  # E06 §13: el índice que sirve a cada consulta
    "Q1": ("asiento_funcion",), "Q2": ("asiento_funcion",), "Q3": ("funcion_cartelera_idx",),
    "Q4": ("apartado_vence_idx",), "Q5": ("entrada",),
}


@pytest.mark.parametrize("q", list(INDICES))
def test_CA_RNF_REN_05_1_plan_con_indice_y_menos_de_50_ms(q: str) -> None:
    carpeta = _carpeta("planes")
    archivos = [p for p in carpeta.iterdir() if re.search(rf"(^|[^0-9a-z]){q.lower()}([^0-9]|$)", p.name.lower())]
    assert archivos, f"no hay un archivo de {q} en {carpeta.relative_to(RAIZ_REPO)} (se busca '{q}' en el nombre)"
    texto = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in archivos)
    assert "BUFFERS" in texto.upper() or "Buffers:" in texto, f"{q}: no es un EXPLAIN (ANALYZE, BUFFERS)"
    tiempos = [float(t) for t in re.findall(r"Execution Time:\s*([\d.]+)\s*ms", texto)]
    assert tiempos, f"{q}: el plan no trae 'Execution Time'"
    assert max(tiempos) < 50, f"{q}: {max(tiempos)} ms (meta < 50 ms)"
    assert re.search(r"Index (Only )?Scan|Bitmap Index Scan", texto), f"{q}: el plan no usa un indice"
    assert any(i in texto for i in INDICES[q]), f"{q}: el plan no nombra {INDICES[q]} (E06 §13)"
    assert re.search(r"carga", _plano(texto)) or "carga" in str(archivos[0]).lower(), \
        f"{q}: no consta que se midio con el escenario `carga` (duda 107)"


# --- T-053: informes de carga (V01 §4.6, §4.7) -----------------------------------------------------
def test_CA_RNF_REN_08_1_informe_de_estres() -> None:
    informe = EVID / "carga" / "estres.md"
    assert informe.exists(), "falta docs/evidencias/carga/estres.md (V01 §4.6)"
    t = _plano(informe.read_text(encoding="utf-8"))
    for parte in ("punto de quiebre", "margen", "primer componente", "docker stats"):
        assert parte in t, f"el informe de estres no tiene '{parte}' (V01 §4.6)"
    assert re.search(r"compras\s*/\s*min|compras por minuto", t) and re.search(r"peticiones\s*/\s*s|peticiones por segundo", t), \
        "falta la capacidad maxima sostenida en compras/min y peticiones/s"


def test_V01_4_7_informe_antes_y_despues() -> None:
    informe = EVID / "carga" / "antes-y-despues.md"
    assert informe.exists(), "falta docs/evidencias/carga/antes-y-despues.md (V01 §4.7)"
    t = _plano(informe.read_text(encoding="utf-8"))
    for parte in ("p50", "p95", "p99", "errores", "cpu", "antes", "despues"):
        assert parte in t, f"el informe antes y despues no tiene '{parte}'"
    corridas = [p.name for p in (EVID / "carga").iterdir() if p.is_dir() and "despues" in p.name]
    assert corridas, "no hay una carpeta <fecha>-…-despues con la corrida (V01 §12)"


@pytest.mark.parametrize("prueba", ["carga-sostenida", "llegada-masiva", "mismo-asiento", "caida", "estres"])
def test_V01_12_cada_prueba_de_la_seccion_4_deja_su_carpeta(prueba: str) -> None:
    """V01 §12: `docs/evidencias/carga/<fecha>-<prueba>/` con configuración, commit, resumen,
    gráficas e invariantes y cuadre. El sufijo de cada prueba no está fijado (duda 107)."""
    carpetas = [p for p in (EVID / "carga").iterdir() if p.is_dir() and prueba in p.name] if (EVID / "carga").exists() else []
    assert carpetas, f"no hay docs/evidencias/carga/<fecha>-{prueba}…/"
    ultima = sorted(carpetas)[-1]
    nombres = " ".join(p.name.lower() for p in ultima.rglob("*"))
    for parte in ("configuracion", "resumen"):
        assert parte in nombres, f"{ultima.name}: falta '{parte}'"
    texto = _plano(" ".join(_textos(ultima).values()))
    assert "invariantes" in texto and "cuadre" in texto, f"{ultima.name}: falta el resultado de invariantes y cuadre"


# --- T-054: CA-RNF-SEG-01-1, 02-1, 07-1 -------------------------------------------------------------
def test_CA_RNF_SEG_01_1_cada_amenaza_tiene_control_y_prueba() -> None:
    """A05: cada amenaza (fila `AM-xx`) tiene algo en "Controles" y en "Prueba". Una prueba que
    solo dice "Riesgo residual" no es una prueba (riesgo aceptado, duda 108)."""
    a05 = next((RAIZ_REPO / "docs" / "diseno" / "aprendizaje").glob("A05*.md"), None)
    assert a05 is not None, "falta A05 (modelo de amenazas STRIDE)"
    t = a05.read_text(encoding="utf-8")
    for parte in ("compra", "qr", "admin"):
        assert parte in _plano(t), f"A05 no cubre '{parte}' (V02 §9)"
    encabezado: list[str] = []
    malas, total = [], 0
    for linea in t.splitlines():
        if not linea.startswith("|"):
            continue
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if "Prueba" in celdas and "Controles" in celdas:
            encabezado = celdas
            continue
        if not encabezado or not re.match(r"AM-\d+", celdas[0]) or len(celdas) != len(encabezado):
            continue
        total += 1
        control = celdas[encabezado.index("Controles")]
        prueba = celdas[encabezado.index("Prueba")]
        solo_residual = re.fullmatch(r"riesgo residual[^;,]*", _plano(prueba).strip()) is not None
        if _plano(control) in ("", "—", "-") or _plano(prueba) in ("", "—", "-", "pendiente", "no") or solo_residual:
            malas.append(f"{celdas[0]}: control={control[:40]!r} prueba={prueba[:40]!r}")
    assert total >= 20, f"A05 tiene {total} amenazas con control y prueba en tabla"
    assert not malas, "amenazas sin control o sin prueba:\n" + "\n".join(malas)


def test_CA_RNF_SEG_02_1_lista_ASVS_nivel_2_con_estado() -> None:
    textos = _textos(_carpeta("seguridad"))
    asvs = {p: t for p, t in textos.items() if "asvs" in p.name.lower()}
    assert asvs, "no hay una lista ASVS en docs/evidencias/seguridad/ (se busca 'asvs' en el nombre)"
    t = "\n".join(asvs.values())
    requisitos = re.findall(r"\bV(?:1[0-4]|[1-9])\.\d+\.\d+\b", t)
    assert len(set(requisitos)) >= 50, f"la lista ASVS tiene {len(set(requisitos))} requisitos (se esperan los de nivel 2)"
    for capitulo in ("V2", "V3", "V4", "V5", "V7", "V9", "V13", "V14"):
        assert re.search(rf"\b{capitulo}\.\d+\.\d+", t), f"la lista ASVS no tiene el capitulo {capitulo} (E10 §12)"
    estados = re.findall(r"(cumple|no cumple|no aplica|parcial|pendiente|✓|✗)", _plano(t))
    assert len(estados) >= len(set(requisitos)) * 0.9, "no todos los requisitos tienen su estado"


def test_CA_RNF_SEG_02_1_DAST_sin_hallazgos_altos() -> None:
    textos = _textos(_carpeta("seguridad"))
    zap = {p: t for p, t in textos.items() if re.search(r"zap|dast", p.name.lower())}
    assert zap, "no hay informe DAST (ZAP) en docs/evidencias/seguridad/"
    for p, t in zap.items():
        if p.suffix == ".json":
            datos = json.loads(t)
            alertas = [a for s in datos.get("site", []) for a in s.get("alerts", [])]
            altos = [a.get("name") for a in alertas if str(a.get("riskcode")) in ("3", "4")]
            assert not altos, f"{p.name}: hallazgos altos {altos}"
        else:
            m = re.search(r"high[^0-9\n]{0,40}(\d+)|alto[s]?[^0-9\n]{0,40}(\d+)", _plano(t))
            assert m is None or int(m.group(1) or m.group(2)) == 0, f"{p.name}: {m.group(0) if m else ''}"


def test_CA_RNF_SEG_07_1_flujo_de_seguridad_con_sus_cinco_analisis_e_informes() -> None:
    flujo = FLUJOS / "seguridad.yml"
    assert flujo.exists(), "falta .github/workflows/seguridad.yml (E11 §5.2)"
    t = _plano(flujo.read_text(encoding="utf-8"))
    for herramienta in ("gitleaks", "semgrep", "bandit", "pip-audit", "pnpm audit", "trivy", "zap"):
        assert herramienta in t, f"seguridad.yml no ejecuta {herramienta}"
    assert "schedule" in t or "cron" in t, "seguridad.yml no corre una vez por semana"
    nombres = " ".join(p.name.lower() for p in _carpeta("seguridad").rglob("*"))
    for informe in (("gitleaks",), ("semgrep", "bandit", "sast"), ("pip-audit", "pnpm", "sca"), ("trivy",), ("zap", "dast")):
        assert any(i in nombres for i in informe), f"falta el informe de {informe[0]} en docs/evidencias/seguridad/"


# --- T-056: CA-RNF-FIA-04-1 ------------------------------------------------------------------------
def test_CA_RNF_FIA_04_1_simulacro_documentado_con_tiempos() -> None:
    textos = _textos(_carpeta("respaldo"))
    t = _plano("\n".join(textos.values()))
    for parte in ("restaurar", "invariantes"):
        assert parte in t, f"el simulacro no menciona '{parte}' (E11 §7)"
    total = re.search(r"tiempo total[^0-9\n]{0,30}(\d+(?:[.,]\d+)?)\s*min", t)
    assert total, "el simulacro no registra 'Tiempo total: N min' (E11 §7 paso 5; duda 109)"
    assert float(total.group(1).replace(",", ".")) < 60, f"recuperacion en {total.group(1)} min (meta < 60)"
    perdida = re.search(r"perdida[^0-9\n]{0,40}(\d+(?:[.,]\d+)?)\s*min", t)
    assert perdida, "el simulacro no registra la perdida de datos en minutos"
    assert float(perdida.group(1).replace(",", ".")) <= 15, f"perdida de {perdida.group(1)} min (meta <= 15)"


# --- T-057: CA-RNF-USA-02-1 ------------------------------------------------------------------------
def test_CA_RNF_USA_02_1_prueba_con_5_usuarios_y_SUS_de_70() -> None:
    """E12 §10: `docs/evidencias/usabilidad/sus.md`, una fila por participante con su puntaje.
    Si la fila trae las 10 respuestas, el puntaje se recalcula con la fórmula de E12 §10."""
    informe = EVID / "usabilidad" / "sus.md"
    assert informe.exists(), "falta docs/evidencias/usabilidad/sus.md (E12 §10)"
    puntajes: list[float] = []
    for fila in informe.read_text(encoding="utf-8").splitlines():
        celdas = [c.strip() for c in fila.strip().strip("|").split("|")] if fila.startswith("|") else []
        numeros = [c for c in celdas if re.fullmatch(r"\d+(?:[.,]\d+)?", c)]
        if len(numeros) >= 10 and all(re.fullmatch(r"[1-5]", n) for n in numeros[:10]):
            r = [int(n) for n in numeros[:10]]
            puntajes.append((sum(r[0::2]) - 5 + 25 - sum(r[1::2])) * 2.5)
        elif numeros and re.search(r"p\d|participante|usuario", _plano(fila)):
            puntajes.append(float(numeros[-1].replace(",", ".")))
    assert len(puntajes) >= 5, f"sus.md tiene {len(puntajes)} participantes (minimo 5)"
    assert all(0 <= p <= 100 for p in puntajes), puntajes
    promedio = sum(puntajes) / len(puntajes)
    assert promedio >= 70, f"SUS promedio {promedio:.1f} (meta >= 70)"


def test_E12_5_recorrido_manual_con_teclado_y_lector_de_pantalla() -> None:
    """E12 §5: el recorrido manual (TalkBack o VoiceOver) se documenta en `docs/evidencias/accesibilidad/`."""
    t = _plano("\n".join(_textos(_carpeta("accesibilidad")).values()))
    assert "teclado" in t, "falta el recorrido con teclado"
    assert re.search(r"talkback|voiceover|nvda|orca|lector de pantalla", t), "falta el recorrido con lector de pantalla"


# --- T-058: CA-RNF-MAN-03-1 ------------------------------------------------------------------------
def test_CA_RNF_MAN_03_1_mutacion_de_precios_con_puntaje_de_80() -> None:
    """V01 §7: informe de `mutmut` en `docs/evidencias/mutacion/`. El formato no está fijado
    (duda 110): se acepta un "puntaje: NN %" o los conteos de mutantes muertos y sobrevivientes."""
    t = _plano("\n".join(_textos(_carpeta("mutacion")).values()))
    assert "precios/dominio.py" in t or "precios.dominio" in t, "el informe no dice que mutó precios/dominio.py"
    puntaje = _porcentaje(t, "puntaje", "mutation score", "score")
    if puntaje is None:
        muertos = re.search(r"(muertos|killed)[^0-9\n]{0,20}(\d+)", t)
        vivos = re.search(r"(sobrevivientes|survived)[^0-9\n]{0,20}(\d+)", t)
        assert muertos and vivos, "no se encuentra el puntaje ni los conteos de mutantes"
        m, v = int(muertos.group(2)), int(vivos.group(2))
        puntaje = 100 * m / (m + v)
    assert puntaje >= 80, f"puntaje de mutacion {puntaje:.1f} % (meta >= 80)"
    if puntaje < 100:
        assert re.search(r"justific|sobreviv|survived", t), "hay mutantes vivos y el informe no los justifica (V01 §7)"


# --- T-060: CA-RNF-MAN-01-1, 02-1, 04-1 ------------------------------------------------------------
@pytest.mark.parametrize("modulo", ["compras", "pagos", "inventario", "precios"])
def test_CA_RNF_MAN_01_1_cobertura_de_70_por_modulo(modulo: str) -> None:
    """Informe de cobertura (unitarias + integración). La carpeta no está fijada: se busca en
    `docs/evidencias/cobertura/` (duda 110)."""
    t = "\n".join(_textos(_carpeta("cobertura"), ("*.md", "*.txt", "*.json", "*.xml", "*.html")).values())
    lineas = [l for l in t.splitlines() if re.search(rf"\b{modulo}\b", l)]
    assert lineas, f"el informe de cobertura no tiene el modulo {modulo}"
    porcentajes = [float(x.replace(",", ".")) for l in lineas for x in re.findall(r"(\d{1,3}(?:[.,]\d+)?)\s*%", l)]
    assert porcentajes, f"{modulo}: sin porcentaje en {lineas[:3]}"
    assert min(porcentajes) >= 70, f"{modulo}: cobertura {min(porcentajes)} % (meta >= 70 en lineas y ramas)"


def test_CA_RNF_MAN_01_1_la_integracion_continua_falla_bajo_70() -> None:
    t = (FLUJOS / "ci.yml").read_text(encoding="utf-8")
    # Vale un `--cov-fail-under=70` o un paso propio que compruebe los cuatro modulos.
    paso = re.search(r"fail[-_]under[ =]*70|cobertura[^\n]*70\s*%[^\n]*", t, re.IGNORECASE)
    assert paso, "ci.yml no hace fallar la cobertura por debajo de 70 % (E11 §5.1)"
    for modulo in ("compras", "pagos", "inventario", "precios"):
        assert modulo in t, f"ci.yml no mide la cobertura de {modulo} por separado"


def test_CA_RNF_MAN_02_1_tres_niveles_en_la_integracion_continua() -> None:
    t = _plano((FLUJOS / "ci.yml").read_text(encoding="utf-8"))
    for trabajo, contenidos in (("unitarias", ("pruebas/unitarias", "probar-unitarias")),
                                ("integracion", ("pruebas/integracion", "probar-integracion")),
                                ("aceptacion", ("probar-e2e", "pruebas/e2e", "playwright"))):
        assert re.search(rf"^\s*{trabajo}\s*:", t, re.MULTILINE), f"ci.yml no tiene el trabajo '{trabajo}' (E11 §5.1)"
        assert any(c in t for c in contenidos), f"ci.yml no ejecuta {contenidos[0]}"
    assert "firefox" in t and "webkit" in t, "ci.yml no corre e2e en los tres motores en main (E11 §5.1)"


def test_CA_RNF_MAN_04_1_matriz_RNF_ISO_25010_con_metrica() -> None:
    g04 = next((RAIZ_REPO / "docs" / "diseno" / "gestion").glob("G04*.md"), None)
    assert g04 is not None, "falta G04"
    t = g04.read_text(encoding="utf-8")
    v02 = next((RAIZ_REPO / "docs" / "diseno" / "verificacion").glob("V02*.md")).read_text(encoding="utf-8")
    rnf = sorted(set(re.findall(r"RNF-[A-Z]{3}-\d{2}", v02)))
    faltan = [r for r in rnf if r not in t]
    assert not faltan, f"G04 no tiene en su matriz: {faltan}"
    for r in rnf:
        fila = next((l for l in t.splitlines() if r in l and l.startswith("|")), "")
        assert fila.count("|") >= 4, f"{r}: la fila de G04 no trae caracteristica y metrica: {fila[:120]}"


# --- T-052: CA-RNF-OPE-03-1 y evidencia de OPE-01-1, 01-2 (Manual) --------------------------------
def _tableros() -> dict[Path, str]:
    return _textos(RAIZ_REPO / "infra" / "observabilidad", ("*.json", "*.yml", "*.yaml"))


def test_CA_RNF_OPE_03_1_tablero_de_SLO_con_los_cuatro_objetivos() -> None:
    slo = {p: t for p, t in _tableros().items() if "slo" in _plano(t)}
    assert slo, "no hay un tablero de SLO en infra/observabilidad/ (E11 §6.3)"
    t = _plano("\n".join(slo.values()))
    for n in ("slo-1", "slo-2", "slo-3", "slo-4"):
        assert n in t or n.replace("-", "") in t or n.replace("-", " ") in t, f"el tablero no tiene {n.upper()} (E11 §6.4)"
    assert "presupuesto" in t or "error budget" in t or "budget" in t, "el tablero no muestra el presupuesto de errores"


def test_E11_6_5_alertas_definidas() -> None:
    t = "\n".join(_tableros().values())
    for alerta in ("ErroresAltos", "QuemaRapidaSLO1", "ComprasAtascadas", "OutboxRetrasado",
                   "PasarelaAbierta", "FirmasInvalidas", "WorkerDetenido"):
        assert alerta in t, f"falta la alerta {alerta} en infra/observabilidad/ (E11 §6.5)"


@pytest.mark.parametrize("criterio,claves", [
    ("CA-RNF-OPE-01-1", ("traza", "x-traza-id")),
    ("CA-RNF-OPE-01-2", ("erroresaltos",)),
])
def test_evidencia_manual_de_observabilidad(criterio: str, claves: tuple[str, ...]) -> None:
    """Criterios `Manual`: la persona sigue `pruebas/guiones/observabilidad.md` y deja la evidencia
    (capturas y notas) en `docs/evidencias/observabilidad/`."""
    t = _plano("\n".join(_textos(_carpeta("observabilidad")).values()))
    assert criterio.lower() in t, f"la evidencia no cita {criterio}"
    assert all(c in t for c in claves), f"{criterio}: la evidencia no menciona {claves}"


# --- T-055: evidencia de CA-RNF-OPE-02-1 y 02-2 (Manual) ---------------------------------------------
def test_E11_5_3_flujo_de_despliegue_con_prueba_de_humo() -> None:
    flujo = FLUJOS / "despliegue.yml"
    assert flujo.exists(), "falta .github/workflows/despliegue.yml (E11 §5.3)"
    t = _plano(flujo.read_text(encoding="utf-8"))
    assert "workflow_run" in t or "needs" in t, "el despliegue no espera a ci en verde"
    assert "playwright" in t or "humo" in t, "el despliegue no corre la prueba de humo"


@pytest.mark.parametrize("criterio", ["CA-RNF-OPE-02-1", "CA-RNF-OPE-02-2"])
def test_evidencia_manual_de_despliegue(criterio: str) -> None:
    t = _plano("\n".join(_textos(_carpeta("despliegue")).values()))
    assert criterio.lower() in t, f"docs/evidencias/despliegue/ no registra {criterio} (pruebas/guiones/despliegue.md)"
