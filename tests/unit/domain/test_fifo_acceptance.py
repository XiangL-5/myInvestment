from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from domain.exceptions import InsufficientUnitsError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent, SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.fifo import FifoAllocationResult, allocate_sale


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


def units(amount: str) -> Quantity:
    return Quantity(Decimal(amount))


def lot_from(buy: BuyEvent, *, quantity: str, price: str, fee: str, day: int) -> AcquisitionLot:
    purchase = replace(
        buy,
        id=uuid4(),
        quantity=units(quantity),
        unit_price=eur(price),
        fee=eur(fee),
        event_date=date(2027, 1, day),
        recorded_at=datetime(2027, 1, day, 9, 0, tzinfo=UTC),
    )
    return AcquisitionLot.from_buy(purchase, lot_id=uuid4())


def sell(sale: SellEvent, *, quantity: str, price: str, fee: str) -> SellEvent:
    return replace(sale, id=uuid4(), quantity=units(quantity), unit_price=eur(price), fee=eur(fee))


def allocated_cost(result: FifoAllocationResult) -> Money:
    """Total acquisition cost that the sale took from its lots."""
    total = eur("0")
    for allocation in result.allocations:
        total = total + allocation.allocated_acquisition_cost
    return total


def apply_result(lots: list[AcquisitionLot], result: FifoAllocationResult) -> list[AcquisitionLot]:
    """Replace each lot touched by the sale with its updated copy."""
    new_lots: list[AcquisitionLot] = []
    for lot in lots:
        current = lot
        for updated in result.updated_lots:
            if updated.id == lot.id:
                current = updated
        new_lots.append(current)
    return new_lots


def find_lot(lots: list[AcquisitionLot], lot_id: UUID) -> AcquisitionLot:
    for lot in lots:
        if lot.id == lot_id:
            return lot
    raise AssertionError("Lot not found")


def test_spec_7_3_sale_of_twelve_units(buy: BuyEvent, sale: SellEvent) -> None:
    first = lot_from(buy, quantity="10", price="10", fee="0", day=1)
    second = lot_from(buy, quantity="10", price="20", fee="0", day=15)
    lots = [first, second]

    result = allocate_sale(sell(sale, quantity="12", price="25", fee="0"), lots)
    lots = apply_result(lots, result)

    assert allocated_cost(result) == eur("140")
    remaining = find_lot(lots, second.id)
    assert find_lot(lots, first.id).remaining_quantity == units("0")
    assert remaining.remaining_quantity == units("8")
    assert remaining.remaining_cost == eur("160")
    # CMP de lo que queda: 160 € / 8 = 20 € (antes de vender era 300 € / 20 = 15 €)
    assert remaining.remaining_cost.amount / remaining.remaining_quantity.units == Decimal("20")


def test_spec_8_2_realized_result_without_fees(buy: BuyEvent, sale: SellEvent) -> None:
    first = lot_from(buy, quantity="10", price="10", fee="0", day=1)
    second = lot_from(buy, quantity="10", price="20", fee="0", day=15)
    sale_of_twelve = sell(sale, quantity="12", price="25", fee="0")

    result = allocate_sale(sale_of_twelve, [first, second])

    assert sale_of_twelve.net_proceeds() - allocated_cost(result) == eur("160")


def test_spec_8_5_two_brokers_full_story(buy: BuyEvent, sale: SellEvent) -> None:
    a_first = lot_from(buy, quantity="2", price="10", fee="2", day=10)
    a_second = lot_from(buy, quantity="3", price="12", fee="0", day=20)
    b_older = replace(lot_from(buy, quantity="10", price="8", fee="0", day=1), account_id=uuid4())
    lots = [b_older, a_second, a_first]

    first_sale = sell(sale, quantity="4", price="15", fee="1")
    result = allocate_sale(first_sale, lots)
    lots = apply_result(lots, result)

    assert allocated_cost(result) == eur("46")
    assert first_sale.net_proceeds() == eur("59")
    assert first_sale.net_proceeds() - allocated_cost(result) == eur("13")
    assert find_lot(lots, a_second.id).remaining_quantity == units("1")
    assert find_lot(lots, a_second.id).remaining_cost == eur("12")
    assert find_lot(lots, b_older.id) == b_older

    total_units = units("0")
    for lot in lots:
        total_units = total_units + lot.remaining_quantity
    assert total_units == units("11")

    with pytest.raises(InsufficientUnitsError):
        allocate_sale(sell(sale, quantity="2", price="15", fee="0"), lots)


def test_chained_sales_exhaust_lot_without_losing_cost(buy: BuyEvent, sale: SellEvent) -> None:
    # 3 unidades a 3 € + 1 € de comisión -> 10 € / 3 = 3,333... € por unidad
    lot = lot_from(buy, quantity="3", price="3", fee="1", day=1)
    lots = [lot]
    total_cost = eur("0")

    for _ in range(3):
        result = allocate_sale(sell(sale, quantity="1", price="5", fee="0"), lots)
        lots = apply_result(lots, result)
        total_cost = total_cost + allocated_cost(result)

    assert total_cost == eur("10")
    assert lots[0].remaining_quantity == units("0")
    assert lots[0].remaining_cost == eur("0")


def test_lot_state_can_be_rebuilt_from_its_allocations(buy: BuyEvent, sale: SellEvent) -> None:
    first = lot_from(buy, quantity="2", price="10", fee="2", day=1)
    second = lot_from(buy, quantity="3", price="12", fee="0", day=5)
    lots = [first, second]
    history: list[LotAllocation] = []

    for quantity in ["1", "2", "1"]:
        result = allocate_sale(sell(sale, quantity=quantity, price="15", fee="0"), lots)
        lots = apply_result(lots, result)
        for allocation in result.allocations:
            history.append(allocation)

    for lot in lots:
        consumed = units("0")
        allocated = eur("0")
        for allocation in history:
            if allocation.acquisition_lot_id == lot.id:
                consumed = consumed + allocation.quantity
                allocated = allocated + allocation.allocated_acquisition_cost
        assert lot.remaining_quantity == lot.original_quantity - consumed
        assert lot.remaining_cost == lot.acquisition_cost - allocated


@pytest.mark.parametrize("quantity", ["0.5", "2", "2.5", "5"])
def test_allocated_units_match_sale_quantity(buy: BuyEvent, sale: SellEvent, quantity: str) -> None:
    first = lot_from(buy, quantity="2", price="10", fee="2", day=1)
    second = lot_from(buy, quantity="3", price="12", fee="0", day=5)

    result = allocate_sale(sell(sale, quantity=quantity, price="15", fee="0"), [first, second])

    allocated_units = units("0")
    for allocation in result.allocations:
        allocated_units = allocated_units + allocation.quantity
    assert allocated_units == units(quantity)
