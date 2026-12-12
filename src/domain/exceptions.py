class DomainError(Exception):
    """Base exception for every violation of domain"""

    def __init__(self, message: str = "Rule error of Domain happens") -> None:
        super().__init__(message)
        self.message = message


class InvalidQuantityError(DomainError):
    """Erro when there is no allowed number: negative, infinite, NaN, fractional number"""

    def __init__(self, message: str = "must be a finite or no negative number") -> None:
        super().__init__(message)

    """!!! ZERO is allowed"""


class InvalidMoneyError(DomainError):
    """Error when there is a WRONG CURRENCY CODE, NEGATIVE IMPORT"""


class CurrencyMismatchError(DomainError):
    """Error when is operating two amounts in different currency"""


class InvalidFinancialOperationError(DomainError):
    """Error when is making math operations that lack of sense"""


class InvalidAssetError(DomainError):
    """Error when is introducing invalid format of data"""


class InvalidAccountError(DomainError):
    """Error when is introducing invalid format of data to Account object"""


class InvalidInvestmentEventError(DomainError):
    """Error when is introducing invalid format of data to a Investment operation"""


class InvalidAcquisitionLotError(DomainError):
    """Error when is generating AcquisitionLot"""


class InvalidLotAllocationError(DomainError):
    """Raised when a lot allocation violates a domain rule."""


class InsufficientUnitsError(DomainError):
    """Raised when a consumption needs more units than are available."""


class InvalidPositionError(DomainError):
    """Raised when a position violates a domain rule."""


class InvalidRealizedResultError(DomainError):
    """Raised when a realized result or the allocations of its sale are not coherent."""
