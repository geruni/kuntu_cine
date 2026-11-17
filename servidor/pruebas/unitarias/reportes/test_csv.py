"""Formato de los CSV de finanzas (RF-FIN-03, CA-RF-FIN-03-1)."""

import csv
import io

import pytest

from kuntur.reportes.dominio import BOM, a_csv, celda


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ('=HIPERVINCULO("x";"y")', '\'=HIPERVINCULO("x";"y")'),
        ("+51 999", "'+51 999"),
        ("-1", "'-1"),
        ("@SUMA", "'@SUMA"),
        ("\tx", "'\tx"),
        ("Cine = arte", "Cine = arte"),
        ("18.50", "18.50"),
        (None, ""),
        (3, "3"),
    ],
)
def test_celda_neutraliza_formulas(valor: object, esperado: str) -> None:
    assert celda(valor) == esperado


def test_bom_separador_y_comillas() -> None:
    contenido = a_csv(("codigo", "total"), [("KC-1", "18.50"), ("=1;2", 'a"b')])
    assert contenido.startswith(BOM.encode("utf-8"))
    texto = contenido.decode("utf-8")[1:]
    assert texto.split("\r\n")[0] == "codigo;total"
    filas = list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))
    assert filas == [["codigo", "total"], ["KC-1", "18.50"], ["'=1;2", 'a"b']]
