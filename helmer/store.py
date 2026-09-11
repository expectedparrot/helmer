"""Atomic, append-only snapshots with a verified hash chain and writer lock."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


class HelmerError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text())


def write_new(path: Path, value, *, raw=False):
    """Publish a complete file atomically, refusing to replace existing evidence."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = value if raw else json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=".helmer-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError as exc:
            raise HelmerError("already_exists", f"Refusing to overwrite {path}") from exc
    finally:
        os.unlink(temporary)


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.events = self.root / ".helmer" / "events"

    def history(self):
        files = sorted(self.events.glob("*.json"))
        previous = None
        events = []
        for sequence, path in enumerate(files, 1):
            event = read_json(path)
            claimed = event.pop("hash", None)
            if (
                path.name != f"{sequence:08d}.json"
                or event.get("schema_version") != "helmer.event/1.0"
                or event.get("sequence") != sequence
                or event.get("previous_hash") != previous
                or digest(event) != claimed
            ):
                raise HelmerError("corrupt_history", f"Invalid event chain at {path}")
            event["hash"] = claimed
            previous = claimed
            events.append(event)
        return events

    def load(self):
        history = self.history()
        if not history:
            raise HelmerError("not_initialized", f"No Helmer study at {self.root}; use study import")
        return history[-1]["state"]

    @contextmanager
    def lock(self):
        # fcntl is available on the supported POSIX CLI platforms.
        import fcntl

        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / ".helmer.lock").open("a") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def update(self, kind, operation, *, initialize=False):
        with self.lock():
            history = self.history()
            if initialize and history:
                raise HelmerError("already_initialized", "A study already exists at this path")
            if not initialize and not history:
                raise HelmerError("not_initialized", "Import a study first")
            state = history[-1]["state"] if history else {}
            result = operation(state)
            event = {
                "schema_version": "helmer.event/1.0",
                "sequence": len(history) + 1,
                "previous_hash": history[-1]["hash"] if history else None,
                "recorded_at": datetime.now(UTC).isoformat(),
                "kind": kind,
                "state": state,
            }
            event["hash"] = digest(event)
            write_new(self.events / f"{len(history) + 1:08d}.json", event)
            return result
