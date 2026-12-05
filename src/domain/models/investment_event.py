from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from domain._datetime_rule import is_utc_datetime
from domain.exceptions import InvalidInvestmentEventError
from domain.models.event_type import EventType
from domain.models.money import Money
from domain.models.quantity import Quantity

_ZERO = Decimal("0")


def _validate_uuid(field_name: str, value: object) -> None:
    if not isinstance(value, UUID) or value.version != 4:
        raise InvalidInvestmentEventError(f"{field_name} must be a UUID version 4.")


def _validate_trade(asset_id: UUID, quantity: Quantity) -> None:
    _validate_uuid("asset_id", asset_id)
    if not isinstance(quantity, Quantity):
        raise InvalidInvestmentEventError("Quantity must be a Quantity instance.")
    if quantity.units <= _ZERO:
        raise InvalidInvestmentEventError("Quantity must be positive.")


@dataclass(frozen=True, slots=True, kw_only=True)
class InvestmentEvent:
    id: UUID
    account_id: UUID
    event_type: EventType
    event_date: date
    recorded_at: datetime
    fee: Money

    def __post_init__(self) -> None:
        if type(self) is InvestmentEvent:
            raise InvalidInvestmentEventError("Create a concrete investment event.")

        _validate_uuid("id", self.id)
        _validate_uuid("account_id", self.account_id)

        if type(self.event_date) is not date:
            raise InvalidInvestmentEventError("Event date must be a date without a time.")
        if not is_utc_datetime(self.recorded_at):
            raise InvalidInvestmentEventError("recorded_at must be a UTC datetime.")
        if not isinstance(self.fee, Money):
            raise InvalidInvestmentEventError("Fee must be a Money instance.")
        if self.fee.amount < _ZERO:
            raise InvalidInvestmentEventError("Fee cannot be negative.")

    def _validate_operation_amount(self, value: object, field_name: str) -> None:
        if not isinstance(value, Money):
            raise InvalidInvestmentEventError(f"{field_name} must be a Money instance.")
        if value.amount <= _ZERO:
            raise InvalidInvestmentEventError(f"{field_name} must be positive.")
        if value.currency != self.fee.currency:
            raise InvalidInvestmentEventError(f"{field_name} and fee must use the same currency.")


@dataclass(frozen=True, slots=True, kw_only=True)
class BuyEvent(InvestmentEvent):
    event_type: EventType = field(init=False, default=EventType.BUY)
    asset_id: UUID
    quantity: Quantity
    unit_price: Money

    def __post_init__(self) -> None:
        InvestmentEvent.__post_init__(self)
        _validate_trade(self.asset_id, self.quantity)
        self._validate_operation_amount(self.unit_price, "Unit price")

    def total_cost(self) -> Money:
        return self.unit_price * self.quantity.units + self.fee


@dataclass(frozen=True, slots=True, kw_only=True)
class SellEvent(InvestmentEvent):
    event_type: EventType = field(init=False, default=EventType.SELL)
    asset_id: UUID
    quantity: Quantity
    unit_price: Money

    def __post_init__(self) -> None:
        InvestmentEvent.__post_init__(self)
        _validate_trade(self.asset_id, self.quantity)
        self._validate_operation_amount(self.unit_price, "Unit price")

    def net_proceeds(self) -> Money:
        return self.unit_price * self.quantity.units - self.fee


@dataclass(frozen=True, slots=True, kw_only=True)
class DividendEvent(InvestmentEvent):
    event_type: EventType = field(init=False, default=EventType.DIVIDEND)
    asset_id: UUID
    gross_amount: Money

    def __post_init__(self) -> None:
        InvestmentEvent.__post_init__(self)
        _validate_uuid("asset_id", self.asset_id)
        self._validate_operation_amount(self.gross_amount, "Gross dividend")

    def net_income(self) -> Money:
        return self.gross_amount - self.fee


@dataclass(frozen=True, slots=True, kw_only=True)
class DepositEvent(InvestmentEvent):
    event_type: EventType = field(init=False, default=EventType.DEPOSIT)
    amount: Money

    def __post_init__(self) -> None:
        InvestmentEvent.__post_init__(self)
        self._validate_operation_amount(self.amount, "Deposit amount")


@dataclass(frozen=True, slots=True, kw_only=True)
class WithdrawalEvent(InvestmentEvent):
    event_type: EventType = field(init=False, default=EventType.WITHDRAWAL)
    amount: Money

    def __post_init__(self) -> None:
        InvestmentEvent.__post_init__(self)
        self._validate_operation_amount(self.amount, "Withdrawal amount")
