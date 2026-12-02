"""Puntaje de mutacion de ``precios/dominio.py`` (T-058, V01 §7, E11 §5.2).

Lee el ``.meta`` que deja ``mutmut`` en ``servidor/mutants/``: ``exit_code_by_key`` guarda un codigo
por mutante (0 = sobrevivio, distinto de 0 = lo mato alguna prueba). Sale con 1 si el puntaje baja
de la meta, para que el flujo semanal falle y no solo informe.
"""

import json
import sys
from pathlib import Path

META = Path("mutants/kuntur/precios/dominio.py.meta")
META_PUNTAJE = 80  # V01 §2: puntaje de mutacion >= 80 % en precios/dominio.py


def main() -> int:
    meta = json.loads(META.read_text(encoding="utf-8"))
    codigos: dict[str, int | None] = meta["exit_code_by_key"]
    # ``None`` es un mutante que aun no se probo: no cuenta como muerto.
    vivos = sum(1 for c in codigos.values() if c is None or c == 0)
    muertos = len(codigos) - vivos
    puntaje = 100 * muertos / len(codigos)
    print("Modulo: precios/dominio.py")
    print(f"Muertos: {muertos}")
    print(f"Sobrevivientes: {vivos}")
    print(f"Puntaje: {puntaje:.1f} % (meta {META_PUNTAJE} %)")
    return 0 if puntaje >= META_PUNTAJE else 1


if __name__ == "__main__":
    sys.exit(main())
