from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent, InvestmentEvent, SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.position import Position
from domain.models.quantity import Quantity
from domain.models.realized_result import RealizedResult
from domain.services.average_cost import basis_after_sale
from domain.services.fifo import allocate_sale, apply_result
from domain.services.realized_result import calculate_realized_result

PositionKey = tuple[UUID, UUID]


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryReplay:
    """Lots and allocations obtained by replaying an event history."""

    lots: tuple[AcquisitionLot, ...]
    allocations: tuple[LotAllocation, ...]
    positions: tuple[Position, ...]
    realized_results: tuple[RealizedResult, ...]


def replay_history(events: list[InvestmentEvent]) -> HistoryReplay:
    """Rebuild all the registers like acquisition lot and lot allocation
    by processing events in order of time"""
    lots: list[AcquisitionLot] = []
    allocations: list[LotAllocation] = []
    average_bases: dict[PositionKey, Money] = {}
    realized_results: list[RealizedResult] = []
    for event in sorted(events, key=_history_order):
        if isinstance(event, BuyEvent):
            key = (event.account_id, event.asset_id)
            lots.append(AcquisitionLot.from_buy(event, lot_id=uuid4()))
            zero = Money(Decimal("0"), event.unit_price.currency)
            average_bases[key] = average_bases.get(key, zero) + event.total_cost()

        elif isinstance(event, SellEvent):
            key = (event.account_id, event.asset_id)
            result = allocate_sale(event, lots)
            units_held = _units_held(lots, key)
            lots = apply_result(lots, result)
            allocations.extend(result.allocations)
            average_bases[key] = basis_after_sale(average_bases[key], units_held, event.quantity)
            realized_results.append(calculate_realized_result(event, result.allocations))
    return HistoryReplay(
        lots=tuple(lots),
        allocations=tuple(allocations),
        positions=tuple(_build_positions(lots=lots, average_bases=average_bases)),
        realized_results=tuple(realized_results),
    )


def _units_held(lots: list[AcquisitionLot], key: PositionKey) -> Quantity:
    held = Quantity(Decimal("0"))
    for lot in lots:
        if (lot.account_id, lot.asset_id) == key:
            held += lot.remaining_quantity

    return held


def _build_positions(
    lots: list[AcquisitionLot], average_bases: dict[PositionKey, Money]
) -> list[Position]:

    quantities: dict[PositionKey, Quantity] = {}
    costs: dict[PositionKey, Money] = {}

    for lot in lots:
        key = (lot.account_id, lot.asset_id)
        if key not in quantities:
            quantities[key] = lot.remaining_quantity
            costs[key] = lot.remaining_cost
        else:
            quantities[key] = quantities[key] + lot.remaining_quantity
            costs[key] = costs[key] + lot.remaining_cost

    positions: list[Position] = []

    for key in quantities:
        account_id, asset_id = key
        positions.append(
            Position(
                account_id=account_id,
                asset_id=asset_id,
                quantity=quantities[key],
                remaining_cost=costs[key],
                average_cost_basis=average_bases[key],
            )
        )

    return positions


def _history_order(event: InvestmentEvent) -> tuple[date, datetime, UUID]:
    return (event.event_date, event.recorded_at, event.id)
