from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from domain.exceptions import CurrencyMismatchError, InsufficientUnitsError, InvalidQuantityError
from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.quantity import Quantity

_ZERO = Quantity(Decimal("0"))


@dataclass(frozen=True, slots=True, kw_only=True)
class FifoAllocationResult:
    """Temporary class, store sell event FIFO result"""

    allocations: tuple[LotAllocation, ...]
    updated_lots: tuple[AcquisitionLot, ...]


def allocate_sale(sale: SellEvent, lots: list[AcquisitionLot]) -> FifoAllocationResult:
    """Split a sale among the eligible lots of its account and asset, oldest first."""
    eligible = select_eligible_lots(sale, lots)
    _check_currency(sale, eligible)
    _check_available_units(sale, eligible)

    allocations: list[LotAllocation] = []
    updated_lots: list[AcquisitionLot] = []
    pending = sale.quantity

    for lot in eligible:
        if pending == _ZERO:
            break
        units = min(pending, lot.remaining_quantity)
        cost = allocated_cost_for(lot, units)

        allocations.append(
            LotAllocation(
                id=uuid4(),
                sale_event_id=sale.id,
                acquisition_lot_id=lot.id,
                quantity=units,
                allocated_acquisition_cost=cost,
            )
        )
        updated_lots.append(lot_after_consumption(lot, units))
        pending = pending - units

    return FifoAllocationResult(
        allocations=tuple(allocations),
        updated_lots=tuple(updated_lots),
    )


def select_eligible_lots(sale: SellEvent, lots: list[AcquisitionLot]) -> list[AcquisitionLot]:
    """Return the lots that the sale may return, in FIFO order"""
    eligible: list[AcquisitionLot] = []

    for lot in lots:
        if lot.account_id != sale.account_id:
            continue
        if lot.asset_id != sale.asset_id:
            continue
        if lot.acquisition_date > sale.event_date:
            continue
        if lot.remaining_quantity <= _ZERO:
            continue
        eligible.append(lot)

    eligible.sort(key=_fifo_order)
    return eligible


def _fifo_order(lot: AcquisitionLot) -> tuple[date, datetime, UUID]:
    return (lot.acquisition_date, lot.recorded_at, lot.id)


def allocated_cost_for(lot: AcquisitionLot, units: Quantity) -> Money:
    _check_units(lot, units)
    if units == lot.remaining_quantity:
        return lot.remaining_cost
    return lot.unit_acquisition_cost * units.units


def lot_after_consumption(lot: AcquisitionLot, units: Quantity) -> AcquisitionLot:
    """return a copy of lot with remaning_units modificated"""
    cost = allocated_cost_for(lot, units)
    return replace(
        lot,
        remaining_quantity=lot.remaining_quantity - units,
        remaining_cost=lot.remaining_cost - cost,
    )


def _check_units(lot: AcquisitionLot, units: Quantity) -> None:
    if units <= _ZERO:
        raise InvalidQuantityError("Units to consume must be positive.")
    if lot.remaining_quantity < units:
        raise InsufficientUnitsError("The lot does not have enough remaining units.")


def _check_currency(sale: SellEvent, lots: list[AcquisitionLot]) -> None:
    for lot in lots:
        if lot.acquisition_cost.currency != sale.unit_price.currency:
            raise CurrencyMismatchError("The sale and its lots must use the same currency.")


def _check_available_units(sale: SellEvent, lots: list[AcquisitionLot]) -> None:
    available = _ZERO
    for lot in lots:
        available = available + lot.remaining_quantity
    if available < sale.quantity:
        raise InsufficientUnitsError("The account does not hold enough units for this sale.")


def apply_result(lots: list[AcquisitionLot], result: FifoAllocationResult) -> list[AcquisitionLot]:
    new_lots: list[AcquisitionLot] = []

    for lot in lots:
        current = lot
        for updated in result.updated_lots:
            if updated.id == lot.id:
                current = updated
        new_lots.append(current)

    return new_lots
