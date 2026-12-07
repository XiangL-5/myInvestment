from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import InsufficientUnitsError, InvalidQuantityError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.fifo import allocated_cost_for, lot_after_consumption


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


def units(amount: str) -> Quantity:
    return Quantity(Decimal(amount))


@pytest.fixture
def lot(buy: BuyEvent) -> AcquisitionLot:
    # 2 unidades a 10 € + 2 € de comisión -> 22 € en total, 11 € por unidad
    return AcquisitionLot.from_buy(buy, lot_id=uuid4())


def test_partial_consumption_uses_unit_acquisition_cost(lot: AcquisitionLot) -> None:
    assert allocated_cost_for(lot, units("1")) == eur("11")


def test_consuming_whole_lot_at_once_assigns_remaining_cost(lot: AcquisitionLot) -> None:
    assert allocated_cost_for(lot, units("2")) == eur("22")


def test_last_consumption_assigns_remaining_cost(lot: AcquisitionLot) -> None:
    half_used = lot_after_consumption(lot, units("1"))

    assert allocated_cost_for(half_used, units("1")) == eur("11")


def test_exhaustion_absorbs_decimal_residue(buy: BuyEvent) -> None:
    # 3 unidades a 3 € + 1 € de comisión -> 10 € / 3 = 3,333... € por unidad
    purchase = replace(buy, quantity=units("3"), unit_price=eur("3"), fee=eur("1"))
    lot = AcquisitionLot.from_buy(purchase, lot_id=uuid4())

    first = allocated_cost_for(lot, units("1"))
    lot = lot_after_consumption(lot, units("1"))
    second = allocated_cost_for(lot, units("1"))
    lot = lot_after_consumption(lot, units("1"))
    third = allocated_cost_for(lot, units("1"))

    assert first * 3 != eur("10")
    assert first + second + third == eur("10")


def test_rejects_consuming_more_than_remaining(lot: AcquisitionLot) -> None:
    with pytest.raises(InsufficientUnitsError):
        allocated_cost_for(lot, units("3"))


def test_rejects_zero_units(lot: AcquisitionLot) -> None:
    with pytest.raises(InvalidQuantityError):
        allocated_cost_for(lot, units("0"))


def test_lot_after_consumption_reduces_units_and_cost(lot: AcquisitionLot) -> None:
    updated = lot_after_consumption(lot, units("1"))

    assert updated.remaining_quantity == units("1")
    assert updated.remaining_cost == eur("11")
    assert updated.original_quantity == units("2")
    assert updated.acquisition_cost == eur("22")
    assert updated.id == lot.id


def test_exhausted_lot_ends_with_zero_remaining_cost(lot: AcquisitionLot) -> None:
    exhausted = lot_after_consumption(lot, units("2"))

    assert exhausted.remaining_quantity == units("0")
    assert exhausted.remaining_cost == eur("0")


def test_lot_after_consumption_keeps_original_lot_intact(lot: AcquisitionLot) -> None:
    lot_after_consumption(lot, units("1"))

    assert lot.remaining_quantity == units("2")
    assert lot.remaining_cost == eur("22")


def test_lot_after_consumption_rejects_more_than_remaining(lot: AcquisitionLot) -> None:
    with pytest.raises(InsufficientUnitsError):
        lot_after_consumption(lot, units("3"))
