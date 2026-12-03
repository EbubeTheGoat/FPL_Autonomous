from __future__ import annotations

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path
from typing import Any


class RemediationController:
    """Enforce a repair limit.

    For external-controller use, persist signed state outside the repository by
    supplying state_path and a secret signing_key kept outside the agent workspace.
    The in-memory mode exists for unit tests and simple supervised local use.
    """

    def __init__(
        self,
        max_attempts: int = 3,
        *,
        state_path: str | Path | None = None,
        signing_key: str | bytes | None = None,
        workspace_root: str | Path | None = None,
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if state_path is not None and not signing_key:
            raise ValueError("signing_key is required for persistent remediation state")

        self.max_attempts = max_attempts
        self._state_path = (
            Path(state_path).expanduser().resolve() if state_path else None
        )
        self._signing_key = (
            signing_key.encode("utf-8") if isinstance(signing_key, str) else signing_key
        )
        self._attempts = 0

        if self._state_path is not None:
            root = Path(workspace_root or Path.cwd()).expanduser().resolve()
            if self._state_path == root or root in self._state_path.parents:
                raise ValueError(
                    "Remediation state must be stored outside the agent workspace"
                )
            self._load_state()

    @property
    def attempts(self) -> int:
        return self._attempts

    def can_retry(self) -> bool:
        return self._attempts < self.max_attempts

    def record_attempt(self) -> None:
        if not self.can_retry():
            raise RuntimeError("Maximum repair attempts reached")
        self._attempts += 1
        if self._state_path is not None:
            self._save_state()

    def _signature(self, payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        if self._signing_key is None:
            raise RuntimeError("Persistent signing key is unavailable")
        return hmac.new(self._signing_key, canonical, hashlib.sha256).hexdigest()

    def _load_state(self) -> None:
        if self._state_path is None or not self._state_path.exists():
            return
        try:
            stored = json.loads(self._state_path.read_text(encoding="utf-8"))
            payload = {
                "attempts": int(stored["attempts"]),
                "max_attempts": int(stored["max_attempts"]),
            }
            expected = self._signature(payload)
            if not hmac.compare_digest(str(stored["signature"]), expected):
                raise ValueError("Remediation state signature verification failed")
            if payload["max_attempts"] != self.max_attempts:
                raise ValueError(
                    "Persisted remediation policy does not match configured limit"
                )
            if not 0 <= payload["attempts"] <= self.max_attempts:
                raise ValueError("Persisted remediation attempt count is invalid")
            self._attempts = payload["attempts"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Remediation state is corrupt") from exc

    def _save_state(self) -> None:
        if self._state_path is None:
            return
        payload = {
            "attempts": self._attempts,
            "max_attempts": self.max_attempts,
        }
        stored = {**payload, "signature": self._signature(payload)}
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self._state_path.name}.",
            dir=self._state_path.parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(stored, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.chmod(temp_name, 0o600)
            except OSError:
                pass
            os.replace(temp_name, self._state_path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
