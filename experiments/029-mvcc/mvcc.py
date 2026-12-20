"""029 -- MVCC: multi-version concurrency control.

Every ``put`` appends a version instead of overwriting. A transaction pins
a snapshot at ``begin`` (the latest committed version number) and reads the
newest version at or before it, so readers never block writers and writers
never block readers.

At commit, first-committer-wins rejects a transaction if any key it wrote
was committed after its snapshot -- and, in ``serializable=True`` mode, if
any key it *read* was too (backward validation).

The interesting failure is write skew: two transactions that read each
other's keys can both pass the write check and break an invariant that
held before either ran. Read validation closes that hole; ``test_mvcc.py``
demonstrates both the failure and the fix.
"""

from __future__ import annotations

from dataclasses import dataclass


class TransactionError(Exception):
    """An operation on a transaction that has already ended."""


@dataclass
class Version:
    start: int  # commit timestamp that created this version
    value: object


class Transaction:
    def __init__(self, store, snapshot, serializable, txn_id):
        self.store = store
        self.snapshot = snapshot
        self.serializable = serializable
        self.id = txn_id
        self.writes = {}
        self.reads = set()
        self.state = "active"

    def _check_active(self):
        if self.state != "active":
            raise TransactionError(f"transaction {self.id} is {self.state}")

    def get(self, key, default=None):
        """Read from the snapshot -- or from this transaction's own writes."""
        self._check_active()
        if key in self.writes:
            return self.writes[key]
        self.reads.add(key)
        return self.store._visible(key, self.snapshot, default)

    def put(self, key, value):
        self._check_active()
        self.writes[key] = value

    def commit(self):
        """Return True if committed, False if a conflict aborted it."""
        return self.store.commit(self)

    def abort(self):
        self._check_active()
        self.state = "aborted"
        del self.store._active[self.id]


class MVCCStore:
    def __init__(self):
        self._versions: dict[str, list[Version]] = {}
        self._commit_ts = 0
        self._active: dict[int, int] = {}  # txn id -> snapshot
        self._next_id = 1

    # -- introspection ---------------------------------------------------

    @property
    def commit_ts(self):
        return self._commit_ts

    def version_count(self, key):
        return len(self._versions.get(key, ()))

    def total_versions(self):
        return sum(len(v) for v in self._versions.values())

    def contents(self):
        """The committed database as a plain dict."""
        return {k: self._visible(k, self._commit_ts) for k in self._versions}

    # -- transactions ----------------------------------------------------

    def begin(self, serializable=False):
        txn = Transaction(self, self._commit_ts, serializable, self._next_id)
        self._next_id += 1
        self._active[txn.id] = txn.snapshot
        return txn

    def _visible(self, key, snapshot, default=None):
        for version in reversed(self._versions.get(key, ())):
            if version.start <= snapshot:
                return version.value
        return default

    def _latest_start(self, key):
        versions = self._versions.get(key)
        return versions[-1].start if versions else -1

    def commit(self, txn):
        if txn.state != "active":
            raise TransactionError(f"transaction {txn.id} is {txn.state}")
        checked = set(txn.writes)
        if txn.serializable:
            checked |= txn.reads
        for key in checked:
            if self._latest_start(key) > txn.snapshot:
                txn.state = "aborted"
                del self._active[txn.id]
                return False
        self._commit_ts += 1
        for key, value in txn.writes.items():
            self._versions.setdefault(key, []).append(Version(self._commit_ts, value))
        txn.state = "committed"
        del self._active[txn.id]
        return True

    # -- maintenance -----------------------------------------------------

    def vacuum(self):
        """Drop versions no active transaction can ever see again.

        The horizon is the oldest active snapshot: every snapshot in
        existence is >= it, so for each key only the newest version at or
        before the horizon (plus everything newer) must be kept.
        Returns the number of versions removed.
        """
        horizon = min(self._active.values()) if self._active else self._commit_ts
        removed = 0
        for key, versions in self._versions.items():
            keep_from = 0
            for i, version in enumerate(versions):
                if version.start <= horizon:
                    keep_from = i
                else:
                    break
            removed += keep_from
            self._versions[key] = versions[keep_from:]
        return removed


if __name__ == "__main__":
    store = MVCCStore()
    setup = store.begin()
    setup.put("n", 0)
    setup.commit()

    print("-- two concurrent increments --")
    a, b = store.begin(), store.begin()
    a.put("n", a.get("n") + 1)
    b.put("n", b.get("n") + 1)
    print(f"first commits:  {a.commit()}")
    print(f"second commits: {b.commit()}  (both read 0; only one may write 1)")
    retry = store.begin()
    retry.put("n", retry.get("n") + 1)
    print(f"retry commits:  {retry.commit()}")
    reader = store.begin()
    print(f"n = {reader.get('n')}")
    reader.abort()

    print("\n-- write skew: x + y >= 0, each txn debits one key --")
    setup = store.begin()
    setup.put("x", 0)
    setup.put("y", 0)
    setup.commit()
    a, b = store.begin(), store.begin()
    a.get("y")
    b.get("x")
    a.put("x", -1)
    b.put("y", -1)
    print(f"snapshot isolation commits both: {a.commit()}, {b.commit()}")
    reader = store.begin()
    print(f"invariant x + y >= 0 now: {reader.get('x') + reader.get('y') >= 0}")
    reader.abort()

    print("\n-- same race with read validation --")
    setup = store.begin()
    setup.put("x", 0)
    setup.put("y", 0)
    setup.commit()
    a, b = store.begin(serializable=True), store.begin(serializable=True)
    a.get("y")
    b.get("x")
    a.put("x", -1)
    b.put("y", -1)
    print(f"serializable mode commits: {a.commit()}, {b.commit()}")

