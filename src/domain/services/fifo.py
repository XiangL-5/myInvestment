from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from domain.models.actquisition_lot import AcquisitionLot
from domain.models.investment_event import SellEvent
from domain.models.quantity import Quantity

_ZERO = Quantity(Decimal("0"))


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
