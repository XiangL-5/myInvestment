from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from uuid import NAMESPACE_DNS, UUID, uuid4, uuid5

import pytest

from domain.exceptions import InvalidLotAllocationError
from domain.models.lot_allocation import LotAllocation
from domain.models.money import Money
from domain.models.quantity import Quantity


@pytest.fixture
def allocation() -> LotAllocation:
    return LotAllocation(
        id=uuid4(),
        sale_event_id=uuid4(),
        acquisition_lot_id=uuid4(),
        quantity=Quantity(Decimal("2.5")),
        allocated_acquisition_cost=Money(Decimal("22.00"), "EUR"),
    )


def test_stores_the_sale_lot_and_allocated_values() -> None:
    allocation_id, sale_id, lot_id = uuid4(), uuid4(), uuid4()
    quantity = Quantity(Decimal("2.5"))
    cost = Money(Decimal("22.00"), "EUR")

    allocation = LotAllocation(
        id=allocation_id,
        sale_event_id=sale_id,
        acquisition_lot_id=lot_id,
        quantity=quantity,
        allocated_acquisition_cost=cost,
    )

    assert allocation.id == allocation_id
    assert allocation.sale_event_id == sale_id
    assert allocation.acquisition_lot_id == lot_id
    assert allocation.quantity == quantity
    assert allocation.allocated_acquisition_cost == cost


def test_accepts_zero_allocated_cost(allocation: LotAllocation) -> None:
    zero_cost = Money(Decimal("0"), "EUR")

    updated_allocation = replace(allocation, allocated_acquisition_cost=zero_cost)

    assert updated_allocation.allocated_acquisition_cost == zero_cost


def test_allocation_is_immutable(allocation: LotAllocation) -> None:
    with pytest.raises(FrozenInstanceError):
        allocation.quantity = Quantity(Decimal("1"))  # type: ignore[misc]


@pytest.mark.parametrize("field_name", ["id", "sale_event_id", "acquisition_lot_id"])
@pytest.mark.parametrize(
    "invalid_id",
    [
        pytest.param("a1de9ad2-11a1-4aba-8a6c-476af0af4b4d", id="uuid-as-string"),
        pytest.param(uuid5(NAMESPACE_DNS, "lot-allocation"), id="uuid-v5"),
    ],
)
def test_rejects_invalid_uuid(
    allocation: LotAllocation, field_name: str, invalid_id: UUID | str
) -> None:
    with pytest.raises(InvalidLotAllocationError, match=field_name):
        replace(allocation, **{field_name: invalid_id})


@pytest.mark.parametrize(
    ("field_name", "invalid_value"),
    [
        pytest.param("quantity", Decimal("2.5"), id="quantity-is-raw-decimal"),
        pytest.param("quantity", Quantity(Decimal("0")), id="zero-quantity"),
        pytest.param("allocated_acquisition_cost", Decimal("22.00"), id="cost-is-raw-decimal"),
        pytest.param(
            "allocated_acquisition_cost", Money(Decimal("-0.01"), "EUR"), id="negative-cost"
        ),
    ],
)
def test_rejects_invalid_quantity_or_cost(
    allocation: LotAllocation, field_name: str, invalid_value: Decimal | Quantity | Money
) -> None:
    with pytest.raises(InvalidLotAllocationError):
        replace(allocation, **{field_name: invalid_value})
