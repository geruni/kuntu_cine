"""El umbral de `make seguridad` (E11 §5.2, T-054): decide si el flujo `seguridad.yml` falla."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[4]


def _modulo() -> ModuleType:
    ruta = RAIZ / "guiones" / "umbral_seguridad.py"
    spec = importlib.util.spec_from_file_location("umbral_seguridad", ruta)
    assert spec is not None and spec.loader is not None
    m = importlib.util.module_from_spec(spec)
    # dataclass busca el modulo en sys.modules al crear las clases.
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


umbral = _modulo()


def _informes(carpeta: Path, **extra: Any) -> None:
    """Informes vacios de todas las herramientas; `extra` pisa los que la prueba necesita."""
    vacios: dict[str, Any] = {
        "gitleaks.json": [],
        "semgrep.json": {"results": []},
        "bandit.json": {"results": []},
        "pnpm-audit.json": {"advisories": {}},
        "zap.json": {"site": []},
        "pip-audit-servidor.json": {"dependencies": []},
        "trivy-servidor.json": {"Results": []},
    }
    for nombre, datos in {
        **vacios,
        **{k.replace("_", "-") + ".json": v for k, v in extra.items()},
    }.items():
        (carpeta / nombre).write_text(json.dumps(datos), encoding="utf-8")


def _sql_semgrep(ruta: str, linea: int) -> dict[str, Any]:
    return {
        "results": [
            {
                "check_id": "python.sqlalchemy.security.audit.avoid-sqlalchemy-text",
                "path": ruta,
                "start": {"line": linea},
                "end": {"line": linea},
                "extra": {"severity": "ERROR", "lines": "requires login", "message": "sql"},
            }
        ]
    }


def _excepcion(carpeta: Path, texto: str) -> None:
    (carpeta / "excepciones.toml").write_text(texto, encoding="utf-8")


def test_sin_hallazgos_pasa_y_escribe_el_resumen(tmp_path: Path) -> None:
    _informes(tmp_path)
    assert umbral.main(tmp_path) == 0
    assert "abiertos altos o criticos: **0**" in (tmp_path / "resumen.md").read_text(
        encoding="utf-8"
    )


def test_un_alto_sin_excepcion_falla(tmp_path: Path) -> None:
    _informes(
        tmp_path,
        trivy_servidor={
            "Results": [
                {
                    "Vulnerabilities": [
                        {"VulnerabilityID": "CVE-1", "Severity": "HIGH", "PkgName": "zlib1g"}
                    ]
                }
            ]
        },
    )
    assert umbral.main(tmp_path) == 1
    assert "**ABIERTO**" in (tmp_path / "resumen.md").read_text(encoding="utf-8")


def test_un_medio_abierto_no_falla_pero_queda_en_el_resumen(tmp_path: Path) -> None:
    """E11 §5.2 corta con alto o critico; lo demas se ve en el resumen para clasificarlo."""
    _informes(
        tmp_path,
        pnpm_audit={
            "advisories": {
                "1": {
                    "id": 1,
                    "github_advisory_id": "GHSA-x",
                    "severity": "moderate",
                    "module_name": "glob",
                    "title": "t",
                    "findings": [{"version": "11.1.0"}],
                }
            }
        },
    )
    assert umbral.main(tmp_path) == 0
    assert "GHSA-x" in (tmp_path / "resumen.md").read_text(encoding="utf-8")


def test_un_critico_de_pnpm_falla(tmp_path: Path) -> None:
    _informes(
        tmp_path,
        pnpm_audit={
            "advisories": {
                "1": {
                    "id": 1,
                    "severity": "critical",
                    "module_name": "cross-spawn",
                    "title": "t",
                    "findings": [],
                }
            }
        },
    )
    assert umbral.main(tmp_path) == 1


def test_falta_un_informe_falla(tmp_path: Path) -> None:
    """Si un trabajo del flujo no llego a dejar su informe, no se puede dar por limpio."""
    _informes(tmp_path)
    (tmp_path / "zap.json").unlink()
    assert umbral.main(tmp_path) == 1


def test_la_excepcion_cubre_solo_la_linea_de_su_fragmento(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Una excepcion no silencia la regla: otro SQL del mismo archivo sigue abierto."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "repo.py").write_text(
        'text(f"SELECT {_COLUMNAS} FROM t")\ntext(f"SELECT {campo} FROM t")\n', encoding="utf-8"
    )
    _excepcion(
        tmp_path,
        '[[excepcion]]\nherramienta = "semgrep"\nregla = "avoid-sqlalchemy-text"\n'
        'archivo = "repo.py"\nfragmento = "{_COLUMNAS}"\ntipo = "falso positivo"\n'
        'razon = "constante del modulo"\n',
    )
    _informes(tmp_path, semgrep=_sql_semgrep("repo.py", 1))
    assert umbral.main(tmp_path) == 0
    _informes(tmp_path, semgrep=_sql_semgrep("repo.py", 2))
    assert umbral.main(tmp_path) == 1


def test_una_excepcion_cubre_a_bandit_aunque_ponga_punto_y_barra(tmp_path: Path) -> None:
    _excepcion(
        tmp_path,
        '[[excepcion]]\nherramientas = ["bandit"]\nreglas = ["B101"]\n'
        'archivo = "kuntur/x.py"\nfragmento = "assert fila"\ntipo = "falso positivo"\n'
        'razon = "estrecha el tipo"\n',
    )
    _informes(
        tmp_path,
        bandit={
            "results": [
                {
                    "test_id": "B101",
                    "issue_severity": "HIGH",
                    "filename": "./kuntur/x.py",
                    "line_number": 3,
                    "code": "3 assert fila is not None",
                    "issue_text": "assert",
                }
            ]
        },
    )
    assert umbral.main(tmp_path) == 0


def test_una_excepcion_sin_razon_no_se_acepta(tmp_path: Path) -> None:
    _excepcion(
        tmp_path,
        '[[excepcion]]\nherramienta = "trivy"\nregla = "CVE-1"\ntipo = "riesgo aceptado"\n'
        'razon = "  "\n',
    )
    _informes(tmp_path)
    with pytest.raises(SystemExit):
        umbral.main(tmp_path)


def test_gitleaks_siempre_bloquea(tmp_path: Path) -> None:
    """Las excepciones de gitleaks viven en .gitleaksignore: lo que llega al informe es nuevo."""
    _informes(
        tmp_path,
        gitleaks=[
            {
                "RuleID": "generic-api-key",
                "File": "a.py",
                "StartLine": 1,
                "Commit": "0123456789abcdef",
                "Fingerprint": "f",
            }
        ],
    )
    assert umbral.main(tmp_path) == 1


def test_las_excepciones_del_repositorio_tienen_tipo_y_razon() -> None:
    excs = umbral.excepciones(RAIZ / "docs" / "evidencias" / "seguridad" / "excepciones.toml")
    assert excs, "no hay excepciones: el informe de T-054 deberia tenerlas"
    assert all(e.tipo in umbral.TIPOS and len(e.razon) > 20 for e in excs)
    # Sin archivo (todo el paquete o la imagen) solo vale para un CVE de trivy.
    assert all(e.archivo is not None or e.herramientas == ["trivy"] for e in excs)
