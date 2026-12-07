from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from domain.services.positions import build_positions, replay_history

from domain.exceptions import InsufficientUnitsError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import (
    BuyEvent,
    DividendEvent,
    InvestmentEvent,
    SellEvent,
)
from domain.models.money import Money
from domain.models.quantity import Quantity


def eur(amount: str) -> Money:
    return Money(Decimal(amount), "EUR")


def units(amount: str) -> Quantity:
    return Quantity(Decimal(amount))


def bought(buy: BuyEvent, *, quantity: str, price: str, on: date, hour: int = 9) -> BuyEvent:
    return replace(
        buy,
        id=uuid4(),
        quantity=units(quantity),
        unit_price=eur(price),
        fee=eur("0"),
        event_date=on,
        recorded_at=datetime(on.year, on.month, on.day, hour, 0, tzinfo=UTC),
    )


def sold(sale: SellEvent, *, quantity: str, on: date, hour: int = 10) -> SellEvent:
    return replace(
        sale,
        id=uuid4(),
        quantity=units(quantity),
        fee=eur("0"),
        event_date=on,
        recorded_at=datetime(on.year, on.month, on.day, hour, 0, tzinfo=UTC),
    )


# --- build_positions ---


def test_adds_up_lots_of_the_same_account_and_asset(buy: BuyEvent) -> None:
    first = AcquisitionLot.from_buy(
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)), lot_id=uuid4()
    )
    second = AcquisitionLot.from_buy(
        bought(buy, quantity="5", price="12", on=date(2027, 1, 2)), lot_id=uuid4()
    )

    positions = build_positions([first, second])

    assert len(positions) == 1
    assert positions[0].account_id == buy.account_id
    assert positions[0].asset_id == buy.asset_id
    assert positions[0].quantity == units("15")
    assert positions[0].remaining_cost == eur("160")


def test_keeps_each_broker_in_its_own_position(buy: BuyEvent) -> None:
    in_a = AcquisitionLot.from_buy(
        bought(buy, quantity="1", price="10", on=date(2027, 1, 1)), lot_id=uuid4()
    )
    in_b = replace(in_a, id=uuid4(), account_id=uuid4())

    positions = build_positions([in_a, in_b])

    assert len(positions) == 2
    assert positions[0].account_id == in_a.account_id
    assert positions[1].account_id == in_b.account_id


def test_keeps_each_asset_in_its_own_position(buy: BuyEvent) -> None:
    stock = AcquisitionLot.from_buy(
        bought(buy, quantity="1", price="10", on=date(2027, 1, 1)), lot_id=uuid4()
    )
    etf = replace(stock, id=uuid4(), asset_id=uuid4())

    assert len(build_positions([stock, etf])) == 2


def test_closed_position_is_kept_with_zero(buy: BuyEvent) -> None:
    lot = AcquisitionLot.from_buy(
        bought(buy, quantity="1", price="10", on=date(2027, 1, 1)), lot_id=uuid4()
    )
    exhausted = replace(lot, remaining_quantity=units("0"), remaining_cost=eur("0"))

    positions = build_positions([exhausted])

    assert positions[0].quantity == units("0")
    assert positions[0].remaining_cost == eur("0")


# --- replay_history ---


def test_spec_10_2_buy_10_buy_5_sell_4(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="5", price="12", on=date(2027, 1, 2)),
        sold(sale, quantity="4", on=date(2027, 2, 1)),
    ]

    replay = replay_history(events)
    positions = build_positions(list(replay.lots))

    assert len(replay.allocations) == 1
    assert replay.allocations[0].quantity == units("4")
    assert positions[0].quantity == units("11")
    assert positions[0].remaining_cost == eur("120")


def test_input_order_does_not_matter(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        sold(sale, quantity="4", on=date(2027, 2, 1)),
        bought(buy, quantity="5", price="12", on=date(2027, 1, 2)),
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
    ]

    positions = build_positions(list(replay_history(events).lots))

    assert positions[0].quantity == units("11")
    assert positions[0].remaining_cost == eur("120")


def test_replaying_twice_gives_the_same_positions(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="3", price="3", on=date(2027, 1, 1)),
        sold(sale, quantity="1", on=date(2027, 2, 1)),
        sold(sale, quantity="1", on=date(2027, 2, 2)),
    ]

    first_run = build_positions(list(replay_history(events).lots))
    second_run = build_positions(list(replay_history(events).lots))

    assert first_run == second_run


def test_events_that_do_not_change_units_are_ignored(buy: BuyEvent, sale: SellEvent) -> None:
    dividend = DividendEvent(
        id=uuid4(),
        account_id=buy.account_id,
        asset_id=buy.asset_id,
        event_date=date(2027, 1, 15),
        recorded_at=datetime(2027, 1, 15, 9, 0, tzinfo=UTC),
        fee=eur("0"),
        gross_amount=eur("5"),
    )
    events: list[InvestmentEvent] = [
        bought(buy, quantity="2", price="10", on=date(2027, 1, 1)),
        dividend,
    ]

    replay = replay_history(events)

    assert len(replay.lots) == 1
    assert replay.allocations == ()


def test_full_sale_leaves_a_closed_position(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="2", price="10", on=date(2027, 1, 1)),
        sold(sale, quantity="2", on=date(2027, 2, 1)),
    ]

    positions = build_positions(list(replay_history(events).lots))

    assert positions[0].quantity == units("0")
    assert positions[0].remaining_cost == eur("0")


def test_same_day_sale_registered_before_buy_is_rejected(buy: BuyEvent, sale: SellEvent) -> None:
    # ADR-005: dentro del mismo día manda el orden de registro
    day = date(2027, 1, 10)
    events: list[InvestmentEvent] = [
        sold(sale, quantity="1", on=day, hour=9),
        bought(buy, quantity="5", price="10", on=day, hour=11),
    ]

    with pytest.raises(InsufficientUnitsError):
        replay_history(events)


def test_backdated_buy_takes_over_the_sale(buy: BuyEvent, sale: SellEvent) -> None:
    # ADR-005: la compra olvidada (5 de enero) se registró después de la venta
    later_buy = bought(buy, quantity="5", price="10", on=date(2027, 1, 20))
    the_sale = sold(sale, quantity="3", on=date(2027, 2, 1))
    forgotten = bought(buy, quantity="5", price="8", on=date(2027, 1, 5))
    forgotten = replace(forgotten, recorded_at=datetime(2027, 2, 10, 9, 0, tzinfo=UTC))

    replay = replay_history([later_buy, the_sale, forgotten])

    forgotten_lot = replay.lots[0]
    assert forgotten_lot.origin_event_id == forgotten.id
    assert replay.allocations[0].acquisition_lot_id == forgotten_lot.id
    assert build_positions(list(replay.lots))[0].remaining_cost == eur("66")


def test_spec_8_5_positions_per_broker(buy: BuyEvent, sale: SellEvent) -> None:
    broker_b = uuid4()
    events: list[InvestmentEvent] = [
        replace(bought(buy, quantity="10", price="8", on=date(2027, 1, 1)), account_id=broker_b),
        replace(bought(buy, quantity="2", price="10", on=date(2027, 1, 10)), fee=eur("2")),
        bought(buy, quantity="3", price="12", on=date(2027, 1, 20)),
        replace(sold(sale, quantity="4", on=date(2027, 2, 1)), unit_price=eur("15"), fee=eur("1")),
    ]

    positions = build_positions(list(replay_history(events).lots))

    in_b, in_a = positions
    assert in_a.account_id == buy.account_id
    assert in_a.quantity == units("1")
    assert in_a.remaining_cost == eur("12")
    assert in_b.account_id == broker_b
    assert in_b.quantity == units("10")
