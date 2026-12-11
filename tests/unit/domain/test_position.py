from dataclasses import replace
from decimal import Decimal
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest

from domain.exceptions import InvalidPositionError
from domain.models.money import Money
from domain.models.position import Position
from domain.models.quantity import Quantity


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


@pytest.fixture
def position() -> Position:
    # Especificación 7.3 tras vender 12: FIFO deja 160 €; el coste medio deja 120 €
    return Position(
        account_id=uuid4(),
        asset_id=uuid4(),
        quantity=Quantity(Decimal("8")),
        remaining_cost=eur("160"),
        average_cost_basis=eur("120"),
    )


def test_stores_units_and_both_costs(position: Position) -> None:
    assert position.quantity == Quantity(Decimal("8"))
    assert position.remaining_cost == eur("160")
    assert position.average_cost_basis == eur("120")


def test_average_cost_divides_basis_by_units(position: Position) -> None:
    assert position.average_cost == eur("15")


def test_average_cost_keeps_full_precision(position: Position) -> None:
    three_units = replace(position, quantity=Quantity(Decimal("3")), average_cost_basis=eur("10"))

    assert three_units.average_cost == Money(Decimal("10") / Decimal("3"), "EUR")


def test_closed_position_has_no_average_cost() -> None:
    closed = Position(
        account_id=uuid4(),
        asset_id=uuid4(),
        quantity=Quantity(Decimal("0")),
        remaining_cost=eur("0"),
        average_cost_basis=eur("0"),
    )

    assert closed.average_cost is None


def test_rejects_identifier_that_is_not_uuid4(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, asset_id=uuid5(NAMESPACE_DNS, "example.com"))


def test_rejects_negative_remaining_cost(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, remaining_cost=eur("-1"))


def test_rejects_negative_average_cost_basis(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, average_cost_basis=eur("-1"))


def test_rejects_costs_in_different_currencies(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, average_cost_basis=Money(Decimal("120"), "USD"))


def test_rejects_closed_position_with_cost(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, quantity=Quantity(Decimal("0")))


def test_rejects_units_without_average_cost_basis(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, average_cost_basis=eur("0"))
