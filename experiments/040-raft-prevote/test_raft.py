"""Tests for experiment 040 -- Raft pre-vote and check-quorum.

Style: invariants over examples.  Every simulated tick runs the 034
safety checkers, and the two new features are tested by *contrast* --
the same scenario run with the feature off and on, asserting the
difference it is supposed to make:

  * pre-vote: an isolated node's term does not inflate, and its return
    does not depose the leader.
  * check-quorum: a partitioned leader stops claiming leadership, and
    a healthy one never does.
"""

import random
import unittest

from raft import (
    AppendEntries,
    Cluster,
    Entry,
    PreVote,
    PreVoteResponse,
    RequestVote,
)


def assert_converged(test, cluster):
    logs = {
        tuple((e.index, e.term, e.command) for e in n.log)
        for n in cluster.nodes.values()
    }
    test.assertEqual(1, len(logs), "logs diverged")
    applied = {tuple(n.applied) for n in cluster.nodes.values()}
    test.assertEqual(1, len(applied), "applied sequences diverged")


def settle(cluster, ticks=1500):
    """Heal, restart, force one fresh entry, run."""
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


def stabilise(cluster, ticks=300):
    cluster.run(ticks)
    leader = cluster.leader()
    assert leader is not None
    return leader


class PreVoteRuleTests(unittest.TestCase):
    """The voter side of pre-vote, as unit rules."""

    def fresh_node(self, **kwargs):
        cluster = Cluster(nodes=3, seed=0, **kwargs)
        return cluster, cluster.nodes[0]

    def test_prevote_never_changes_term_or_vote(self):
        cluster, node = self.fresh_node()
        node.current_term = 5
        node.voted_for = 1
        node.last_leader_contact = cluster.now  # fresh leader: denied

        node.handle(PreVote(6, 2, 0, 0))

        # A pre-vote is answered, never adopted.
        self.assertEqual(5, node.current_term)
        self.assertEqual(1, node.voted_for)

    def test_prevote_denied_while_leader_is_fresh(self):
        cluster, node = self.fresh_node()
        node.last_leader_contact = cluster.now  # a heartbeat just arrived
        node.handle(PreVote(node.current_term + 1, 2, 0, 0))
        responses = [
            m for _, _, _, m in cluster.queue if isinstance(m, PreVoteResponse)
        ]
        self.assertEqual([PreVoteResponse(node.current_term, 0, False)], responses)

    def test_prevote_granted_after_lease_expires(self):
        cluster, node = self.fresh_node()
        # Heard from a leader, but longer ago than our own election timeout.
        node.last_leader_contact = cluster.now - node.election_timeout - 1
        node.handle(PreVote(node.current_term + 1, 2, 0, 0))
        responses = [
            m for _, _, _, m in cluster.queue if isinstance(m, PreVoteResponse)
        ]
        self.assertEqual([PreVoteResponse(node.current_term, 0, True)], responses)

    def test_prevote_granted_when_no_leader_ever_heard(self):
        cluster, node = self.fresh_node()
        node.handle(PreVote(node.current_term + 1, 2, 0, 0))
        responses = [
            m for _, _, _, m in cluster.queue if isinstance(m, PreVoteResponse)
        ]
        self.assertEqual([PreVoteResponse(node.current_term, 0, True)], responses)

    def test_prevote_denied_for_stale_log(self):
        cluster, node = self.fresh_node()
        node.log = [Entry(1, 3, "x")]  # last term 3, last index 1
        node.handle(PreVote(node.current_term + 1, 2, 0, 3))  # shorter log
        responses = [m for _, _, _, m in cluster.queue if isinstance(m, PreVoteResponse)]
        self.assertEqual([PreVoteResponse(node.current_term, 0, False)], responses)

    def test_prevote_denied_for_stale_hypothetical_term(self):
        cluster, node = self.fresh_node()
        node.current_term = 5
        node.handle(PreVote(5, 2, 0, 0))  # not newer than what we know
        responses = [m for _, _, _, m in cluster.queue if isinstance(m, PreVoteResponse)]
        self.assertEqual([PreVoteResponse(5, 0, False)], responses)

    def test_leader_denies_prevote_and_stays_leader(self):
        # The disruption bug: a returning node's higher *real* term forces
        # the leader out.  A higher *hypothetical* term must not.
        cluster = Cluster(nodes=3, seed=0)
        leader = stabilise(cluster)
        term = leader.current_term

        leader.handle(PreVote(term + 1, (leader.id + 1) % 3, 99, 99))

        self.assertEqual("leader", leader.state)
        self.assertEqual(term, leader.current_term)


class TermInflationTests(unittest.TestCase):
    def test_terms_do_not_inflate_in_minority(self):
        peaks = {}
        for pre_vote in (False, True):
            cluster = Cluster(nodes=5, seed=0, pre_vote=pre_vote)
            # A minority of two can never elect -- it can only campaign.
            cluster.partition([{0, 1}, {2, 3, 4}])
            cluster.run(500)
            peaks[pre_vote] = max(
                cluster.nodes[i].current_term for i in (0, 1)
            )
        self.assertGreaterEqual(peaks[False], 10)  # classic term inflation
        self.assertLessEqual(peaks[True], 1)  # pre-vote: no term adopted

    def test_healed_minority_does_not_disrupt_leader(self):
        outcomes: dict[bool, dict] = {}
        for pre_vote in (False, True):
            cluster = Cluster(nodes=5, seed=0, pre_vote=pre_vote)
            leader = stabilise(cluster)
            before = (leader.id, leader.current_term)
            follower = next(n for n in cluster.nodes.values() if n.id != leader.id)
            cluster.partition([{follower.id}, set(range(5)) - {follower.id}])
            cluster.run(400)
            cluster.heal()
            cluster.run(400)
            after = cluster.leader()
            outcomes[pre_vote] = {
                "before": before,
                "max_term": max(n.current_term for n in cluster.nodes.values()),
                "after": (after.id, after.current_term) if after else None,
            }

        # Without pre-vote the returning node's inflated term forces a new
        # election; with it, the leader is untouched.
        self.assertGreater(outcomes[False]["max_term"], outcomes[False]["before"][1])
        self.assertEqual(outcomes[True]["before"], outcomes[True]["after"])


class CheckQuorumTests(unittest.TestCase):
    def test_partitioned_leader_steps_down(self):
        results = {}
        for check_quorum in (False, True):
            cluster = Cluster(nodes=5, seed=1, check_quorum=check_quorum)
            leader = stabilise(cluster)
            term = leader.current_term
            minority = {leader.id, (leader.id + 1) % 5}
            cluster.partition([minority, set(range(5)) - minority])
            cluster.run(120)
            # A stale leader keeps accepting writes it can never commit.
            accepted = leader.propose("into-the-void")
            results[check_quorum] = (leader.state, leader.current_term, term, accepted)

        state_off, _, _, accepted_off = results[False]
        state_on, term_after, term_before, accepted_on = results[True]
        self.assertEqual("leader", state_off)  # stale leader forever
        self.assertIsNotNone(accepted_off)  # ...still taking writes
        self.assertNotEqual("leader", state_on)  # gave up the claim
        self.assertIsNone(accepted_on)  # ...and no longer takes writes
        self.assertEqual(term_before, term_after)  # without inflating the term

    def test_healthy_leader_is_not_deposed(self):
        cluster = Cluster(nodes=5, seed=0, loss=0.05)
        leader = stabilise(cluster)
        before = (leader.id, leader.current_term)
        cluster.run(500)
        after = cluster.leader()
        self.assertIsNotNone(after)
        self.assertEqual(before, (after.id, after.current_term))
        self.assertEqual([], cluster.violations)

    def test_rejoined_old_leader_becomes_follower(self):
        cluster = Cluster(nodes=5, seed=1)
        leader = stabilise(cluster)
        minority = {leader.id, (leader.id + 1) % 5}
        cluster.partition([minority, set(range(5)) - minority])
        cluster.run(200)
        cluster.heal()
        cluster.run(400)
        self.assertNotEqual("leader", leader.state)
        self.assertIsNotNone(cluster.leader())
        self.assertEqual([], cluster.violations)


class SafetyInvariantTests(unittest.TestCase):
    """034's invariants, with both new features on."""

    def test_election_safety_under_loss(self):
        for seed in range(10):
            cluster = Cluster(nodes=5, seed=seed, loss=0.1)
            cluster.run(600)
            self.assertEqual([], cluster.violations, f"seed {seed}")
            self.assertIsNotNone(cluster.leader(), f"seed {seed}")

    def test_leader_elected_under_heavy_loss(self):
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
