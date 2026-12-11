from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from domain.exceptions import InvalidPositionError
from domain.models.money import Money
from domain.models.quantity import Quantity


@dataclass(frozen=True, slots=True, kw_only=True)
class Position:
    """Units held of one asset in one broker account and their acquisition cost."""

    account_id: UUID
    asset_id: UUID
    quantity: Quantity
    remaining_cost: Money
    average_cost_basis: Money

    def __post_init__(self) -> None:
        for field_name, identifier in (
            ("account_id", self.account_id),
            ("asset_id", self.asset_id),
        ):
            if not isinstance(identifier, UUID) or identifier.version != 4:
                raise InvalidPositionError(f"{field_name} must be a UUID version 4.")

        if not isinstance(self.quantity, Quantity):
            raise InvalidPositionError("quantity must be a Quantity instance.")

        for field_name, amount in (
            ("remaining_cost", self.remaining_cost),
            ("average_cost_basis", self.average_cost_basis),
        ):
            if not isinstance(amount, Money):
                raise InvalidPositionError(f"{field_name} must be a Money instance.")
            if amount.amount < Decimal("0"):
                raise InvalidPositionError(f"{field_name} cannot be negative.")

        if self.average_cost_basis.currency != self.remaining_cost.currency:
            raise InvalidPositionError("Both costs must use the same currency.")

        is_closed = self.quantity.units == Decimal("0")
        for field_name, amount in (
            ("remaining_cost", self.remaining_cost),
            ("average_cost_basis", self.average_cost_basis),
        ):
            cost_is_zero = amount.amount == Decimal("0")
            if is_closed and not cost_is_zero:
                raise InvalidPositionError(f"A closed position cannot keep {field_name}.")
            if not is_closed and cost_is_zero:
                raise InvalidPositionError(f"A position with units must keep {field_name}.")

    @property
    def average_cost(self) -> Money | None:
        """Moving weighted average cost per unit held (ADR-006). None when closed."""
        if self.quantity.units == Decimal("0"):
            return None
        return self.average_cost_basis / self.quantity.units
