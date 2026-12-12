from dataclasses import replace
from decimal import Decimal
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest

from domain.exceptions import InvalidRealizedResultError
from domain.models.money import Money
from domain.models.realized_result import RealizedResult


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


@pytest.fixture
def realized() -> RealizedResult:
    # Especificación 8.5: cobro neto 59 €, coste asignado 46 €
    return RealizedResult(
        sale_event_id=uuid4(),
        net_proceeds=eur("59"),
        allocated_cost=eur("46"),
    )


def test_gain_is_net_proceeds_minus_allocated_cost(realized: RealizedResult) -> None:
    assert realized.gain == eur("13")


def test_loss_is_a_negative_gain(realized: RealizedResult) -> None:
    assert replace(realized, net_proceeds=eur("40")).gain == eur("-6")


def test_accepts_negative_net_proceeds_when_fee_exceeds_gross(realized: RealizedResult) -> None:
    tiny_sale = replace(realized, net_proceeds=eur("-1"), allocated_cost=eur("2"))

    assert tiny_sale.gain == eur("-3")


def test_rejects_identifier_that_is_not_uuid4(realized: RealizedResult) -> None:
    with pytest.raises(InvalidRealizedResultError):
        replace(realized, sale_event_id=uuid5(NAMESPACE_DNS, "example.com"))


def test_rejects_amount_that_is_not_money(realized: RealizedResult) -> None:
    with pytest.raises(InvalidRealizedResultError):
        replace(realized, net_proceeds=Decimal("59"))  # type: ignore[arg-type]


def test_rejects_negative_allocated_cost(realized: RealizedResult) -> None:
    with pytest.raises(InvalidRealizedResultError):
        replace(realized, allocated_cost=eur("-1"))


def test_rejects_amounts_in_different_currencies(realized: RealizedResult) -> None:
    with pytest.raises(InvalidRealizedResultError):
        replace(realized, allocated_cost=Money(Decimal("46"), "USD"))
