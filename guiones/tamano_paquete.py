"""Falla si el paquete inicial del area ``cliente`` supera 200 KB comprimido (E11 §5.1).

El paquete inicial es lo que ``web/dist/index.html`` carga al abrir la aplicacion: scripts,
``modulepreload`` y hojas de estilo. Se mide con gzip nivel 9, como lo serviria ``proxy``.
"""

from __future__ import annotations

import gzip
import re
import sys
from pathlib import Path

LIMITE_BYTES = 200 * 1024
_RECURSO = re.compile(r'(?:src|href)="(/assets/[^"]+\.(?:js|css))"')


def main() -> int:
    dist = Path(sys.argv[1] if len(sys.argv) > 1 else "web/dist")
    html = (dist / "index.html").read_text(encoding="utf-8")
    total = 0
    for ruta in sorted(set(_RECURSO.findall(html))):
        tamano = len(gzip.compress((dist / ruta.lstrip("/")).read_bytes(), compresslevel=9))
        total += tamano
        print(f"{tamano / 1024:8.1f} KB  {ruta}")
    print(f"{total / 1024:8.1f} KB  total (limite {LIMITE_BYTES // 1024} KB)")
    return 0 if total <= LIMITE_BYTES else 1


if __name__ == "__main__":
    sys.exit(main())
