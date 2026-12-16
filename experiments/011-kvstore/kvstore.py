#!/usr/bin/env python3
"""A tiny durable key-value store -- experiment 011.

The idea that makes databases survive a power cut, in one file:

- every mutation is appended to a log before it counts (write-ahead),
- each log record carries a CRC32 so a torn or corrupted write is
  detectable,
- opening the store replays the log to rebuild the in-memory state,
  stopping at the first bad record (anything after it cannot be trusted),
- compaction rewrites the log with only the live state, then atomically
  replaces it (write tmp, fsync, os.replace).

Dependency-free.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import zlib


def _encode(record: dict) -> bytes:
    payload = json.dumps(record, sort_keys=True).encode()
    return f"{zlib.crc32(payload):08x} ".encode() + payload + b"\n"


def _decode(line: bytes) -> dict | None:
    if not line.endswith(b"\n"):
        return None  # torn write
    body = line[:-1]
    digest, _, payload = body.partition(b" ")
    if not payload or f"{zlib.crc32(payload):08x}".encode() != digest:
        return None  # checksum mismatch
    try:
        record = json.loads(payload)
    except json.JSONDecodeError:
        return None
    return record if isinstance(record, dict) else None


class Store:
    """An append-only log with an in-memory view, rebuilt on open."""

    def __init__(self, path: str, sync: bool = False):
        self.path = path
        self.sync = sync
        self.data: dict[str, object] = {}
        self._replay()
        self._fh = open(self.path, "ab")

    # -- lifecycle -------------------------------------------------------
    def _replay(self) -> None:
        """Rebuild state from the log, stopping at the first untrustworthy record."""
        self.data.clear()
        if not os.path.exists(self.path):
            return
        with open(self.path, "rb") as fh:
            for raw in fh:
                record = _decode(raw)
                if record is None:
                    break  # torn or corrupt: ignore this and everything after
                if record.get("op") == "set":
                    self.data[record["key"]] = record["value"]
                elif record.get("op") == "del":
                    self.data.pop(record["key"], None)

    def _append(self, record: dict) -> None:
        self._fh.write(_encode(record))
        self._fh.flush()
        if self.sync:
            os.fsync(self._fh.fileno())

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- operations ------------------------------------------------------
    def set(self, key: str, value: object) -> None:
        self.data[key] = value
        self._append({"op": "set", "key": key, "value": value})

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def delete(self, key: str) -> bool:
        if key not in self.data:
            return False
        del self.data[key]
        self._append({"op": "del", "key": key})
        return True

    def keys(self) -> list[str]:
        return sorted(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __contains__(self, key: str) -> bool:
        return key in self.data

    # -- maintenance -----------------------------------------------------
    def compact(self) -> tuple[int, int]:
        """Rewrite the log as the live state only. Returns (before, after) bytes."""
        before = os.path.getsize(self.path) if os.path.exists(self.path) else 0
        self._fh.close()
        tmp = self.path + ".compact"
        try:
            with open(tmp, "wb") as fh:
                for key in sorted(self.data):
                    fh.write(_encode({"op": "set", "key": key, "value": self.data[key]}))
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        finally:
            self._fh = open(self.path, "ab")
        return before, os.path.getsize(self.path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="log file")
    parser.add_argument("command", choices=["set", "get", "del", "list", "compact"])
    parser.add_argument("args", nargs="*", help="key [value]")
    parser.add_argument("--sync", action="store_true", help="fsync every write")
    ns = parser.parse_args(argv)

    with Store(ns.path, sync=ns.sync) as store:
        if ns.command == "set":
            if len(ns.args) != 2:
                parser.error("set needs KEY VALUE")
            store.set(ns.args[0], ns.args[1])
        elif ns.command == "get":
            if len(ns.args) != 1:
                parser.error("get needs KEY")
            value = store.get(ns.args[0])
            if value is None:
                print("(missing)", file=sys.stderr)
                return 1
            print(value)
        elif ns.command == "del":
            if len(ns.args) != 1:
                parser.error("del needs KEY")
            if not store.delete(ns.args[0]):
                print("(missing)", file=sys.stderr)
                return 1
        elif ns.command == "list":
            for key in store.keys():
                print(f"{key} = {store.get(key)}")
        else:  # compact
            before, after = store.compact()
            print(f"compacted: {before} -> {after} bytes ({len(store)} live keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
