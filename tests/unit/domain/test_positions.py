from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from domain.exceptions import InsufficientUnitsError
from domain.models.investment_event import (
    BuyEvent,
    DepositEvent,
    DividendEvent,
    InvestmentEvent,
    SellEvent,
)
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.services.positions import replay_history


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


# --- Agrupación por cuenta y activo ---


def test_adds_up_purchases_of_the_same_account_and_asset(buy: BuyEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="10", price="20", on=date(2027, 1, 15)),
    ]

    positions = replay_history(events).positions

    assert len(positions) == 1
    assert positions[0].quantity == units("20")
    assert positions[0].remaining_cost == eur("300")
    assert positions[0].average_cost == eur("15")


def test_keeps_each_broker_in_its_own_position(buy: BuyEvent) -> None:
    in_a = bought(buy, quantity="2", price="10", on=date(2027, 1, 1))
    in_b = replace(bought(buy, quantity="1", price="30", on=date(2027, 1, 2)), account_id=uuid4())

    positions = replay_history([in_a, in_b]).positions

    assert len(positions) == 2
    assert positions[0].average_cost == eur("10")
    assert positions[1].average_cost == eur("30")


def test_keeps_each_asset_in_its_own_position(buy: BuyEvent) -> None:
    stock = bought(buy, quantity="1", price="10", on=date(2027, 1, 1))
    etf = replace(bought(buy, quantity="1", price="50", on=date(2027, 1, 2)), asset_id=uuid4())

    assert len(replay_history([stock, etf]).positions) == 2


# --- Coste medio ponderado móvil (ADR-006) ---


def test_spec_7_3_fifo_cost_and_average_cost_differ_after_a_sale(
    buy: BuyEvent, sale: SellEvent
) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="10", price="20", on=date(2027, 1, 15)),
        sold(sale, quantity="12", on=date(2027, 2, 1)),
    ]

    position = replay_history(events).positions[0]

    assert position.quantity == units("8")
    assert position.remaining_cost == eur("160")
    assert position.average_cost_basis == eur("120")
    assert position.average_cost == eur("15")


def test_a_new_purchase_moves_the_average(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="10", price="20", on=date(2027, 1, 15)),
        sold(sale, quantity="12", on=date(2027, 2, 1)),
        bought(buy, quantity="8", price="25", on=date(2027, 2, 10)),
    ]

    position = replay_history(events).positions[0]

    # 8 x 15 € + 8 x 25 € = 320 € para 16 unidades
    assert position.average_cost == eur("20")


def test_reopened_position_starts_a_new_average(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="2", price="10", on=date(2027, 1, 1)),
        sold(sale, quantity="2", on=date(2027, 2, 1)),
        bought(buy, quantity="1", price="30", on=date(2027, 3, 1)),
    ]

    assert replay_history(events).positions[0].average_cost == eur("30")


def test_full_sale_leaves_a_closed_position(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="2", price="10", on=date(2027, 1, 1)),
        sold(sale, quantity="2", on=date(2027, 2, 1)),
    ]

    position = replay_history(events).positions[0]

    assert position.quantity == units("0")
    assert position.remaining_cost == eur("0")
    assert position.average_cost_basis == eur("0")
    assert position.average_cost is None


# --- Reproducción del historial (ADR-005) ---


def test_spec_10_2_buy_10_buy_5_sell_4(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="5", price="12", on=date(2027, 1, 2)),
        sold(sale, quantity="4", on=date(2027, 2, 1)),
    ]

    replay = replay_history(events)

    assert len(replay.allocations) == 1
    assert replay.allocations[0].quantity == units("4")
    assert replay.positions[0].quantity == units("11")
    assert replay.positions[0].remaining_cost == eur("120")


def test_input_order_does_not_matter(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        sold(sale, quantity="12", on=date(2027, 2, 1)),
        bought(buy, quantity="10", price="20", on=date(2027, 1, 15)),
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
    ]

    position = replay_history(events).positions[0]

    assert position.remaining_cost == eur("160")
    assert position.average_cost == eur("15")


def test_replaying_twice_gives_the_same_positions(buy: BuyEvent, sale: SellEvent) -> None:
    events: list[InvestmentEvent] = [
        bought(buy, quantity="3", price="3", on=date(2027, 1, 1)),
        sold(sale, quantity="1", on=date(2027, 2, 1)),
        sold(sale, quantity="1", on=date(2027, 2, 2)),
    ]

    assert replay_history(events).positions == replay_history(events).positions


def test_events_that_do_not_change_units_are_ignored(buy: BuyEvent) -> None:
    dividend = DividendEvent(
        id=uuid4(),
        account_id=buy.account_id,
        asset_id=buy.asset_id,
        event_date=date(2027, 1, 15),
        recorded_at=datetime(2027, 1, 15, 9, 0, tzinfo=UTC),
        fee=eur("0"),
        gross_amount=eur("5"),
    )
    deposit = DepositEvent(
        id=uuid4(),
        account_id=buy.account_id,
        event_date=date(2027, 1, 20),
        recorded_at=datetime(2027, 1, 20, 9, 0, tzinfo=UTC),
        fee=eur("0"),
        amount=eur("100"),
    )
    events: list[InvestmentEvent] = [
        bought(buy, quantity="2", price="10", on=date(2027, 1, 1)),
        dividend,
        deposit,
    ]

    replay = replay_history(events)

    assert len(replay.lots) == 1
    assert replay.allocations == ()
    assert replay.positions[0].average_cost == eur("10")


def test_same_day_sale_registered_before_buy_is_rejected(buy: BuyEvent, sale: SellEvent) -> None:
    day = date(2027, 1, 10)
    events: list[InvestmentEvent] = [
        sold(sale, quantity="1", on=day, hour=9),
        bought(buy, quantity="5", price="10", on=day, hour=11),
    ]

    with pytest.raises(InsufficientUnitsError):
        replay_history(events)


def test_backdated_buy_takes_over_the_sale(buy: BuyEvent, sale: SellEvent) -> None:
    later_buy = bought(buy, quantity="5", price="10", on=date(2027, 1, 20))
    the_sale = sold(sale, quantity="3", on=date(2027, 2, 1))
    forgotten = bought(buy, quantity="5", price="8", on=date(2027, 1, 5))
    forgotten = replace(forgotten, recorded_at=datetime(2027, 2, 10, 9, 0, tzinfo=UTC))

    replay = replay_history([later_buy, the_sale, forgotten])

    forgotten_lot = replay.lots[0]
    assert forgotten_lot.origin_event_id == forgotten.id
    assert replay.allocations[0].acquisition_lot_id == forgotten_lot.id
    assert replay.positions[0].remaining_cost == eur("66")


def test_spec_8_5_positions_per_broker(buy: BuyEvent, sale: SellEvent) -> None:
    broker_b = uuid4()
    events: list[InvestmentEvent] = [
        replace(bought(buy, quantity="10", price="8", on=date(2027, 1, 1)), account_id=broker_b),
        replace(bought(buy, quantity="2", price="10", on=date(2027, 1, 10)), fee=eur("2")),
        bought(buy, quantity="3", price="12", on=date(2027, 1, 20)),
        replace(sold(sale, quantity="4", on=date(2027, 2, 1)), unit_price=eur("15"), fee=eur("1")),
    ]

    in_b, in_a = replay_history(events).positions

    assert in_a.account_id == buy.account_id
    assert in_a.quantity == units("1")
    assert in_a.remaining_cost == eur("12")
    assert in_b.account_id == broker_b
    assert in_b.quantity == units("10")
    assert in_b.average_cost == eur("8")


# --- Resultados realizados (paso 2.6) ---


def test_replay_gives_one_realized_result_per_sale_in_order(buy: BuyEvent, sale: SellEvent) -> None:
    first_sale = replace(sold(sale, quantity="12", on=date(2027, 2, 1)), unit_price=eur("25"))
    second_sale = replace(sold(sale, quantity="8", on=date(2027, 3, 1)), unit_price=eur("18"))
    events: list[InvestmentEvent] = [
        second_sale,
        bought(buy, quantity="10", price="10", on=date(2027, 1, 1)),
        bought(buy, quantity="10", price="20", on=date(2027, 1, 15)),
        first_sale,
    ]

    first, second = replay_history(events).realized_results

    # Especificación 8.2: 300 € - 140 € = 160 €; después 8 x 18 € - 8 x 20 € = -16 €
    assert first.sale_event_id == first_sale.id
    assert first.gain == eur("160")
    assert second.sale_event_id == second_sale.id
    assert second.gain == eur("-16")


def test_history_without_sales_has_no_realized_results(buy: BuyEvent) -> None:
    events: list[InvestmentEvent] = [bought(buy, quantity="2", price="10", on=date(2027, 1, 1))]

    assert replay_history(events).realized_results == ()


def test_backdated_buy_changes_the_realized_result(buy: BuyEvent, sale: SellEvent) -> None:
    later_buy = bought(buy, quantity="5", price="10", on=date(2027, 1, 20))
    the_sale = replace(sold(sale, quantity="3", on=date(2027, 2, 1)), unit_price=eur("12"))
    forgotten = bought(buy, quantity="5", price="8", on=date(2027, 1, 5))
    forgotten = replace(forgotten, recorded_at=datetime(2027, 2, 10, 9, 0, tzinfo=UTC))

    before = replay_history([later_buy, the_sale]).realized_results[0]
    after = replay_history([later_buy, the_sale, forgotten]).realized_results[0]

    # 36 € - 30 € = 6 € con el lote de 10 €; 36 € - 24 € = 12 € con el lote olvidado de 8 €
    assert before.gain == eur("6")
    assert after.gain == eur("12")
