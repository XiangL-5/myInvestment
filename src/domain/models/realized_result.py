from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from domain.exceptions import InvalidRealizedResultError
from domain.models.money import Money


@dataclass(frozen=True, slots=True, kw_only=True)
class RealizedResult:
    """Net proceeds of one sale and the FIFO acquisition cost of the units it sold."""

    sale_event_id: UUID
    net_proceeds: Money
    allocated_cost: Money

    def __post_init__(self) -> None:
        if not isinstance(self.sale_event_id, UUID) or self.sale_event_id.version != 4:
            raise InvalidRealizedResultError("sale_event_id must be a UUID version 4.")

        for field_name, amount in (
            ("net_proceeds", self.net_proceeds),
            ("allocated_cost", self.allocated_cost),
        ):
            if not isinstance(amount, Money):
                raise InvalidRealizedResultError(f"{field_name} must be a Money instance.")

        if self.allocated_cost.amount < Decimal("0"):
            raise InvalidRealizedResultError("allocated_cost cannot be negative.")
        if self.net_proceeds.currency != self.allocated_cost.currency:
            raise InvalidRealizedResultError("Both amounts must use the same currency.")

    @property
    def gain(self) -> Money:
        """Realized gain (positive) or loss (negative) of the sale."""
        return self.net_proceeds - self.allocated_cost
