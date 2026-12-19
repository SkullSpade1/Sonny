"""Tests for experiment 034 -- Raft core.

Style: invariants over examples.  Every simulated tick runs the safety
checkers, so a violation anywhere in a long random history is caught at
the moment it happens -- not just in the final state.
"""

import random
import unittest

from raft import AppendEntries, Cluster, Entry, RequestVote


def assert_converged(test, cluster):
    logs = {
        tuple((e.index, e.term, e.command) for e in n.log)
        for n in cluster.nodes.values()
    }
    test.assertEqual(1, len(logs), "logs diverged")
    applied = {tuple(n.applied) for n in cluster.nodes.values()}
    test.assertEqual(1, len(applied), "applied sequences diverged")


def settle(cluster, ticks=1500):
    """Heal, restart, force one fresh entry, run.

    The fresh entry is what truncates any lingering uncommitted suffix on
    a follower (Raft only truncates on a conflict), so afterwards the logs
    are expected to be identical everywhere.
    """
    cluster.heal()
    for node_id in list(cluster.crashed):
        cluster.restart(node_id)
    cluster.run(400)
    for _ in range(20):
        if cluster.leader() is not None:
            break
        cluster.run(100)
    cluster.propose("settle")
    cluster.run(ticks)


class SafetyInvariantTests(unittest.TestCase):
    def test_election_safety_under_loss(self):
        # One leader per term, checked on every tick of every run.
        for seed in range(10):
            cluster = Cluster(nodes=5, seed=seed, loss=0.1)
            cluster.run(600)
            self.assertEqual([], cluster.violations, f"seed {seed}")
            self.assertIsNotNone(cluster.leader(), f"seed {seed}")

    def test_leader_elected_under_heavy_loss(self):
        # Liveness is not guaranteed in general, but 25% loss is survivable.
        for seed in range(5):
            cluster = Cluster(nodes=5, seed=seed, loss=0.25)
            cluster.run(1500)
            self.assertIsNotNone(cluster.leader(), f"seed {seed}")
            self.assertEqual([], cluster.violations, f"seed {seed}")

    def test_single_node_cluster(self):
        cluster = Cluster(nodes=1, seed=0)
        cluster.run(50)
        leader = cluster.leader()
        self.assertIsNotNone(leader)
        assert leader is not None
        # Index 1 is the leader's no-op; the client entry lands at 2.
        self.assertEqual(2, cluster.propose("x"))
        self.assertEqual(2, leader.commit_index)
        self.assertEqual(["x"], leader.applied)


class PartitionTests(unittest.TestCase):
    def test_no_commit_without_majority(self):
        cluster = Cluster(nodes=5, seed=0)
        cluster.run(200)
        leader = cluster.leader()
        self.assertIsNotNone(leader)
        assert leader is not None
        cluster.partition([{leader.id}, set(range(5)) - {leader.id}])

        index = leader.propose("unreplicated")
        self.assertIsNotNone(index)
        assert index is not None
        cluster.run(300)
        self.assertLess(leader.commit_index, index)
        self.assertNotIn(
            "unreplicated", [e.command for e in cluster.committed_records.values()]
        )

        settle(cluster)
        self.assertEqual([], cluster.violations)
        assert_converged(self, cluster)
        # Note: "unreplicated" *may* legitimately end up committed here --
        # after the heal the old leader can win a later election and commit
        # it along with a fresh entry.  Raft guarantees committed entries
        # are never lost; it says nothing about uncommitted ones.

    def test_committed_entries_survive_partition(self):
        cluster = Cluster(nodes=5, seed=3)
        cluster.run(200)
        for i in range(5):
            cluster.propose(f"before-{i}")
        cluster.run(300)
        committed = dict(cluster.committed_records)
        self.assertGreaterEqual(len(committed), 5)

        old = cluster.leader()
        self.assertIsNotNone(old)
        assert old is not None
        minority = {old.id, (old.id + 1) % 5}
        cluster.partition([minority, set(range(5)) - minority])
        cluster.run(600)

        newer = cluster.leader()
        self.assertIsNotNone(newer)
        assert newer is not None
        self.assertNotEqual(old.id, newer.id)
        self.assertGreater(newer.current_term, old.current_term)
        cluster.propose("after-partition")
        cluster.run(300)

        cluster.heal()
        cluster.run(1000)
        self.assertEqual([], cluster.violations)
        for index, entry in committed.items():
            for node in cluster.nodes.values():
                self.assertGreaterEqual(node.last_index, index)
                self.assertEqual(entry, node.log[index - 1])


class RecoveryTests(unittest.TestCase):
    def test_restarted_follower_catches_up(self):
        cluster = Cluster(nodes=5, seed=5)
        cluster.run(200)
        follower = next(
            n for n in cluster.nodes.values() if n.state == "follower"
        )
        cluster.crash(follower.id)
        for i in range(3):
            cluster.propose(f"while-down-{i}")
            cluster.run(60)
        cluster.restart(follower.id)
        cluster.run(800)

        self.assertEqual([], cluster.violations)
        leader = cluster.leader()
        self.assertIsNotNone(leader)
        assert leader is not None
        self.assertEqual(leader.log, follower.log)
        self.assertEqual(leader.applied, follower.applied)


class VoteRuleTests(unittest.TestCase):
    def test_vote_persists_across_restart(self):
        cluster = Cluster(nodes=3, seed=0)
        node = cluster.nodes[0]
        node.current_term = 5
        node.voted_for = 1
        node.restart()

        # The term and the vote are persistent state.
        self.assertEqual(5, node.current_term)
        self.assertEqual(1, node.voted_for)

        # A different candidate in the same term is refused...
        node.handle(RequestVote(5, 2, 0, 0))
        self.assertEqual(1, node.voted_for)
        # ...the one it voted for is not.
        node.handle(RequestVote(5, 1, 0, 0))
        self.assertEqual(1, node.voted_for)

    def test_vote_up_to_date_rule(self):
        cluster = Cluster(nodes=3, seed=0)
        node = cluster.nodes[0]
        node.log = [Entry(1, 2, "x")]  # last term 2, last index 1
        node.current_term = 3

        node.handle(RequestVote(3, 1, 0, 1))  # stale log
        self.assertIsNone(node.voted_for)

        node.handle(RequestVote(3, 2, 1, 2))  # at least as up to date
        self.assertEqual(2, node.voted_for)


class LogMergeTests(unittest.TestCase):
    def test_append_entries_truncates_conflicting_suffix(self):
        cluster = Cluster(nodes=2, seed=0)
        follower = cluster.nodes[1]
        follower.current_term = 3
        follower.log = [Entry(1, 1, "a"), Entry(2, 1, "b"), Entry(3, 2, "c")]

        # Leader has [a] then a term-3 entry at index 2: b and c must go.
        follower.handle(AppendEntries(3, 0, 1, 1, (Entry(2, 3, "d"),), 0))
        self.assertEqual([Entry(1, 1, "a"), Entry(2, 3, "d")], follower.log)

    def test_matching_prefix_is_not_truncated(self):
        cluster = Cluster(nodes=2, seed=0)
        follower = cluster.nodes[1]
        follower.current_term = 3
        follower.log = [Entry(1, 1, "a"), Entry(2, 1, "b")]

        follower.handle(AppendEntries(3, 0, 2, 1, (), 0))
        self.assertEqual([Entry(1, 1, "a"), Entry(2, 1, "b")], follower.log)


class FuzzTests(unittest.TestCase):
    def test_random_history(self):
        # Random interleavings of proposals, crashes, restarts and
        # partitions; invariants are checked after every step and the
        # cluster must converge once the dust settles.
        for seed in range(6):
            cluster = Cluster(nodes=5, seed=seed, loss=0.1)
            rng = random.Random(1000 + seed)
            cluster.run(150)
            for _ in range(40):
                op = rng.choice(
                    [
                        "propose",
                        "propose",
                        "propose",
                        "crash",
                        "restart",
                        "partition",
                        "heal",
                        "run",
                    ]
                )
                if op == "propose":
                    cluster.propose(f"s{seed}-{rng.randrange(10 ** 6)}")
                elif op == "crash":
                    cluster.crash(rng.randrange(5))
                elif op == "restart":
                    cluster.restart(rng.randrange(5))
                elif op == "partition":
                    ids = list(range(5))
                    rng.shuffle(ids)
                    cut = rng.randint(1, 4)
                    cluster.partition([set(ids[:cut]), set(ids[cut:])])
                elif op == "heal":
                    cluster.heal()
                cluster.run(rng.randint(20, 80))
                self.assertEqual([], cluster.violations, f"seed {seed}")

            settle(cluster, ticks=2000)
            self.assertEqual([], cluster.violations, f"seed {seed}")
            assert_converged(self, cluster)


if __name__ == "__main__":
    unittest.main()
