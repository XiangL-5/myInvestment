from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from domain._datetime_rule import is_utc_datetime
from domain.exceptions import InvalidAcquisitionLotError
from domain.models.investment_event import BuyEvent
from domain.models.money import Money
from domain.models.quantity import Quantity


@dataclass(frozen=True, slots=True, kw_only=True)
class AcquisitionLot:
    id: UUID
    origin_event_id: UUID
    asset_id: UUID
    account_id: UUID
    acquisition_date: date
    recorded_at: datetime
    original_quantity: Quantity
    remaining_quantity: Quantity
    unit_price: Money
    purchase_fee: Money
    acquisition_cost: Money
    """Attribute to solve the problem of calculus residue like, 20 / 3,
      and after selling 2 units it remains 1 unit and it value is 6,66666666666, inconsistency"""
    remaining_cost: Money
    unit_acquisition_cost: Money

    def __post_init__(self) -> None:
        for field_name, value in (
            ("id", self.id),
            ("origin_event_id", self.origin_event_id),
            ("asset_id", self.asset_id),
            ("account_id", self.account_id),
        ):
            if not isinstance(value, UUID) or value.version != 4:
                raise InvalidAcquisitionLotError(f"{field_name} must be a UUID version 4")
        if type(self.acquisition_date) is not date:
            raise InvalidAcquisitionLotError("Acquisition date must be a date without time")
        if not is_utc_datetime(self.recorded_at):
            raise InvalidAcquisitionLotError("recorded_at must be a UTC datetime.")
        if not isinstance(self.original_quantity, Quantity):
            raise InvalidAcquisitionLotError("Original quantity must be a Quantity instance")
        if self.original_quantity <= Quantity(Decimal("0")):
            raise InvalidAcquisitionLotError("Original quantity must not be negative or zero")
        if not isinstance(self.remaining_quantity, Quantity):
            raise InvalidAcquisitionLotError("Remaining quantity must be a Quantity instance")
        if self.remaining_quantity < Quantity(Decimal("0")):
            raise InvalidAcquisitionLotError("Remaning quantity must not be negative")
        if self.original_quantity < self.remaining_quantity:
            raise InvalidAcquisitionLotError(
                "Remaining quantity cannot exceed the original quantity"
            )

        for field_name, value in (
            ("unit_price", self.unit_price),
            ("purchase_fee", self.purchase_fee),
            ("acquisition_cost", self.acquisition_cost),
            ("unit_acquisition_cost", self.unit_acquisition_cost),
            ("remaining_cost", self.remaining_cost),
        ):
            if not isinstance(value, Money):
                raise InvalidAcquisitionLotError(f"{field_name} must be a Money instance")
            if value.amount < Decimal("0"):
                raise InvalidAcquisitionLotError(f"{field_name} cannot be negative")

        if self.unit_price.amount == Decimal("0"):
            raise InvalidAcquisitionLotError("Unit price cannot be zero")
        if self.acquisition_cost.amount == Decimal("0"):
            raise InvalidAcquisitionLotError("acquisition cost cannot be zero")

        currency = self.unit_price.currency
        if (
            self.purchase_fee.currency != currency
            or self.acquisition_cost.currency != currency
            or self.remaining_cost.currency != currency
        ):
            raise InvalidAcquisitionLotError("All lot amounts must use the same currency.")

        expected_cost = self.unit_price * self.original_quantity.units + self.purchase_fee
        if self.acquisition_cost != expected_cost:
            raise InvalidAcquisitionLotError(
                "Acquisition cost must match the original purchase cost."
            )

        expected_unit_cost = expected_cost / self.original_quantity.units

        if self.unit_acquisition_cost != expected_unit_cost:
            raise InvalidAcquisitionLotError("Acquisition unit cost is incorrect.")
        if self.acquisition_cost < self.remaining_cost:
            raise InvalidAcquisitionLotError("Remaining cost cannot exceed the acquisition cost.")

        lot_is_untouched = self.remaining_quantity == self.original_quantity
        if lot_is_untouched and self.remaining_cost != self.acquisition_cost:
            raise InvalidAcquisitionLotError("An untouched lot must keep its whole cost.")

        lot_is_exhausted = self.remaining_quantity == Quantity(Decimal("0"))
        cost_is_zero = self.remaining_cost.amount == Decimal("0")
        if lot_is_exhausted and not cost_is_zero:
            raise InvalidAcquisitionLotError("An exhausted lot cannot keep any remaining cost.")
        if not lot_is_exhausted and cost_is_zero:
            raise InvalidAcquisitionLotError("A lot with units left must keep some cost.")

    """This class method used for creating an object in moment of a new buy Event"""

    @classmethod
    def from_buy(cls, buy: BuyEvent, *, lot_id: UUID) -> Self:
        if not isinstance(buy, BuyEvent):
            raise InvalidAcquisitionLotError("An acquisition lot must originate from a BuyEvent.")

        return cls(
            id=lot_id,
            origin_event_id=buy.id,
            asset_id=buy.asset_id,
            account_id=buy.account_id,
            acquisition_date=buy.event_date,
            recorded_at=buy.recorded_at,
            original_quantity=buy.quantity,
            remaining_quantity=buy.quantity,
            unit_price=buy.unit_price,
            purchase_fee=buy.fee,
            acquisition_cost=buy.total_cost(),
            remaining_cost=buy.total_cost(),
            unit_acquisition_cost=buy.total_cost() / buy.quantity.units,
        )
