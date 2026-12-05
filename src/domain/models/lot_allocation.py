from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from domain.exceptions import InvalidLotAllocationError
from domain.models.money import Money
from domain.models.quantity import Quantity


@dataclass(frozen=True, slots=True, kw_only=True)
class LotAllocation:
    id: UUID
    sale_event_id: UUID
    acquisition_lot_id: UUID
    quantity: Quantity
    allocated_acquisition_cost: Money

    def __post_init__(self) -> None:
        for field_name, value in (
            ("id", self.id),
            ("sale_event_id", self.sale_event_id),
            ("acquisition_lot_id", self.acquisition_lot_id),
        ):
            if not isinstance(value, UUID) or value.version != 4:
                raise InvalidLotAllocationError(f"{field_name} must be a UUID version 4.")

        zero = Decimal("0")
        if not isinstance(self.quantity, Quantity):
            raise InvalidLotAllocationError("quantity must be a Quantity instance.")
        if self.quantity.units <= zero:
            raise InvalidLotAllocationError("quantity must be positive.")

        if not isinstance(self.allocated_acquisition_cost, Money):
            raise InvalidLotAllocationError("allocated_acquisition_cost must be a Money instance.")
        if self.allocated_acquisition_cost.amount < zero:
            raise InvalidLotAllocationError("allocated_acquisition_cost cannot be negative.")
