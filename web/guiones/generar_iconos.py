"""Genera los iconos del manifiesto (E12 §7): 192 y 512 px, y uno maskable de 512 px.

Se ejecuta una vez y los PNG se versionan: ``uv run --with pillow python guiones/generar_iconos.py``.
Dibujo: cumbres andinas doradas y un cóndor blanco sobre azul noche.
"""

from pathlib import Path

from PIL import Image, ImageDraw

FONDO = (20, 33, 61)
ORO = (224, 165, 38)
BLANCO = (255, 255, 255)
SALIDA = Path(__file__).resolve().parent.parent / "public" / "iconos"


def dibujar(tamano: int, margen: float, redondeado: bool) -> Image.Image:
    escala = 4  # se dibuja grande y se reduce, para suavizar los bordes
    t = tamano * escala
    img = Image.new("RGBA", (t, t), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if redondeado:
        d.rounded_rectangle((0, 0, t - 1, t - 1), radius=int(t * 0.22), fill=FONDO)
    else:
        d.rectangle((0, 0, t, t), fill=FONDO)

    # Zona útil: el maskable deja el 20 % de margen que el sistema puede recortar.
    a = t * margen
    b = t - a
    w = b - a

    def p(x: float, y: float) -> tuple[float, float]:
        return (a + x * w, a + y * w)

    d.polygon([p(0.02, 0.92), p(0.30, 0.52), p(0.45, 0.70), p(0.62, 0.42), p(0.98, 0.92)], fill=ORO)
    d.polygon([p(0.40, 0.92), p(0.62, 0.42), p(0.70, 0.55), p(0.58, 0.92)], fill=(190, 135, 25))
    # Cóndor: alas abiertas con las puntas hacia arriba.
    d.polygon(
        [
            p(0.05, 0.22), p(0.22, 0.30), p(0.40, 0.33), p(0.47, 0.27), p(0.50, 0.25),
            p(0.53, 0.27), p(0.60, 0.33), p(0.78, 0.30), p(0.95, 0.22), p(0.80, 0.38),
            p(0.60, 0.42), p(0.52, 0.46), p(0.50, 0.50), p(0.48, 0.46), p(0.40, 0.42), p(0.20, 0.38),
        ],
        fill=BLANCO,
    )
    return img.resize((tamano, tamano), Image.LANCZOS)


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    dibujar(192, 0.12, True).save(SALIDA / "icono-192.png")
    dibujar(512, 0.12, True).save(SALIDA / "icono-512.png")
    dibujar(512, 0.20, False).save(SALIDA / "icono-maskable-512.png")
    dibujar(180, 0.14, False).save(SALIDA / "apple-touch-icon.png")


if __name__ == "__main__":
    main()
