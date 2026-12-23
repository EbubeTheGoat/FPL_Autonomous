"""Read-only feasibility prototype for next-gameweek FPL planning.

The prototype reuses the production domain types, prediction-model adapter and
provider adapters where possible. It is deliberately separate from the
production execution path and is not part of the deployed application.
"""

from __future__ import annotations
