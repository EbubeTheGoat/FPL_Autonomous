"""Base types for domain-rule violations."""

from __future__ import annotations


class DomainError(Exception):
    """Base class for a violated domain rule or invariant."""
