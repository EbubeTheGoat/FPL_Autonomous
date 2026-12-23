"""Allow ``python -m fpl.prototype`` as the prototype entrypoint."""

from __future__ import annotations

from fpl.prototype.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
