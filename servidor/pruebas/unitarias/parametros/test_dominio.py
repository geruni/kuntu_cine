from decimal import Decimal

import pytest

from kuntur.parametros.dominio import motivo_invalido


@pytest.mark.parametrize(
    ("valor", "minimo", "maximo", "valido"),
    [
        (10, Decimal(1), None, True),
        (1, Decimal(1), None, True),
        (0, Decimal(1), None, False),  # CA-RF-GER-16-2: max_asientos_por_compra = 0
        (100, Decimal(0), Decimal(100), True),
        (101, Decimal(0), Decimal(100), False),
        (-1, None, None, True),
        (True, None, None, False),
        (10.0, None, None, False),
        ("10", None, None, False),
        (None, None, None, False),
    ],
)
def test_motivo_invalido(
    valor: object, minimo: Decimal | None, maximo: Decimal | None, valido: bool
) -> None:
    assert (motivo_invalido(valor, minimo, maximo) is None) is valido
