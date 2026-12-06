"""Production SQLAlchemy persistence adapters.

The package owns database mapping and transaction handling only. Domain and
application layers depend on the approved repository and unit-of-work ports,
never on these classes.
"""

from fpl.infrastructure.database.configuration import (
    DatabaseConfiguration,
    DatabaseConfigurationError,
)
from fpl.infrastructure.database.database import SqlAlchemyDatabase
from fpl.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork

__all__ = [
    "DatabaseConfiguration",
    "DatabaseConfigurationError",
    "SqlAlchemyDatabase",
    "SqlAlchemyUnitOfWork",
]
