from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import CurrencyMismatchError, InsufficientUnitsError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent, SellEvent
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.fifo import allocate_sale, apply_result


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


def test_sale_inside_one_lot(buy: BuyEvent, sale: SellEvent) -> None:
    lot = lot_from(buy, quantity="2", price="10", fee="2", day=1)

    result = allocate_sale(sale, [lot])

    assert len(result.allocations) == 1
    allocation = result.allocations[0]
    assert allocation.sale_event_id == sale.id
    assert allocation.acquisition_lot_id == lot.id
    assert allocation.quantity == units("1")
    assert allocation.allocated_acquisition_cost == eur("11")
    assert result.updated_lots[0].remaining_quantity == units("1")
    assert result.updated_lots[0].remaining_cost == eur("11")


def test_sale_spread_over_two_lots(buy: BuyEvent, sale: SellEvent) -> None:
    # Especificación 8.5, bróker A
    first = lot_from(buy, quantity="2", price="10", fee="2", day=1)
    second = lot_from(buy, quantity="3", price="12", fee="0", day=5)
    sale_of_four = replace(sale, quantity=units("4"))

    result = allocate_sale(sale_of_four, [second, first])

    from_first, from_second = result.allocations
    assert from_first.acquisition_lot_id == first.id
    assert from_first.quantity == units("2")
    assert from_first.allocated_acquisition_cost == eur("22")
    assert from_second.acquisition_lot_id == second.id
    assert from_second.quantity == units("2")
    assert from_second.allocated_acquisition_cost == eur("24")
    assert result.updated_lots[0].remaining_quantity == units("0")
    assert result.updated_lots[1].remaining_quantity == units("1")
    assert result.updated_lots[1].remaining_cost == eur("12")


def test_untouched_lots_are_not_returned(buy: BuyEvent, sale: SellEvent) -> None:
    first = lot_from(buy, quantity="2", price="10", fee="2", day=1)
    second = lot_from(buy, quantity="3", price="12", fee="0", day=5)

    result = allocate_sale(sale, [first, second])

    assert len(result.allocations) == 1
    assert len(result.updated_lots) == 1
    assert result.updated_lots[0].id == first.id


def test_ignores_older_lot_from_another_broker(buy: BuyEvent, sale: SellEvent) -> None:
    own = lot_from(buy, quantity="2", price="10", fee="2", day=5)
    other = lot_from(buy, quantity="10", price="8", fee="0", day=1)
    other_broker = replace(other, account_id=uuid4())

    result = allocate_sale(sale, [other_broker, own])

    assert len(result.allocations) == 1
    assert result.allocations[0].acquisition_lot_id == own.id


def test_rejects_whole_sale_without_enough_units_in_account(buy: BuyEvent, sale: SellEvent) -> None:
    # Especificación 8.5: A tiene 1 unidad, B tiene 10; vender 2 en A se rechaza
    own = lot_from(buy, quantity="1", price="12", fee="0", day=5)
    other = lot_from(buy, quantity="10", price="8", fee="0", day=1)
    other_broker = replace(other, account_id=uuid4())
    sale_of_two = replace(sale, quantity=units("2"))

    with pytest.raises(InsufficientUnitsError):
        allocate_sale(sale_of_two, [own, other_broker])


def test_rejects_lots_in_another_currency(buy: BuyEvent, sale: SellEvent) -> None:
    usd_buy = replace(buy, unit_price=Money(Decimal("10"), "USD"), fee=Money(Decimal("0"), "USD"))
    usd_lot = AcquisitionLot.from_buy(usd_buy, lot_id=uuid4())

    with pytest.raises(CurrencyMismatchError):
        allocate_sale(sale, [usd_lot])


def test_apply_result_replaces_only_touched_lots(buy: BuyEvent, sale: SellEvent) -> None:
    first = lot_from(buy, quantity="2", price="10", fee="2", day=1)
    second = lot_from(buy, quantity="3", price="12", fee="0", day=5)
    lots = [first, second]

    new_lots = apply_result(lots, allocate_sale(sale, lots))

    assert new_lots[0].id == first.id
    assert new_lots[0].remaining_quantity == units("1")
    assert new_lots[1] == second
    assert lots[0] == first
