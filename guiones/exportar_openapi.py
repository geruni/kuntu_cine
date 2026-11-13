"""Escribe docs/api/openapi.json a partir de la app (E04 §4 regla 4)."""

import json
import sys
from pathlib import Path

from pydantic import SecretStr

from kuntur.plataforma.config import Config
from kuntur.principal import crear_app

# El esquema no depende de las llaves ni de la base: valores de relleno, nunca se conecta.
_RELLENO = SecretStr("A" * 43 + "=")  # 32 bytes en base64


def _config_de_exportacion() -> Config:
    return Config(
        entorno="demo",
        bd_url=SecretStr("postgresql+asyncpg://exportar@localhost/exportar"),
        clave_datos=_RELLENO,
        clave_indice=_RELLENO,
        clave_sesion=_RELLENO,
    )


def main() -> None:
    destino = Path(sys.argv[1])
    destino.parent.mkdir(parents=True, exist_ok=True)
    esquema = crear_app(_config_de_exportacion()).openapi()
    destino.write_text(json.dumps(esquema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
