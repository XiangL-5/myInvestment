from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from domain.exceptions import InvalidInvestmentEventError
from domain.models.investment_event import BuyEvent


def test_stores_recorded_at(buy: BuyEvent) -> None:
    assert buy.recorded_at == datetime(2027, 1, 10, 9, 0, 1, tzinfo=UTC)


def test_rejects_recorded_at_without_timezone(buy: BuyEvent) -> None:
    with pytest.raises(InvalidInvestmentEventError):
        replace(buy, recorded_at=datetime(2027, 1, 10, 9, 0, 1))


def test_rejects_recorded_at_outside_utc(buy: BuyEvent) -> None:
    spain_winter = timezone(timedelta(hours=1))
    with pytest.raises(InvalidInvestmentEventError):
        replace(buy, recorded_at=datetime(2027, 1, 10, 10, 0, 1, tzinfo=spain_winter))


def test_rejects_recorded_at_that_is_only_a_date(buy: BuyEvent) -> None:
    with pytest.raises(InvalidInvestmentEventError):
        replace(buy, recorded_at=date(2027, 1, 10))  # type: ignore[arg-type]
