from decimal import Decimal

import pytest

from domain.exceptions import InsufficientUnitsError
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.average_cost import basis_after_sale


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


def units(amount: str) -> Quantity:
    return Quantity(Decimal(amount))


def test_sold_units_leave_at_the_average_cost() -> None:
    # 20 unidades con 300 € (media 15 €); se venden 12 -> quedan 8 x 15 € = 120 €
    assert basis_after_sale(eur("300"), units("20"), units("12")) == eur("120")


def test_selling_everything_leaves_zero() -> None:
    assert basis_after_sale(eur("300"), units("20"), units("20")) == eur("0")


def test_last_sale_absorbs_the_decimal_residue() -> None:
    # 10 € / 3 unidades: se vende 1 y luego las 2 restantes; debe quedar exactamente 0 €
    basis = basis_after_sale(eur("10"), units("3"), units("1"))
    basis = basis_after_sale(basis, units("2"), units("2"))

    assert basis == eur("0")


def test_rejects_selling_more_than_held() -> None:
    with pytest.raises(InsufficientUnitsError):
        basis_after_sale(eur("300"), units("20"), units("21"))
