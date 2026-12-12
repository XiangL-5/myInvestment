from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import InvalidRealizedResultError
from domain.models.investment_event import SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.realized_result import calculate_realized_result, total_allocated_cost


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


def units(amount: str) -> Quantity:
    return Quantity(Decimal(amount))


def allocation_of(sale: SellEvent, *, quantity: str, cost: str) -> LotAllocation:
    return LotAllocation(
        id=uuid4(),
        sale_event_id=sale.id,
        acquisition_lot_id=uuid4(),
        quantity=units(quantity),
        allocated_acquisition_cost=eur(cost),
    )


@pytest.fixture
def sale_of_four(sale: SellEvent) -> SellEvent:
    # Especificación 8.5: venta de 4 unidades a 15 € con 1 € de comisión
    return replace(sale, quantity=units("4"), unit_price=eur("15"), fee=eur("1"))


def test_total_allocated_cost_adds_up_every_allocation(sale_of_four: SellEvent) -> None:
    allocations = [
        allocation_of(sale_of_four, quantity="2", cost="22"),
        allocation_of(sale_of_four, quantity="2", cost="24"),
    ]

    assert total_allocated_cost(allocations) == eur("46")


def test_total_allocated_cost_rejects_no_allocations() -> None:
    with pytest.raises(InvalidRealizedResultError):
        total_allocated_cost([])


def test_spec_8_5_realized_result(sale_of_four: SellEvent) -> None:
    allocations = [
        allocation_of(sale_of_four, quantity="2", cost="22"),
        allocation_of(sale_of_four, quantity="2", cost="24"),
    ]

    realized = calculate_realized_result(sale_of_four, allocations)

    assert realized.sale_event_id == sale_of_four.id
    assert realized.net_proceeds == eur("59")
    assert realized.allocated_cost == eur("46")
    assert realized.gain == eur("13")


def test_fees_are_discounted_once(sale: SellEvent) -> None:
    # Compra de 2 a 10 € + 2 € de comisión (22 €); venta de 2 a 15 € con 1 € de comisión (29 €)
    sale_of_two = replace(sale, quantity=units("2"), unit_price=eur("15"), fee=eur("1"))
    allocations = [allocation_of(sale_of_two, quantity="2", cost="22")]

    assert calculate_realized_result(sale_of_two, allocations).gain == eur("7")


def test_sale_below_cost_gives_a_loss(sale: SellEvent) -> None:
    cheap_sale = replace(sale, quantity=units("2"), unit_price=eur("8"), fee=eur("0"))
    allocations = [allocation_of(cheap_sale, quantity="2", cost="22")]

    assert calculate_realized_result(cheap_sale, allocations).gain == eur("-6")


def test_rejects_sale_without_allocations(sale_of_four: SellEvent) -> None:
    with pytest.raises(InvalidRealizedResultError):
        calculate_realized_result(sale_of_four, [])


def test_rejects_allocation_of_another_sale(sale_of_four: SellEvent) -> None:
    other_sale = replace(sale_of_four, id=uuid4())
    allocations = [
        allocation_of(sale_of_four, quantity="2", cost="22"),
        allocation_of(other_sale, quantity="2", cost="24"),
    ]

    with pytest.raises(InvalidRealizedResultError):
        calculate_realized_result(sale_of_four, allocations)


def test_rejects_allocations_that_do_not_cover_the_sale(sale_of_four: SellEvent) -> None:
    allocations = [allocation_of(sale_of_four, quantity="3", cost="34")]

    with pytest.raises(InvalidRealizedResultError):
        calculate_realized_result(sale_of_four, allocations)


def test_rejects_allocations_that_exceed_the_sale(sale_of_four: SellEvent) -> None:
    allocations = [allocation_of(sale_of_four, quantity="5", cost="58")]

    with pytest.raises(InvalidRealizedResultError):
        calculate_realized_result(sale_of_four, allocations)
