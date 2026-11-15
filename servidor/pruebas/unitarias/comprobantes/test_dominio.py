"""Reglas puras de comprobantes (E09 §17.1, E09 §1.4)."""

from datetime import timedelta

import pytest

from kuntur.comprobantes import dominio, pdf


@pytest.mark.parametrize(
    ("tipo", "afectado", "serie"),
    [("boleta", None, "B001"), ("factura", None, "F001"),
     ("nota_credito", "boleta", "BC01"), ("nota_credito", "factura", "FC01")],
)  # fmt: skip
def test_serie_por_tipo(tipo: str, afectado: str | None, serie: str) -> None:
    assert dominio.serie_de(tipo, afectado) == serie


def test_nota_sin_afectado_valido_no_tiene_serie() -> None:
    with pytest.raises(ValueError):
        dominio.serie_de("nota_credito", None)


def test_montos_del_ejemplo_de_e08() -> None:
    assert dominio.montos(3750) == dominio.Montos(3750, 3178, 572)
    m = dominio.montos(1)
    assert m.base + m.igv == 1


@pytest.mark.parametrize(("intentos", "segundos"), [(1, 2), (2, 4), (8, 256), (9, 300), (40, 300)])
def test_espera_exponencial_hasta_5_minutos(intentos: int, segundos: int) -> None:
    assert dominio.espera(intentos) == timedelta(seconds=segundos)


def test_enmascarar_deja_los_3_ultimos() -> None:
    assert dominio.enmascarar("20100070970") == "********970"
    assert dominio.enmascarar("12345678") == "*****678"
    assert dominio.enmascarar(None) is None
    assert dominio.enmascarar("12") == "*2"


def test_claves_de_idempotencia() -> None:
    assert dominio.clave_compra("x") == "compra:x"
    assert dominio.clave_reembolso("y") == "reembolso:y"


def test_lineas_vacias_o_negativas_no_se_aceptan() -> None:
    with pytest.raises(ValueError):
        dominio.validar_lineas([])
    with pytest.raises(ValueError):
        dominio.validar_lineas([{"descripcion": "x", "cantidad": 1, "precio_centimos": -1}])
    dominio.validar_lineas(dominio.lineas_nota(100, "boleta"))


def _vista(**cambios: object) -> dict:  # type: ignore[type-arg]
    base = {
        "tipo": "factura", "serie": "F001", "numero": 7, "estado": "emitido",
        "emitido_en": "2026-11-19T19:30:00-05:00", "total": "37.50",
        "base_imponible": "31.78", "igv": "5.72",
        "receptor": {"doc_tipo": "ruc", "doc_numero_enmascarado": "********970",
                     "nombre": "Niño (Perú) \\ S.A.C."},
        "comprobante_afectado": None,
    }  # fmt: skip
    return {**base, **cambios}


def test_pdf_tiene_tabla_de_referencias_correcta() -> None:
    contenido = pdf.de_comprobante(_vista(), [
        {"descripcion": "Entrada adulto - Película", "cantidad": 1, "precio_centimos": 3750}
    ])  # fmt: skip
    assert contenido.startswith(b"%PDF-1.4") and contenido.endswith(b"%%EOF\n")
    inicio = int(contenido.rsplit(b"startxref\n", 1)[1].split(b"\n")[0])
    assert contenido[inicio:].startswith(b"xref\n0 6\n")
    filas = contenido[inicio:].split(b"\n")[3:8]
    for i, fila in enumerate(filas, start=1):
        desplazamiento = int(fila[:10])
        assert contenido[desplazamiento:].startswith(b"%d 0 obj" % i)
    # Parentesis y barra escapados; el texto va en WinAnsi (cp1252).
    assert b"Ni\xf1o \\(Per\xfa\\) \\\\ S.A.C." in contenido
    assert b"F001-7" in contenido and b"20100070970" not in contenido


def test_pdf_de_nota_menciona_el_documento_que_modifica() -> None:
    contenido = pdf.de_comprobante(
        _vista(tipo="nota_credito", serie="FC01", numero=1,
               comprobante_afectado={"id": "a", "tipo": "factura", "serie": "F001", "numero": 7}),
        dominio.lineas_nota(3750, "factura"),
    )  # fmt: skip
    assert b"Documento que modifica: F001-7" in contenido
