"""Umbral de los analisis de seguridad (E11 §5.2, T-054).

Lee los informes crudos de `make seguridad` (gitleaks, semgrep, bandit, pip-audit, pnpm audit,
trivy y ZAP), los cruza con ``excepciones.toml`` y escribe ``resumen.md`` con **cada** hallazgo y
su estado. Sale con 1 si queda uno alto o critico sin excepcion: es la regla "falla con hallazgos
de severidad alta o critica" de E11 §5.2.

Una excepcion vale para un hallazgo concreto (herramienta, regla, archivo o paquete y, en el
codigo, un fragmento de la linea), nunca para una regla entera: asi un SQL nuevo armado con texto
vuelve a aparecer aunque la regla ya tenga excepciones en otras lineas.

Uso: python guiones/umbral_seguridad.py docs/evidencias/seguridad
"""

from __future__ import annotations

import json
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ORDEN = ("critica", "alta", "media", "baja", "info")
BLOQUEAN = {"critica", "alta"}
TIPOS = {"falso positivo", "riesgo aceptado"}


@dataclass
class Hallazgo:
    herramienta: str
    regla: str
    severidad: str
    archivo: str  # ruta del codigo, o paquete en SCA e imagenes, o nombre de la alerta en ZAP
    ubicacion: str  # linea, imagen o URL
    texto: str  # codigo de la linea (para el fragmento de la excepcion)
    titulo: str


@dataclass
class Excepcion:
    herramientas: list[str]
    reglas: list[str]
    archivo: str | None
    fragmento: str | None
    tipo: str
    razon: str
    usos: int = 0
    origen: dict[str, Any] = field(default_factory=dict)

    def cubre(self, h: Hallazgo) -> bool:
        return (
            h.herramienta in self.herramientas
            and h.regla in self.reglas
            and (self.archivo is None or self.archivo == h.archivo)
            and (self.fragmento is None or self.fragmento in h.texto)
        )


def _leer(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def _gitleaks(d: Any) -> list[Hallazgo]:
    # Lo ya revisado vive en .gitleaksignore: todo lo que llega aqui es nuevo y bloquea.
    return [
        Hallazgo(
            "gitleaks",
            f["RuleID"],
            "alta",
            f["File"],
            f"{f['StartLine']} ({f['Commit'][:10]})",
            f.get("Fingerprint", ""),
            f.get("Description", ""),
        )
        for f in d or []
    ]


def _lineas(ruta: str, desde: int, hasta: int) -> str:
    try:
        return "\n".join(Path(ruta).read_text(encoding="utf-8").splitlines()[desde - 1 : hasta])
    except OSError:
        return ""


def _semgrep(d: Any) -> list[Hallazgo]:
    sev = {"ERROR": "alta", "WARNING": "media", "INFO": "baja"}
    # Sin iniciar sesion, semgrep escribe "requires login" en vez del codigo: se lee del archivo
    # (los informes se generan y se leen desde la raiz del repositorio).
    return [
        Hallazgo(
            "semgrep",
            r["check_id"].rsplit(".", 1)[-1],
            sev.get(r["extra"]["severity"], "media"),
            r["path"],
            str(r["start"]["line"]),
            _lineas(r["path"], r["start"]["line"], r["end"]["line"]),
            r["extra"].get("message", "").split("\n")[0][:120],
        )
        for r in (d or {}).get("results", [])
    ]


def _bandit(d: Any) -> list[Hallazgo]:
    sev = {"HIGH": "alta", "MEDIUM": "media", "LOW": "baja"}
    return [
        # bandit antepone "./" a las rutas y semgrep no: sin normalizar, una excepcion no
        # cubriria a las dos.
        Hallazgo(
            "bandit",
            r["test_id"],
            sev.get(r["issue_severity"], "media"),
            r["filename"].removeprefix("./"),
            str(r["line_number"]),
            r.get("code", ""),
            r["issue_text"][:120],
        )
        for r in (d or {}).get("results", [])
    ]


def _pip_audit(d: Any, proyecto: str) -> list[Hallazgo]:
    # pip-audit no da severidad: toda vulnerabilidad conocida cuenta como alta (lo conservador).
    return [
        Hallazgo(
            "pip-audit",
            v["id"],
            "alta",
            dep["name"],
            f"{proyecto}: {dep['version']}",
            "",
            f"corregida en {', '.join(v.get('fix_versions') or []) or '—'}",
        )
        for dep in (d or {}).get("dependencies", [])
        for v in dep.get("vulns", [])
    ]


def _pnpm(d: Any) -> list[Hallazgo]:
    sev = {
        "critical": "critica",
        "high": "alta",
        "moderate": "media",
        "low": "baja",
        "info": "info",
    }
    return [
        Hallazgo(
            "pnpm audit",
            str(a.get("github_advisory_id") or a["id"]),
            sev.get(a["severity"], "alta"),
            a["module_name"],
            ", ".join(sorted({f["version"] for f in a.get("findings", [])})),
            "",
            a["title"][:120],
        )
        for a in (d or {}).get("advisories", {}).values()
    ]


def _trivy(d: Any, imagen: str) -> list[Hallazgo]:
    sev = {"CRITICAL": "critica", "HIGH": "alta", "MEDIUM": "media", "LOW": "baja"}
    return [
        Hallazgo(
            "trivy",
            v["VulnerabilityID"],
            sev.get(v["Severity"], "media"),
            v["PkgName"],
            imagen,
            "",
            (v.get("Title") or "")[:120],
        )
        for r in (d or {}).get("Results", [])
        for v in r.get("Vulnerabilities") or []
    ]


def _zap(d: Any) -> list[Hallazgo]:
    sev = {"3": "alta", "2": "media", "1": "baja", "0": "info"}
    return [
        Hallazgo(
            "zap",
            str(a["pluginid"]),
            sev.get(str(a["riskcode"]), "media"),
            a["name"],
            f"{a.get('count', '?')} URL",
            "",
            a["name"],
        )
        for s in (d or {}).get("site", [])
        for a in s.get("alerts", [])
    ]


def hallazgos(carpeta: Path) -> tuple[list[Hallazgo], list[str]]:
    todos: list[Hallazgo] = []
    faltan: list[str] = []
    fuentes = {
        "gitleaks.json": _gitleaks,
        "semgrep.json": _semgrep,
        "bandit.json": _bandit,
        "pnpm-audit.json": _pnpm,
        "zap.json": _zap,
    }
    for nombre, leer in fuentes.items():
        d = _leer(carpeta / nombre)
        if d is None:
            faltan.append(nombre)
        todos += leer(d)
    for p in sorted(carpeta.glob("pip-audit-*.json")):
        todos += _pip_audit(_leer(p), p.stem.removeprefix("pip-audit-"))
    trivy = sorted(carpeta.glob("trivy-*.json"))
    for p in trivy:
        todos += _trivy(_leer(p), p.stem.removeprefix("trivy-"))
    if not trivy:
        faltan.append("trivy-*.json")
    if not list(carpeta.glob("pip-audit-*.json")):
        faltan.append("pip-audit-*.json")
    return todos, faltan


def excepciones(ruta: Path) -> list[Excepcion]:
    if not ruta.exists():
        return []
    salida = []
    for e in tomllib.loads(ruta.read_text(encoding="utf-8")).get("excepcion", []):
        herramientas = e.get("herramientas") or [e["herramienta"]]
        reglas = e.get("reglas") or [e["regla"]]
        if e.get("tipo") not in TIPOS or not str(e.get("razon", "")).strip():
            raise SystemExit(f"excepcion sin tipo valido o sin razon: {e}")
        salida.append(
            Excepcion(
                herramientas,
                reglas,
                e.get("archivo"),
                e.get("fragmento"),
                e["tipo"],
                e["razon"].strip(),
                origen=e,
            )
        )
    return salida


def _celda(t: str) -> str:
    return " ".join(t.replace("|", "\\|").split())


def main(carpeta: Path) -> int:
    lista, faltan = hallazgos(carpeta)
    excs = excepciones(carpeta / "excepciones.toml")
    filas: dict[tuple[str, str, str, str], list[Any]] = {}
    abiertos_bloquean = abiertos = 0
    for h in lista:
        # Dos sentencias con la misma linea en un archivo tienen dos entradas iguales: se prefiere
        # la que aun no se uso, para que ninguna figure como sobrante.
        candidatas = [e for e in excs if e.cubre(h)]
        exc = next((e for e in candidatas if e.usos == 0), candidatas[0] if candidatas else None)
        if exc:
            exc.usos += 1
            estado = f"{exc.tipo}: {exc.razon}"
        else:
            estado = "**ABIERTO**"
            abiertos += 1
            abiertos_bloquean += h.severidad in BLOQUEAN
        # Las mismas vulnerabilidades en las tres imagenes (misma base) van en una fila.
        clave = (h.herramienta, h.regla, h.archivo, h.ubicacion if h.herramienta != "trivy" else "")
        if clave in filas:
            filas[clave][4].append(h.ubicacion)
        else:
            filas[clave] = [
                h.herramienta,
                h.severidad,
                h.regla,
                h.archivo,
                [h.ubicacion],
                h.titulo,
                estado,
            ]

    conteo: dict[str, dict[str, int]] = {}
    for h in lista:
        conteo.setdefault(h.herramienta, dict.fromkeys(ORDEN, 0))[h.severidad] += 1
    sin_uso = [e for e in excs if e.usos == 0]

    ahora = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    md = [
        "# Resumen de los analisis de seguridad (E11 §5.2)",
        "",
        f"Generado por `guiones/umbral_seguridad.py` el {ahora}. No se edita a mano: se",
        "regenera con `make seguridad`. Las razones viven en `excepciones.toml`.",
        "",
        f"- Hallazgos: **{len(lista)}**; abiertos: **{abiertos}**; abiertos altos o criticos: "
        f"**{abiertos_bloquean}**.",
        f"- Informes que faltan: {', '.join(faltan) or 'ninguno'}.",
        f"- Excepciones sin uso (el hallazgo ya no aparece; conviene borrarlas): {len(sin_uso)}.",
        "",
        "| Herramienta | " + " | ".join(ORDEN) + " |",
        "|---|" + "---|" * len(ORDEN),
    ]
    for herr, c in sorted(conteo.items()):
        md.append(f"| {herr} | " + " | ".join(str(c[s]) for s in ORDEN) + " |")
    md += [
        "",
        "## Cada hallazgo",
        "",
        "| Herramienta | Severidad | Regla | Archivo o paquete | Donde | Que dice | Estado |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in sorted(filas.values(), key=lambda f: (f[0], ORDEN.index(f[1]), f[3], f[2])):
        donde = ", ".join(dict.fromkeys(f[4]))
        md.append(
            "| "
            + " | ".join(_celda(str(x)) for x in (f[0], f[1], f[2], f[3], donde, f[5], f[6]))
            + " |"
        )
    if sin_uso:
        md += ["", "## Excepciones sin uso", ""]
        md += [
            f"- {e.herramientas} {e.reglas} {e.archivo or ''} {e.fragmento or ''}" for e in sin_uso
        ]
    (carpeta / "resumen.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(
        f"{len(lista)} hallazgos; {abiertos} abiertos ({abiertos_bloquean} altos o criticos); "
        f"{len(sin_uso)} excepciones sin uso; faltan: {faltan or 'nada'}"
    )
    return 1 if abiertos_bloquean or faltan else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/evidencias/seguridad")))
