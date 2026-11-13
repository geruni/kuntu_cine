"""Falla si la cobertura de ramas+lineas de un modulo critico baja de 70 % (RNF-MAN-01, E11 §5.1).

Lee el ``coverage.json`` que deja ``pytest --cov --cov-report=json``. Un modulo sin codigo todavia
(solo ``__init__.py`` vacio) no cuenta: aun no hay nada que cubrir.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

MODULOS = ("compras", "pagos", "inventario", "precios")
MINIMO = 70.0


def main() -> int:
    informe = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else "coverage.json").read_text())
    fallo = False
    for modulo in MODULOS:
        prefijo = f"kuntur/{modulo}/"
        sentencias = cubiertas = 0
        for ruta, datos in informe["files"].items():
            if ruta.replace("\\", "/").startswith(prefijo):
                resumen = datos["summary"]
                sentencias += resumen["num_statements"] + resumen.get("num_branches", 0)
                cubiertas += resumen["covered_lines"] + resumen.get("covered_branches", 0)
        if sentencias == 0:
            print(f"{modulo:<12} sin codigo todavia")
            continue
        porcentaje = 100.0 * cubiertas / sentencias
        estado = "ok" if porcentaje >= MINIMO else "FALLA"
        print(f"{modulo:<12} {porcentaje:5.1f} %  {estado}")
        fallo |= porcentaje < MINIMO
    return 1 if fallo else 0


if __name__ == "__main__":
    sys.exit(main())
