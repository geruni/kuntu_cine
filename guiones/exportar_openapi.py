"""Escribe docs/api/openapi.json a partir de la app (E04 §4 regla 4)."""

import json
import sys
from pathlib import Path

from kuntur.principal import crear_app


def main() -> None:
    destino = Path(sys.argv[1])
    destino.parent.mkdir(parents=True, exist_ok=True)
    esquema = crear_app().openapi()
    destino.write_text(json.dumps(esquema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
