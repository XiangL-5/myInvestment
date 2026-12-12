from collections.abc import Sequence
from decimal import Decimal

from domain.exceptions import InvalidRealizedResultError
from domain.models.investment_event import SellEvent
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.quantity import Quantity
from domain.models.realized_result import RealizedResult


def total_allocated_cost(allocations: Sequence[LotAllocation]) -> Money:
    """Sum of the acquisition costs of the allocations. They must not be empty."""
    if not allocations:
        raise InvalidRealizedResultError("A sale needs at least one allocation.")

    total = allocations[0].allocated_acquisition_cost
    for allocation in allocations[1:]:
        total = total + allocation.allocated_acquisition_cost
    return total


def calculate_realized_result(
    sale: SellEvent, allocations: Sequence[LotAllocation]
) -> RealizedResult:
    """Realized result = net proceeds of the sale - cost of its FIFO allocations (spec 12.4)."""
    _check_allocations_belong_to(sale, allocations)
    _check_allocations_cover(sale, allocations)

    return RealizedResult(
        sale_event_id=sale.id,
        net_proceeds=sale.net_proceeds(),
        allocated_cost=total_allocated_cost(allocations),
    )


def _check_allocations_belong_to(sale: SellEvent, allocations: Sequence[LotAllocation]) -> None:
    for allocation in allocations:
        if allocation.sale_event_id != sale.id:
            raise InvalidRealizedResultError("Every allocation must belong to the sale.")


def _check_allocations_cover(sale: SellEvent, allocations: Sequence[LotAllocation]) -> None:
    allocated_units = Quantity(Decimal("0"))
    for allocation in allocations:
        allocated_units = allocated_units + allocation.quantity
    if allocated_units != sale.quantity:
        raise InvalidRealizedResultError("The allocations must cover exactly the units sold.")
