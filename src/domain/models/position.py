from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from domain.exceptions import InvalidPositionError
from domain.models.money import Money
from domain.models.quantity import Quantity


@dataclass(frozen=True, slots=True, kw_only=True)
class Position:
    """Units and pending acquisition cost of one asset in one broker account."""

    account_id: UUID
    asset_id: UUID
    quantity: Quantity
    remaining_cost: Money

    def __post_init__(self) -> None:
        for field_name, identifier in (
            ("account_id", self.account_id),
            ("asset_id", self.asset_id),
        ):
            if not isinstance(identifier, UUID) or identifier.version != 4:
                raise InvalidPositionError(f"{field_name} must be a UUID version 4.")

        if not isinstance(self.quantity, Quantity):
            raise InvalidPositionError("quantity must be a Quantity instance.")
        if not isinstance(self.remaining_cost, Money):
            raise InvalidPositionError("remaining_cost must be a Money instance.")
        if self.remaining_cost.amount < Decimal("0"):
            raise InvalidPositionError("remaining_cost cannot be negative.")

        is_closed = self.quantity.units == Decimal("0")
        cost_is_zero = self.remaining_cost.amount == Decimal("0")
        if is_closed and not cost_is_zero:
            raise InvalidPositionError("A closed position cannot keep any cost.")
        if not is_closed and cost_is_zero:
            raise InvalidPositionError("A position with units must keep some cost.")
