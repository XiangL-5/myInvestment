from dataclasses import replace
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import InvalidAcquisitionLotError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent
from domain.models.money import Money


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
