"""Tests for the MVCC store (experiment 029).

The centrepiece is a differential test: a deliberately naive reference
implementation that snapshots by *copying* the whole database at begin,
driven by the same random schedules as the version-chain store. Both must
agree on every commit/abort decision and on the final contents.

On top of that, a serializability checker brute-forces serial orders of
the committed transactions: snapshot isolation is allowed to produce
histories no serial order explains (write skew), read validation is not.
"""

import itertools
import random
import unittest

from mvcc import MVCCStore, TransactionError


# ---------------------------------------------------------------------------
# A reference implementation of the same isolation rule, built the obvious
# way: copy the database at begin, compare version counters at commit.
# ---------------------------------------------------------------------------


class CopyOracle:
    def __init__(self):
        self.db = {}
        self.versions = {}  # key -> commit counter of its latest write
        self.clock = 0

    def begin(self, serializable=False):
        return OracleTxn(self, dict(self.db), dict(self.versions), serializable)

    def commit(self, txn):
        checked = set(txn.writes)
        if txn.serializable:
            checked |= txn.reads
        for key in checked:
            if self.versions.get(key, 0) != txn.snapshot_versions.get(key, 0):
                txn.state = "aborted"
                return False
        self.clock += 1
        for key, value in txn.writes.items():
            self.db[key] = value
            self.versions[key] = self.clock
        txn.state = "committed"
        return True

    def contents(self):
        return dict(self.db)


class OracleTxn:
    def __init__(self, oracle, snapshot_db, snapshot_versions, serializable):
        self.oracle = oracle
        self.snapshot_db = snapshot_db
        self.snapshot_versions = snapshot_versions
        self.serializable = serializable
        self.writes = {}
        self.reads = set()
        self.state = "active"

    def get(self, key, default=None):
        if key in self.writes:
            return self.writes[key]
        self.reads.add(key)
        return self.snapshot_db.get(key, default)

    def put(self, key, value):
        self.writes[key] = value

    def commit(self):
        return self.oracle.commit(self)


# ---------------------------------------------------------------------------
# Running a schedule against any engine with the same interface.
# ---------------------------------------------------------------------------


class Run:
    def __init__(self):
        self.outcomes = {}  # tid -> committed?
        self.logs = {}  # tid -> [("get", key, value) | ("put", key, value)]
        self.contents = {}


def run_schedule(engine, schedule):
    run = Run()
    txns = {}
    for event in schedule:
        kind, tid = event[0], event[1]
        if kind == "begin":
            txns[tid] = engine.begin(event[2])
            run.logs[tid] = []
        elif kind == "get":
            value = txns[tid].get(event[2])
            run.logs[tid].append(("get", event[2], value))
        elif kind == "put":
            txns[tid].put(event[2], event[3])
            run.logs[tid].append(("put", event[2], event[3]))
        elif kind == "commit":
            run.outcomes[tid] = txns[tid].commit()
    run.contents = engine.contents()
    return run


def random_schedule(rng, n_txns, keys, max_ops, serializable):
    """Interleave n_txns random programs, preserving each one's order."""
    queues = []
    for tid in range(n_txns):
        events = [("begin", tid, serializable)]
        for _ in range(rng.randint(1, max_ops)):
            key = rng.choice(keys)
            if rng.random() < 0.5:
                events.append(("get", tid, key))
            else:
                events.append(("put", tid, key, rng.randint(0, 9)))
        events.append(("commit", tid))
        queues.append(events)
    schedule = []
    while any(queues):
        queue = rng.choice([q for q in queues if q])
        schedule.append(queue.pop(0))
    return schedule


def is_serializable(run, max_txns=6):
    """True if some serial order of the committed transactions explains
    every read and the final contents. None when there are too many."""
    committed = [tid for tid, ok in run.outcomes.items() if ok]
    if len(committed) > max_txns:
        return None
    for order in itertools.permutations(committed):
        db = {}
        ok = True
        for tid in order:
            local = {}
            for kind, key, value in run.logs[tid]:
                if kind == "get":
                    if local.get(key, db.get(key)) != value:
                        ok = False
                        break
                else:
                    local[key] = value
            if not ok:
                break
            db.update(local)
        if ok and db == run.contents:
            return True
    return False


# ---------------------------------------------------------------------------
# Targeted semantics.
# ---------------------------------------------------------------------------


class SnapshotIsolationTests(unittest.TestCase):
    def test_repeatable_read(self):
        store = MVCCStore()
        t = store.begin()
        t.put("x", 1)
        t.commit()
        reader = store.begin()
        t = store.begin()
        t.put("x", 2)
        t.commit()
        self.assertEqual(reader.get("x"), 1)
        self.assertEqual(reader.get("x"), 1)  # second read, same answer
        self.assertTrue(reader.commit())  # read-only never conflicts under SI

    def test_no_dirty_reads(self):
        store = MVCCStore()
        writer = store.begin()
        writer.put("k", "uncommitted")
        other = store.begin()
        self.assertIsNone(other.get("k"))
        other.abort()
        writer.abort()
        reader = store.begin()
        self.assertIsNone(reader.get("k"))
        reader.abort()

    def test_own_writes_visible(self):
        store = MVCCStore()
        t = store.begin()
        t.put("k", 1)
        self.assertEqual(t.get("k"), 1)
        t.put("k", 2)
        self.assertEqual(t.get("k"), 2)
        t.commit()

    def test_first_committer_wins(self):
        store = MVCCStore()
        a, b = store.begin(), store.begin()
        a.put("k", 1)
        b.put("k", 2)
        self.assertTrue(a.commit())
        self.assertFalse(b.commit())
        reader = store.begin()
        self.assertEqual(reader.get("k"), 1)
        reader.abort()

    def test_lost_update_prevented(self):
        store = MVCCStore()
        t = store.begin()
        t.put("n", 0)
        t.commit()
        a, b = store.begin(), store.begin()
        a.put("n", a.get("n") + 1)
        b.put("n", b.get("n") + 1)
        self.assertTrue(a.commit())
        self.assertFalse(b.commit())  # both read 0; only one may write 1
        retry = store.begin()
        retry.put("n", retry.get("n") + 1)
        self.assertTrue(retry.commit())
        reader = store.begin()
        self.assertEqual(reader.get("n"), 2)
        reader.abort()

    def test_write_skew_under_si(self):
        # The invariant "x + y >= 0" holds at 0,0. Each transaction checks
        # the other key and debits its own -- neither write check fires.
        store = MVCCStore()
        t = store.begin()
        t.put("x", 0)
        t.put("y", 0)
        t.commit()
        a, b = store.begin(), store.begin()
        a.get("y")
        b.get("x")
        a.put("x", -1)
        b.put("y", -1)
        self.assertTrue(a.commit())
        self.assertTrue(b.commit())
        reader = store.begin()
        self.assertLess(reader.get("x") + reader.get("y"), 0)  # invariant broken
        reader.abort()

    def test_read_validation_prevents_write_skew(self):
        store = MVCCStore()
        t = store.begin()
        t.put("x", 0)
        t.put("y", 0)
        t.commit()
        a, b = store.begin(serializable=True), store.begin(serializable=True)
        a.get("y")
        b.get("x")
        a.put("x", -1)
        b.put("y", -1)
        results = (a.commit(), b.commit())
        self.assertEqual(sorted(results), [False, True])  # exactly one survives

    def test_ended_transactions_reject_operations(self):
        store = MVCCStore()
        t = store.begin()
        t.put("k", 1)
        t.commit()
        with self.assertRaises(TransactionError):
            t.commit()
        with self.assertRaises(TransactionError):
            t.get("k")
        with self.assertRaises(TransactionError):
            t.put("k", 2)

    def test_repeated_writes_in_one_txn_make_one_version(self):
        store = MVCCStore()
        t = store.begin()
        t.put("k", 1)
        t.put("k", 2)
        t.put("k", 3)
        t.commit()
        self.assertEqual(store.version_count("k"), 1)
        reader = store.begin()
        self.assertEqual(reader.get("k"), 3)
        reader.abort()


class VacuumTests(unittest.TestCase):
    def test_vacuum_keeps_active_snapshots_alive(self):
        store = MVCCStore()
        for i in range(5):
            t = store.begin()
            t.put("k", i)
            t.commit()
        old = store.begin()  # pins the snapshot where k == 4
        self.assertEqual(old.get("k"), 4)
        t = store.begin()
        t.put("k", 99)
        t.commit()
        self.assertEqual(store.version_count("k"), 6)

        store.vacuum()
        self.assertEqual(old.get("k"), 4)  # pinned reader unaffected
        reader = store.begin()
        self.assertEqual(reader.get("k"), 99)  # newest still there
        reader.abort()
        self.assertEqual(store.version_count("k"), 2)

        old.abort()
        store.vacuum()
        self.assertEqual(store.version_count("k"), 1)

    def test_vacuum_is_invisible(self):
        # Everything a new transaction can observe survives a vacuum.
        store = MVCCStore()
        for i in range(3):
            t = store.begin()
            t.put("a", i)
            t.put("b", i * 10)
            t.commit()
        before = store.contents()
        store.vacuum()
        self.assertEqual(store.contents(), before)
        self.assertEqual(store.total_versions(), 2)


# ---------------------------------------------------------------------------
# Differential and property tests.
# ---------------------------------------------------------------------------


class DifferentialTests(unittest.TestCase):
    def check_mode(self, serializable):
        keys = ["a", "b", "c", "d"]
        for seed in range(60):
            with self.subTest(seed=seed, serializable=serializable):
                rng = random.Random(seed)
                schedule = random_schedule(rng, rng.randint(2, 6), keys, 5, serializable)
                got = run_schedule(MVCCStore(), schedule)
                want = run_schedule(CopyOracle(), schedule)
                self.assertEqual(got.outcomes, want.outcomes)
                self.assertEqual(got.contents, want.contents)

    def test_matches_copy_oracle_si(self):
        self.check_mode(serializable=False)

    def test_matches_copy_oracle_serializable(self):
        self.check_mode(serializable=True)


class SerializabilityTests(unittest.TestCase):
    def collect(self, serializable, seeds=40):
        runs = []
        for seed in range(seeds):
            rng = random.Random(seed)
            schedule = random_schedule(rng, rng.randint(2, 4), ["a", "b", "c"], 4, serializable)
            runs.append((seed, run_schedule(MVCCStore(), schedule)))
        return runs

    def test_si_histories_can_be_non_serializable(self):
        # SI is not serializable in general: at least one random history
        # must admit no equivalent serial order.
        verdicts = [is_serializable(run) for _, run in self.collect(serializable=False)]
        self.assertIn(False, verdicts)

    def test_serializable_mode_histories_are_serializable(self):
        for seed, run in self.collect(serializable=True):
            verdict = is_serializable(run)
            if verdict is None:
                continue
            self.assertTrue(verdict, msg=f"seed {seed} produced a non-serializable history")

    def test_checker_accepts_a_serial_history(self):
        store = MVCCStore()
        run = run_schedule(
            store,
            [
                ("begin", 0, False),
                ("put", 0, "a", 1),
                ("commit", 0),
                ("begin", 1, False),
                ("get", 1, "a"),
                ("commit", 1),
            ],
        )
        self.assertTrue(is_serializable(run))
        self.assertEqual(run.contents, {"a": 1})


if __name__ == "__main__":
    unittest.main()
