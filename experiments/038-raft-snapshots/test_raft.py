"""Tests for experiment 037 -- Raft snapshots and membership change.

Style: invariants over examples.  Every simulated tick runs the safety
checkers (election safety, leader completeness, log matching, state
machine safety, vote stability, snapshot sanity), so a violation
anywhere in a long random history is caught at the moment it happens.

The two new features each get their own group:

  * SnapshotTests   -- compaction, InstallSnapshot, restart from a snapshot.
  * MembershipTests -- add/remove one server, quorum rules, a removed
                       server that never learned it was removed.
"""

import random
import unittest

from raft import (
    AppendEntries,
    Cluster,
    Entry,
    InstallSnapshot,
    RequestVote,
    Snapshot,
)


def assert_converged(test, cluster):
    """All members agree on the history and on the applied commands."""
    leader = leader_of(test, cluster)
    ids = set(leader.config or ())
    logs = {tuple(n.history()) for i, n in cluster.nodes.items() if i in ids}
    test.assertEqual(1, len(logs), "logs diverged")
    applied = {tuple(n.applied) for i, n in cluster.nodes.items() if i in ids}
    test.assertEqual(1, len(applied), "applied sequences diverged")


def leader_of(test, cluster):
    """The cluster's current leader, narrowed from Optional."""
    leader = cluster.leader()
    test.assertIsNotNone(leader, "expected a leader")
    assert leader is not None
    return leader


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
            cluster = Cluster(nodes=5, seed=seed, loss=0.1, snapshot_threshold=6)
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
        leader = leader_of(self, cluster)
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
        leader = leader_of(self, cluster)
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
        cluster = Cluster(nodes=5, seed=3, snapshot_threshold=8)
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
                self.assertEqual(entry, node.history()[index - 1])


class RecoveryTests(unittest.TestCase):
    def test_restarted_follower_catches_up(self):
        cluster = Cluster(nodes=5, seed=5, snapshot_threshold=7)
        cluster.run(200)
        follower = next(n for n in cluster.nodes.values() if n.state == "follower")
        cluster.crash(follower.id)
        for i in range(3):
            cluster.propose(f"while-down-{i}")
            cluster.run(60)
        cluster.restart(follower.id)
        cluster.run(800)

        self.assertEqual([], cluster.violations)
        leader = leader_of(self, cluster)
        self.assertIsNotNone(leader)
        assert leader is not None
        self.assertEqual(leader.history(), follower.history())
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

    def test_voter_rejects_candidate_outside_config(self):
        # The up-to-date check would happily pass here (the candidate's log
        # is long), so only the membership rule can deny the vote.
        cluster = Cluster(nodes=3, seed=0)
        node = cluster.nodes[0]
        node.config = (0, 1)  # it has learned that 2 was removed

        node.handle(RequestVote(7, 2, 10, 5))
        self.assertIsNone(node.voted_for)

        node.handle(RequestVote(7, 1, 10, 5))
        self.assertEqual(1, node.voted_for)

    def test_server_outside_its_config_does_not_campaign(self):
        cluster = Cluster(nodes=3, seed=0)
        node = cluster.nodes[1]
        node.config = (0, 2)  # 1 has been removed
        node.election_deadline = 0
        cluster.run(1)
        self.assertEqual("follower", node.state)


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


class SnapshotTests(unittest.TestCase):
    def test_compaction_bounds_the_log(self):
        cluster = Cluster(nodes=3, seed=0, snapshot_threshold=5)
        cluster.run(100)
        for i in range(30):
            cluster.propose(f"c{i}")
            cluster.run(10)
        leader = leader_of(self, cluster)
        self.assertIsNotNone(leader)
        assert leader is not None

        self.assertGreater(leader.base, 0)
        self.assertLess(len(leader.log), leader.last_index)
        self.assertLessEqual(leader.snapshot.last_index, leader.commit_index)
        # The history survives compaction intact and contiguous.
        self.assertEqual(
            list(range(1, leader.last_index + 1)),
            [e.index for e in leader.history()],
        )
        self.assertEqual([], cluster.violations)

    def test_lagging_follower_catches_up_from_snapshot(self):
        cluster = Cluster(nodes=3, seed=0, snapshot_threshold=5)
        cluster.run(100)
        follower = next(n for n in cluster.nodes.values() if n.state == "follower")
        cluster.crash(follower.id)
        frozen = follower.last_index
        for i in range(40):
            cluster.propose(f"c{i}")
            cluster.run(10)
        leader = leader_of(self, cluster)
        self.assertGreater(leader.base, 0)
        self.assertEqual(frozen, follower.last_index)  # it missed everything since

        installs_before = cluster.installs
        cluster.restart(follower.id)
        cluster.run(800)

        self.assertGreater(cluster.installs, installs_before)  # really a snapshot
        self.assertGreater(follower.base, 0)
        leader = leader_of(self, cluster)
        self.assertEqual(leader.history(), follower.history())
        self.assertEqual(leader.applied, follower.applied)
        self.assertEqual([], cluster.violations)

    def test_stale_snapshot_is_ignored(self):
        cluster = Cluster(nodes=2, seed=0)
        node = cluster.nodes[1]
        node.commit_index = 100
        node.last_applied = 100
        stale = Snapshot(
            50, 1, tuple(Entry(i, 1, f"old-{i}") for i in range(1, 51)), (0, 1)
        )

        node.handle(InstallSnapshot(5, 0, stale))

        self.assertIsNone(node.snapshot)
        self.assertEqual(100, node.commit_index)
        self.assertEqual([], node.applied)

    def test_restart_from_snapshot_keeps_state_machine(self):
        cluster = Cluster(nodes=3, seed=0, snapshot_threshold=3)
        cluster.run(100)
        for i in range(20):
            cluster.propose(f"c{i}")
            cluster.run(10)
        leader = leader_of(self, cluster)
        self.assertGreater(leader.base, 0)
        applied_before = list(leader.applied)
        base = leader.base

        leader.restart()
        # The snapshot's entries are known committed, so they are the
        # starting point of the recovered state machine.
        self.assertEqual(base, leader.commit_index)
        self.assertEqual(applied_before[: len(leader.applied)], leader.applied)

        cluster.run(600)
        self.assertEqual(applied_before, leader.applied)
        self.assertEqual([], cluster.violations)

    def test_snapshot_carries_config(self):
        cluster = Cluster(nodes=5, seed=0, snapshot_threshold=4)
        cluster.run(100)
        victim = 4
        cluster.crash(victim)
        index = cluster.propose_config((0, 1, 2, 3))
        self.assertIsNotNone(index)
        cluster.run(200)
        # Enough further traffic that compaction passes the config entry.
        for i in range(10):
            cluster.propose(f"after-{i}")
            cluster.run(20)
        leader = leader_of(self, cluster)
        self.assertGreater(leader.base, index)  # the config entry is compacted

        cluster.restart(victim)
        cluster.run(500)
        node = cluster.nodes[victim]
        self.assertGreater(node.base, 0)  # restored from a snapshot
        # The snapshot told it the configuration -- and that it is not in it.
        self.assertEqual((0, 1, 2, 3), node.config)

        term = node.current_term
        cluster.run(500)
        self.assertEqual(term, node.current_term)  # it never campaigns
        self.assertNotEqual("leader", node.state)
        self.assertEqual([], cluster.violations)


class MembershipTests(unittest.TestCase):
    def test_add_server_catches_up(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        for i in range(5):
            cluster.propose(f"pre-{i}")
        cluster.run(100)

        cluster.add_server(3)
        index = cluster.propose_config((0, 1, 2, 3))
        self.assertIsNotNone(index)
        cluster.run(800)

        new = cluster.nodes[3]
        self.assertEqual((0, 1, 2, 3), new.config)
        self.assertEqual([], cluster.violations)
        assert_converged(self, cluster)

    def test_remove_server_commits_with_new_config(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        leader = leader_of(self, cluster)
        victim = next(n for n in cluster.nodes.values() if n.id != leader.id)
        remaining = tuple(sorted(set(range(3)) - {victim.id}))

        index = leader.propose_config(remaining)
        self.assertIsNotNone(index)
        cluster.run(400)

        self.assertGreaterEqual(leader.commit_index, index)
        self.assertEqual(remaining, victim.config)  # it learned the change
        # The two-server cluster still elects and commits.
        after = cluster.propose("after-removal")
        self.assertIsNotNone(after)
        cluster.run(200)
        self.assertGreaterEqual(cluster.leader().commit_index, after)
        self.assertEqual([], cluster.violations)

    def test_one_change_at_a_time(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        leader = leader_of(self, cluster)

        first = leader.propose_config((0, 1, 2, 3))
        self.assertIsNotNone(first)
        # The first change has not committed, so the next is refused --
        # two overlapping changes would have no joint-majority argument.
        self.assertIsNone(leader.propose_config((0, 1, 2)))

        cluster.run(400)
        self.assertIsNotNone(leader.propose_config((0, 1, 2)))

    def test_two_server_change_refused(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        self.assertIsNone(cluster.leader().propose_config((0, 1, 2, 3, 4)))

    def test_removed_server_cannot_commit(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        leader = leader_of(self, cluster)
        victim = next(n for n in cluster.nodes.values() if n.id != leader.id)
        other = next(
            n for n in cluster.nodes.values() if n.id not in (leader.id, victim.id)
        )

        # The victim is down while it is removed, so it never learns it.
        cluster.crash(victim.id)
        index = leader.propose_config(tuple(sorted(set(range(3)) - {victim.id})))
        cluster.run(300)
        self.assertGreaterEqual(leader.commit_index, index)

        cluster.restart(victim.id)
        self.assertEqual((0, 1, 2), victim.config)  # still believes it is a member

        # Under the OLD configuration {0,1,2}, the pair (victim, other) is a
        # majority -- the dangerous case the single-server-change argument
        # has to survive.
        cluster.partition([{victim.id, other.id}, {leader.id}])
        committed_before = dict(cluster.committed_records)
        cluster.run(1200)

        self.assertNotIn(victim.id, cluster.leaders.values())
        # And nothing new was committed while it tried: the other member
        # refuses to vote it in.
        self.assertEqual(set(committed_before), set(cluster.committed_records))
        self.assertEqual([], cluster.violations)

    def test_leader_removing_itself_steps_down(self):
        cluster = Cluster(nodes=3, seed=0)
        cluster.run(100)
        leader = leader_of(self, cluster)
        index = leader.propose_config(
            tuple(sorted(set(range(3)) - {leader.id}))
        )
        self.assertIsNotNone(index)
        cluster.run(400)

        self.assertGreaterEqual(cluster.nodes[leader.id].commit_index, index)
        self.assertEqual("follower", leader.state)
        self.assertIsNotNone(cluster.leader())
        self.assertNotEqual(leader.id, cluster.leader().id)
        self.assertEqual([], cluster.violations)


class FuzzTests(unittest.TestCase):
    def test_random_history(self):
        # Random interleavings of proposals, crashes, restarts, partitions,
        # membership changes and snapshot churn; invariants checked after
        # every step, convergence required once the dust settles.
        for seed in range(4):
            cluster = Cluster(nodes=5, seed=seed, loss=0.1, snapshot_threshold=6)
            rng = random.Random(1000 + seed)
            cluster.run(150)
            for _ in range(30):
                op = rng.choice(
                    [
                        "propose",
                        "propose",
                        "propose",
                        "crash",
                        "restart",
                        "partition",
                        "heal",
                        "add",
                        "remove",
                        "run",
                    ]
                )
                leader = cluster.leader()  # may be None while partitioned
                if op == "propose":
                    cluster.propose(f"s{seed}-{rng.randrange(10 ** 6)}")
                elif op == "crash":
                    cluster.crash(rng.choice(list(cluster.nodes)))
                elif op == "restart":
                    cluster.restart(rng.choice(list(cluster.nodes)))
                elif op == "partition":
                    ids = list(cluster.nodes)
                    rng.shuffle(ids)
                    cut = rng.randint(1, len(ids) - 1)
                    cluster.partition([set(ids[:cut]), set(ids[cut:])])
                elif op == "heal":
                    cluster.heal()
                elif op == "add" and leader is not None and leader.config is not None:
                    new = next(
                        (i for i in range(7) if i not in cluster.nodes), None
                    )
                    if new is not None:
                        cluster.add_server(new)
                        leader.propose_config(
                            tuple(sorted(set(leader.config) | {new}))
                        )
                elif op == "remove" and leader is not None and leader.config is not None:
                    candidates = [
                        i
                        for i in leader.config
                        if i != leader.id and len(leader.config) > 3
                    ]
                    if candidates:
                        victim = rng.choice(candidates)
                        leader.propose_config(
                            tuple(sorted(set(leader.config) - {victim}))
                        )
                cluster.run(rng.randint(20, 80))
                self.assertEqual([], cluster.violations, f"seed {seed}")

            settle(cluster, ticks=2000)
            self.assertEqual([], cluster.violations, f"seed {seed}")
            assert_converged(self, cluster)


if __name__ == "__main__":
    unittest.main()
