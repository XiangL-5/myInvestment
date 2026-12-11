from decimal import Decimal

from domain.exceptions import InsufficientUnitsError
from domain.models.money import Money
from domain.models.quantity import Quantity


def basis_after_sale(basis: Money, units_held: Quantity, units_sold: Quantity) -> Money:
    """Average cost basis left after a sale: sold units leave at the average cost (ADR-006)."""
    if units_held < units_sold:
        raise InsufficientUnitsError("Cannot sell more units than are held.")
    if units_sold == units_held:
        return Money(Decimal("0"), basis.currency)

    average = basis / units_held.units
    return basis - average * units_sold.units
