"""Identity and account domain model for the single-user deployment.

The deployment has one configured application owner, represented by
:class:`User`. That owner owns at most one :class:`FPLAccount`. Linking is
irreversible: the connected FPL account identity must be preserved across
reauthentication.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import UUID

from fpl.domain.errors import DomainError


class AccountError(DomainError):
    """Base class for account domain-rule violations."""


class AccountAlreadyLinked(AccountError):
    """Raised when the application owner attempts to replace their FPL account."""


class AccountOwnershipError(AccountError):
    """Raised when an FPL account does not belong to the application owner."""


class AccountIdentityMismatch(AccountError):
    """Raised when reconnection targets a different FPL account identity."""


class AuthenticationRequired(AccountError):
    """Raised when an operation requires an authenticated account."""


class AccountStatus(Enum):
    """Authentication state of a linked FPL account."""

    CONNECTED = "connected"
    REAUTHENTICATION_REQUIRED = "reauthentication_required"


@dataclass(frozen=True)
class FPLAccount:
    """The application owner's connected Fantasy Premier League account."""

    id: UUID
    user_id: UUID
    fpl_team_id: UUID
    _status: AccountStatus = field(
        default=AccountStatus.CONNECTED, init=False, repr=False, compare=False
    )

    @property
    def status(self) -> AccountStatus:
        """Current authentication state of the account."""
        return self._status

    def require_reauthentication(self) -> None:
        """Mark the account as requiring the user to authenticate again."""
        object.__setattr__(self, "_status", AccountStatus.REAUTHENTICATION_REQUIRED)

    def require_authenticated(self) -> None:
        """Reject use of the account unless it is currently connected."""
        if self._status is not AccountStatus.CONNECTED:
            raise AuthenticationRequired("FPL account requires reauthentication")

    def reconnect(self, fpl_identity: UUID) -> None:
        """Restore the connection for the same FPL account identity.

        Reconnection must never move the association to a different FPL
        account, so an identity that does not match this account is rejected.
        """
        if fpl_identity != self.id:
            raise AccountIdentityMismatch(
                "Reconnection must target the original FPL account identity"
            )
        object.__setattr__(self, "_status", AccountStatus.CONNECTED)


@dataclass(frozen=True)
class User:
    """The single application owner, who owns at most one FPL account.

    ``user_id`` on :class:`FPLAccount` references this configured owner and is
    retained for audit. Deployment-level singularity is enforced by the
    application/configuration layer, not by this domain object.
    """

    id: UUID
    _account_id: UUID | None = field(
        default=None, init=False, repr=False, compare=False
    )

    @property
    def account_id(self) -> UUID | None:
        """Identity of the linked FPL account, if one has been linked."""
        return self._account_id

    def link_account(self, account: FPLAccount) -> None:
        """Associate the owner's FPL account, preserving an existing link."""
        if account.user_id != self.id:
            raise AccountOwnershipError(
                "FPL account does not belong to the configured application owner"
            )
        if self._account_id is None:
            object.__setattr__(self, "_account_id", account.id)
        elif self._account_id != account.id:
            raise AccountAlreadyLinked(
                "Owner already has a different connected FPL account"
            )
