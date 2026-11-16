"""Genera los iconos del manifiesto (E12 §7) a partir del logo oficial (docs/kuntur-logo-svg).

Se ejecuta una vez y los PNG se versionan: ``python3 guiones/generar_iconos.py``. Necesita
``rsvg-convert`` (librsvg). Salen:

- ``icono-192.png`` e ``icono-512.png``: el icono de app tal cual (cuadro carbón redondeado).
- ``icono-maskable-512.png``: fondo carbón a sangre y el cóndor dentro de la zona segura (el
  círculo central del 80 %), porque el sistema recorta lo demás con su propia máscara.
- ``apple-touch-icon.png`` (180 px): a sangre y opaco; iOS redondea las esquinas por su cuenta.
"""

import re
import subprocess
import tempfile
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent
LOGO = WEB.parent / "docs" / "kuntur-logo-svg" / "kuntur-icono-app.svg"
SALIDA = WEB / "public" / "iconos"
CARBON = "#17161C"


def a_sangre(escala: float) -> str:
    """El icono de app sin las esquinas redondeadas y con el cóndor reducido alrededor del centro."""
    svg = LOGO.read_text(encoding="utf-8")
    svg = re.sub(r'<rect [^>]*/>', f'<rect width="1024" height="1024" fill="{CARBON}"/>', svg, count=1)
    desplazamiento = 512 * (1 - escala)
    return svg.replace(
        '<g transform="',
        f'<g transform="translate({desplazamiento:.2f},{desplazamiento:.2f}) scale({escala}) ',
        1,
    )


def convertir(svg: str, tamano: int, destino: Path) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".svg", encoding="utf-8") as tmp:
        tmp.write(svg)
        tmp.flush()
        subprocess.run(
            ["rsvg-convert", "-w", str(tamano), "-h", str(tamano), "-o", str(destino), tmp.name],
            check=True,
        )


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    original = LOGO.read_text(encoding="utf-8")
    convertir(original, 192, SALIDA / "icono-192.png")
    convertir(original, 512, SALIDA / "icono-512.png")
    # El cóndor del icono ocupa ~86 % del ancho; con 0,82 sus alas caben en el círculo del 80 %.
    convertir(a_sangre(0.82), 512, SALIDA / "icono-maskable-512.png")
    convertir(a_sangre(0.9), 180, SALIDA / "apple-touch-icon.png")


if __name__ == "__main__":
    main()
