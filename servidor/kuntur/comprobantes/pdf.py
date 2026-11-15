"""Representacion impresa del comprobante en PDF (RF-CLI-10, E07 §10).

PDF 1.4 de una pagina escrito a mano con la fuente estandar Helvetica (no se incrusta nada): no
hace falta una libreria para unas pocas lineas de texto. El documento del receptor va
**enmascarado**, como en la API.
"""

from collections.abc import Sequence
from typing import Any

ANCHO, ALTO = 595, 842  # A4 en puntos
MARGEN = 56
INTERLINEA = 16


def _escapar(texto: str) -> bytes:
    # WinAnsiEncoding cubre tildes y enies; lo que no entre se cambia por '?'.
    crudo = texto.encode("cp1252", errors="replace")
    return crudo.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _contenido(lineas: Sequence[tuple[str, int]]) -> bytes:
    """``(texto, tamano)`` de arriba hacia abajo."""
    partes = [b"BT"]
    y = ALTO - MARGEN
    for texto, tamano in lineas:
        partes.append(b"/F1 %d Tf 1 0 0 1 %d %d Tm (%s) Tj" % (tamano, MARGEN, y, _escapar(texto)))
        y -= INTERLINEA if tamano <= 11 else INTERLINEA + 6
    partes.append(b"ET")
    return b"\n".join(partes)


def armar(lineas: Sequence[tuple[str, int]]) -> bytes:
    contenido = _contenido(lineas)
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>" % (ANCHO, ALTO),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(contenido), contenido),
    ]
    salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posiciones = []
    for i, cuerpo in enumerate(objetos, start=1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (i, cuerpo)
    inicio_xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    for p in posiciones:
        salida += b"%010d 00000 n \n" % p
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objetos) + 1,
        inicio_xref,
    )
    return bytes(salida)


NOMBRES = {"boleta": "BOLETA DE VENTA ELECTRONICA", "factura": "FACTURA ELECTRONICA",
           "nota_credito": "NOTA DE CREDITO ELECTRONICA"}  # fmt: skip


def de_comprobante(vista: dict[str, Any], lineas: Sequence[dict[str, Any]]) -> bytes:
    """``vista`` es la de E07 §10 (montos en texto, documento enmascarado)."""
    receptor = vista["receptor"]
    filas: list[tuple[str, int]] = [
        ("Kuntur Cines", 18),
        (NOMBRES.get(vista["tipo"], vista["tipo"]), 13),
        (f"{vista['serie'] or '-'}-{vista['numero'] or '-'}", 13),
        (f"Fecha de emision: {(vista['emitido_en'] or '')[:10]}", 10),
        (f"Estado: {vista['estado']}", 10),
    ]
    if receptor["doc_tipo"]:
        filas.append(
            (f"Receptor: {receptor['doc_tipo'].upper()} {receptor['doc_numero_enmascarado']}", 10)
        )
    if receptor["nombre"]:
        filas.append((f"Razon social: {receptor['nombre']}", 10))
    afectado = vista.get("comprobante_afectado")
    if afectado and afectado.get("serie"):
        filas.append((f"Documento que modifica: {afectado['serie']}-{afectado['numero']}", 10))
    filas.append(("", 10))
    for li in lineas:
        precio = li["precio_centimos"]
        filas.append(
            (f"{li['cantidad']} x {li['descripcion']}   S/ {precio // 100}.{precio % 100:02d}", 10)
        )
    filas += [
        ("", 10),
        (f"Op. gravada: S/ {vista['base_imponible']}", 10),
        (f"IGV (18 %): S/ {vista['igv']}", 10),
        (f"Total: S/ {vista['total']}", 12),
        ("", 10),
        ("Representacion impresa de un comprobante electronico simulado (proyecto academico).", 8),
    ]
    return armar(filas)
