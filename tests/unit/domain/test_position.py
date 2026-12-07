from dataclasses import replace
from decimal import Decimal
from uuid import NAMESPACE_DNS, uuid4, uuid5

import pytest

from domain.exceptions import InvalidPositionError
from domain.models.money import Money
from domain.models.position import Position
from domain.models.quantity import Quantity


@pytest.fixture
def position() -> Position:
    return Position(
        account_id=uuid4(),
        asset_id=uuid4(),
        quantity=Quantity(Decimal("8")),
        remaining_cost=Money(Decimal("160"), "EUR"),
    )


def test_stores_units_and_cost(position: Position) -> None:
    assert position.quantity == Quantity(Decimal("8"))
    assert position.remaining_cost == Money(Decimal("160"), "EUR")


def test_accepts_closed_position() -> None:
    closed = Position(
        account_id=uuid4(),
        asset_id=uuid4(),
        quantity=Quantity(Decimal("0")),
        remaining_cost=Money(Decimal("0"), "EUR"),
    )

    assert closed.quantity == Quantity(Decimal("0"))


def test_rejects_identifier_that_is_not_uuid4(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, asset_id=uuid5(NAMESPACE_DNS, "example.com"))


def test_rejects_negative_cost(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, remaining_cost=Money(Decimal("-1"), "EUR"))


def test_rejects_closed_position_with_cost(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, quantity=Quantity(Decimal("0")))


def test_rejects_units_without_cost(position: Position) -> None:
    with pytest.raises(InvalidPositionError):
        replace(position, remaining_cost=Money(Decimal("0"), "EUR"))
