from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent, SellEvent
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.fifo import select_eligible_lots


def lot_from(buy: BuyEvent, event_date: date, recorded_at: datetime) -> AcquisitionLot:
    purchase = replace(buy, id=uuid4(), event_date=event_date, recorded_at=recorded_at)
    return AcquisitionLot.from_buy(purchase, lot_id=uuid4())


def test_keep_lot_of_same_account_and_asset(buy: BuyEvent, sale: SellEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())
    assert select_eligible_lots(sale, [lot]) == [lot]


def test_ignores_older_lot_from_another_account(buy: BuyEvent, sale: SellEvent) -> None:
    own_lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())
    older = lot_from(buy, date(2026, 6, 1), datetime(2026, 6, 1, 9, 0, tzinfo=UTC))
    other_broker_lot = replace(older, account_id=uuid4())

    assert select_eligible_lots(sale, [other_broker_lot, own_lot]) == [own_lot]


def test_ignores_lot_of_another_asset(buy: BuyEvent, sale: SellEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())
    other_asset_lot = replace(lot, asset_id=uuid4())

    assert select_eligible_lots(sale, [other_asset_lot]) == []


def test_ignores_lot_bought_after_the_sale(buy: BuyEvent, sale: SellEvent) -> None:
    late = lot_from(buy, date(2027, 3, 1), datetime(2027, 3, 1, 9, 0, tzinfo=UTC))

    assert select_eligible_lots(sale, [late]) == []


def test_accepts_lot_bought_on_the_sale_date(buy: BuyEvent, sale: SellEvent) -> None:
    same_day = lot_from(buy, sale.event_date, datetime(2027, 2, 1, 9, 0, tzinfo=UTC))

    assert select_eligible_lots(sale, [same_day]) == [same_day]


def test_ignores_depleted_lot(buy: BuyEvent, sale: SellEvent) -> None:
    lot = AcquisitionLot.from_buy(buy, lot_id=uuid4())
    depleted = replace(
        lot,
        remaining_quantity=Quantity(Decimal("0")),
        remaining_cost=Money(Decimal("0"), "EUR"),
    )
    assert select_eligible_lots(sale, [depleted]) == []


def test_economic_date_wins_over_recorded_at(buy: BuyEvent, sale: SellEvent) -> None:
    # La compra antigua se registró tarde; aun así va primero.
    older = lot_from(buy, date(2027, 1, 5), datetime(2027, 1, 20, 9, 0, tzinfo=UTC))
    newer = lot_from(buy, date(2027, 1, 10), datetime(2027, 1, 10, 9, 0, tzinfo=UTC))

    assert select_eligible_lots(sale, [newer, older]) == [older, newer]


def test_same_date_is_ordered_by_recorded_at(buy: BuyEvent, sale: SellEvent) -> None:
    day = date(2027, 1, 10)
    morning = lot_from(buy, day, datetime(2027, 1, 10, 9, 0, tzinfo=UTC))
    afternoon = lot_from(buy, day, datetime(2027, 1, 10, 16, 0, tzinfo=UTC))

    assert select_eligible_lots(sale, [afternoon, morning]) == [morning, afternoon]


def test_full_tie_is_ordered_by_lot_id(buy: BuyEvent, sale: SellEvent) -> None:
    moment = datetime(2027, 1, 10, 9, 0, tzinfo=UTC)
    first = lot_from(buy, date(2027, 1, 10), moment)
    second = lot_from(buy, date(2027, 1, 10), moment)

    result = select_eligible_lots(sale, [first, second])

    assert result[0].id < result[1].id


def test_does_not_reorder_the_input_list(buy: BuyEvent, sale: SellEvent) -> None:
    older = lot_from(buy, date(2027, 1, 5), datetime(2027, 1, 5, 9, 0, tzinfo=UTC))
    newer = lot_from(buy, date(2027, 1, 10), datetime(2027, 1, 10, 9, 0, tzinfo=UTC))
    lots = [newer, older]

    select_eligible_lots(sale, lots)

    assert lots == [newer, older]
