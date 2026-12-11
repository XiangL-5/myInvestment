from dataclasses import dataclass, replace
from datetime import date, datetime
from uuid import UUID, uuid4

from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import BuyEvent, InvestmentEvent, SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.position import Position
from domain.services.fifo import allocate_sale, apply_result


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryReplay:
    """Lots and allocations obtained by replaying an event history."""

    lots: tuple[AcquisitionLot, ...]
    allocations: tuple[LotAllocation, ...]


def replay_history(events: list[InvestmentEvent]) -> HistoryReplay:
    """Rebuild all the registers like acquisition lot and lot allocation
    by processing events in order of time"""
    lots: list[AcquisitionLot] = []
    allocations: list[LotAllocation] = []

    for event in sorted(events, key=_history_order):
        if isinstance(event, BuyEvent):
            lots.append(AcquisitionLot.from_buy(event, lot_id=uuid4()))
        elif isinstance(event, SellEvent):
            result = allocate_sale(event, lots)
            lots = apply_result(lots, result)
            allocations.extend(result.allocations)

    return HistoryReplay(lots=tuple(lots), allocations=tuple(allocations))


def build_positions(lots: list[AcquisitionLot]) -> list[Position]:
    """Add up the lots of each (account id, asset id) pair, closed positions included."""
    positions: dict[tuple[UUID, UUID], Position] = {}
    for lot in lots:
        key = (lot.account_id, lot.asset_id)
        if key not in positions:
            positions[key] = Position(
                account_id=lot.account_id,
                asset_id=lot.asset_id,
                quantity=lot.remaining_quantity,
                remaining_cost=lot.remaining_cost,
            )
        else:
            current = positions[key]
            positions[key] = replace(
                current,
                quantity=current.quantity + lot.remaining_quantity,
                remaining_cost=current.remaining_cost + lot.remaining_cost,
            )
    return list(positions.values())


def _history_order(event: InvestmentEvent) -> tuple[date, datetime, UUID]:
    return (event.event_date, event.recorded_at, event.id)
