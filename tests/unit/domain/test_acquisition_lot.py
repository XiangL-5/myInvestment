from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import InvalidAcquisitionLotError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent
from domain.models.money import Money
from domain.models.quantity import Quantity


def test_from_buy_copies_recorded_at(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    assert lot.recorded_at == buy.recorded_at


def test_from_buy_includes_fee_in_unit_cost(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    assert lot.acquisition_cost == Money(Decimal("22"), "EUR")
    assert lot.unit_acquisition_cost == Money(Decimal("11"), "EUR")


def test_rejects_recorded_at_without_timezone(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(lot, recorded_at=datetime(2027, 1, 10, 9, 0, 1))


def test_from_buy_starts_with_whole_cost_pending(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    assert lot.remaining_cost == lot.acquisition_cost


def test_rejects_remaining_cost_above_acquisition_cost(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(lot, remaining_cost=Money(Decimal("23"), "EUR"))


def test_rejects_remaining_cost_in_another_currency(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(lot, remaining_cost=Money(Decimal("22"), "USD"))


def test_rejects_untouched_lot_with_partial_cost(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(lot, remaining_cost=Money(Decimal("11"), "EUR"))


def test_rejects_exhausted_lot_that_keeps_cost(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(lot, remaining_quantity=Quantity(Decimal("0")))


def test_rejects_lot_with_units_left_and_zero_cost(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())

    with pytest.raises(InvalidAcquisitionLotError):
        replace(
            lot,
            remaining_quantity=Quantity(Decimal("1")),
            remaining_cost=Money(Decimal("0"), "EUR"),
        )
