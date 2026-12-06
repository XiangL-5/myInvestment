from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.models.investment_event import BuyEvent, SellEvent
from domain.models.money import Money
from domain.models.quantity import Quantity


@pytest.fixture
def buy() -> BuyEvent:
    return BuyEvent(
        id=uuid4(),
        account_id=uuid4(),
        event_date=date(2027, 1, 10),
        recorded_at=datetime(2027, 1, 10, 9, 0, 1, tzinfo=UTC),
        fee=Money(Decimal("2"), "EUR"),
        asset_id=uuid4(),
        quantity=Quantity(Decimal("2")),
        unit_price=Money(Decimal("10"), "EUR"),
    )


@pytest.fixture
def sale(buy: BuyEvent) -> SellEvent:
    return SellEvent(
        id=uuid4(),
        account_id=buy.account_id,
        asset_id=buy.asset_id,
        event_date=date(2027, 2, 1),
        recorded_at=datetime(2027, 2, 1, 10, 0, tzinfo=UTC),
        fee=Money(Decimal("1"), "EUR"),
        quantity=Quantity(Decimal("1")),
        unit_price=Money(Decimal("15"), "EUR"),
    )
