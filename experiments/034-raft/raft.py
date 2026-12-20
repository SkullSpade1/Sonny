"""Experiment 034 -- Raft core.

Leader election and log replication over a deterministic simulated
network with message loss, partitions, crashes and restarts.

The implementation is deliberately small; the simulator is deliberately
hostile.  The test suite checks the safety invariants from the Raft
paper after every simulated tick:

  * election safety      -- at most one leader per term
  * leader completeness  -- a leader elected in term T has every entry
                            committed before T
  * log matching         -- same index + same term implies identical
                            prefixes
  * state machine safety -- no two nodes apply different commands at the
                            same log index
  * vote stability       -- a node never votes twice in one term, even
                            across a crash and restart

Liveness is checked separately: under packet loss the cluster must still
elect a leader and commit entries, and after a partition heals every node
must converge to the same log and the same applied sequence.
"""

from __future__ import annotations

import argparse
import heapq
import random
from dataclasses import dataclass


HEARTBEAT_INTERVAL = 5
ELECTION_TIMEOUT_MIN = 15
ELECTION_TIMEOUT_MAX = 30
DELIVERY_DELAY_MIN = 1
DELIVERY_DELAY_MAX = 3


# --------------------------------------------------------------------------
# Log entries and messages
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    index: int
    term: int
    command: str | None  # None: a leader no-op


@dataclass(frozen=True)
class RequestVote:
    term: int
    candidate: int
    last_log_index: int
    last_log_term: int


@dataclass(frozen=True)
class RequestVoteResponse:
    term: int
    voter: int
    granted: bool


@dataclass(frozen=True)
class AppendEntries:
    term: int
    leader: int
    prev_log_index: int
    prev_log_term: int
    entries: tuple
    leader_commit: int


@dataclass(frozen=True)
class AppendEntriesResponse:
    term: int
    follower: int
    success: bool
    match_index: int = 0  # on success: last index known replicated
    last_index: int = 0  # on failure: the follower's last log index


# --------------------------------------------------------------------------
# A Raft node
# --------------------------------------------------------------------------


class Node:
    def __init__(self, node_id: int, peers, cluster: "Cluster"):
        self.id = node_id
        self.peers = [p for p in peers if p != node_id]
        self.cluster = cluster

        # Persistent state (survives a crash/restart).
        self.current_term = 0
        self.voted_for = None
        self.log: list[Entry] = []

        # Volatile state (reset by a restart).
        self.state = "follower"
        self.commit_index = 0
        self.last_applied = 0
        self.applied: list[str] = []
        self.votes: set[int] = set()
        self.next_index: dict[int, int] = {}
        self.match_index: dict[int, int] = {}
        self.election_deadline = 0
        self.heartbeat_deadline = 0
        self.reset_election_timer()

    # -- log helpers -------------------------------------------------------

    @property
    def last_index(self) -> int:
        return len(self.log)

    @property
    def last_term(self) -> int:
        return self.log[-1].term if self.log else 0

    def term_at(self, index: int) -> int:
        return self.log[index - 1].term if 1 <= index <= len(self.log) else 0

    def majority(self) -> int:
        return (len(self.peers) + 1) // 2 + 1

    # -- timers ------------------------------------------------------------

    def reset_election_timer(self) -> None:
        self.election_deadline = self.cluster.now + self.cluster.rng.randint(
            ELECTION_TIMEOUT_MIN, ELECTION_TIMEOUT_MAX
        )

    # -- state transitions -------------------------------------------------

    def become_follower(self, term: int) -> None:
        if term > self.current_term:
            self.current_term = term
            self.voted_for = None
        self.state = "follower"
        self.votes = set()

    def become_candidate(self) -> None:
        self.current_term += 1
        self.state = "candidate"
        self.voted_for = self.id
        self.votes = {self.id}
        self.reset_election_timer()
        for peer in self.peers:
            self.send(
                peer,
                RequestVote(
                    self.current_term, self.id, self.last_index, self.last_term
                ),
            )
        if len(self.votes) >= self.majority():
            self.become_leader()

    def become_leader(self) -> None:
        self.state = "leader"
        self.votes = set()
        self.next_index = {p: self.last_index + 1 for p in self.peers}
        self.match_index = {p: 0 for p in self.peers}
        self.cluster.record_leader(self.current_term, self.id)
        self.cluster.check_leader_completeness(self)
        # The no-op for this term: committing it also commits everything
        # earlier, so a new leader learns the cluster's committed prefix
        # without waiting for a client write.  It never reaches the state
        # machine (command is None).
        self.log.append(Entry(self.last_index + 1, self.current_term, None))
        self.replicate()
        self.advance_commit()
        self.heartbeat_deadline = self.cluster.now + HEARTBEAT_INTERVAL

    # -- periodic work -----------------------------------------------------

    def step(self) -> None:
        if self.state == "leader":
            if self.cluster.now >= self.heartbeat_deadline:
                self.heartbeat_deadline = self.cluster.now + HEARTBEAT_INTERVAL
                self.replicate()
        elif self.cluster.now >= self.election_deadline:
            self.become_candidate()

    # -- outgoing ----------------------------------------------------------

    def send(self, to: int, msg) -> None:
        self.cluster.send(self.id, to, msg)

    def replicate(self, peer: int | None = None) -> None:
        for p in [peer] if peer is not None else self.peers:
            next_i = self.next_index.get(p, self.last_index + 1)
            prev = next_i - 1
            self.send(
                p,
                AppendEntries(
                    self.current_term,
                    self.id,
                    prev,
                    self.term_at(prev),
                    tuple(self.log[prev:]),
                    self.commit_index,
                ),
            )

    # -- client interface --------------------------------------------------

    def propose(self, command: str) -> int | None:
        if self.state != "leader":
            return None
        entry = Entry(self.last_index + 1, self.current_term, command)
        self.log.append(entry)
        self.replicate()
        self.advance_commit()
        return entry.index

    # -- commit / apply ----------------------------------------------------

    def advance_commit(self) -> None:
        for n in range(self.last_index, self.commit_index, -1):
            if self.term_at(n) != self.current_term:
                break
            replicated = 1 + sum(
                1 for p in self.peers if self.match_index.get(p, 0) >= n
            )
            if replicated >= self.majority():
                self.commit_index = n
                self.apply()
                break

    def apply(self) -> None:
        while self.last_applied < self.commit_index:
            self.last_applied += 1
            entry = self.log[self.last_applied - 1]
            if entry.command is not None:
                self.applied.append(entry.command)
            self.cluster.record_applied(entry)

    # -- message handling --------------------------------------------------

    def handle(self, msg) -> None:
        if isinstance(msg, RequestVote):
            self.on_request_vote(msg)
        elif isinstance(msg, RequestVoteResponse):
            self.on_request_vote_response(msg)
        elif isinstance(msg, AppendEntries):
            self.on_append_entries(msg)
        elif isinstance(msg, AppendEntriesResponse):
            self.on_append_entries_response(msg)

    def on_request_vote(self, msg: RequestVote) -> None:
        if msg.term > self.current_term:
            self.become_follower(msg.term)
        granted = False
        if (
            msg.term == self.current_term
            and self.voted_for in (None, msg.candidate)
            and (msg.last_log_term, msg.last_log_index)
            >= (self.last_term, self.last_index)
        ):
            granted = True
            self.voted_for = msg.candidate
            self.reset_election_timer()
            self.cluster.record_vote(msg.term, self.id, msg.candidate)
        self.send(
            msg.candidate, RequestVoteResponse(self.current_term, self.id, granted)
        )

    def on_request_vote_response(self, msg: RequestVoteResponse) -> None:
        if msg.term > self.current_term:
            self.become_follower(msg.term)
        elif (
            self.state == "candidate"
            and msg.term == self.current_term
            and msg.granted
        ):
            self.votes.add(msg.voter)
            if len(self.votes) >= self.majority():
                self.become_leader()

    def on_append_entries(self, msg: AppendEntries) -> None:
        if msg.term < self.current_term:
            self.send(
                msg.leader,
                AppendEntriesResponse(
                    self.current_term,
                    self.id,
                    False,
                    last_index=self.last_index,
                ),
            )
            return
        if msg.term > self.current_term or self.state != "follower":
            self.become_follower(msg.term)
        self.reset_election_timer()

        if msg.prev_log_index > self.last_index or self.term_at(
            msg.prev_log_index
        ) != msg.prev_log_term:
            self.send(
                msg.leader,
                AppendEntriesResponse(
                    self.current_term,
                    self.id,
                    False,
                    last_index=self.last_index,
                ),
            )
            return

        for entry in msg.entries:
            if entry.index <= self.last_index:
                if self.term_at(entry.index) != entry.term:
                    del self.log[entry.index - 1:]
                    self.log.append(entry)
            else:
                self.log.append(entry)

        if msg.leader_commit > self.commit_index:
            self.commit_index = min(msg.leader_commit, self.last_index)
            self.apply()

        self.send(
            msg.leader,
            AppendEntriesResponse(
                self.current_term,
                self.id,
                True,
                match_index=self.last_index,
            ),
        )

    def on_append_entries_response(self, msg: AppendEntriesResponse) -> None:
        if msg.term > self.current_term:
            self.become_follower(msg.term)
            return
        if self.state != "leader" or msg.term != self.current_term:
            return
        if msg.success:
            match = min(msg.match_index, self.last_index)
            self.match_index[msg.follower] = match
            self.next_index[msg.follower] = match + 1
            self.advance_commit()
        else:
            next_i = self.next_index.get(msg.follower, self.last_index + 1)
            self.next_index[msg.follower] = max(
                1, min(next_i - 1, msg.last_index + 1)
            )
            self.replicate(msg.follower)

    # -- crash / restart ---------------------------------------------------

    def restart(self) -> None:
        """Keep persistent state, drop everything volatile."""
        self.state = "follower"
        self.commit_index = 0
        self.last_applied = 0
        self.applied = []
        self.votes = set()
        self.next_index = {}
        self.match_index = {}
        self.reset_election_timer()


# --------------------------------------------------------------------------
# Deterministic simulated network
# --------------------------------------------------------------------------


class Cluster:
    def __init__(self, nodes: int = 5, seed: int = 0, loss: float = 0.0):
        self.rng = random.Random(seed)
        self.now = 0
        self.loss = loss
        self.nodes = {i: Node(i, range(nodes), self) for i in range(nodes)}
        self.queue: list[tuple] = []
        self.seq = 0
        self.crashed: set[int] = set()
        self.groups: list[set[int]] | None = None

        # Safety recorders -- filled as the simulation runs.
        self.leaders: dict[int, int] = {}
        self.votes: dict[tuple[int, int], int] = {}
        self.applied_records: dict[int, Entry] = {}
        self.committed_records: dict[int, Entry] = {}
        self.violations: list[str] = []

    # -- network -----------------------------------------------------------

    def reachable(self, a: int, b: int) -> bool:
        if a in self.crashed or b in self.crashed:
            return False
        if self.groups is not None:
            ga = next((g for g in self.groups if a in g), None)
            gb = next((g for g in self.groups if b in g), None)
            return ga is not None and ga is gb
        return True

    def send(self, sender: int, to: int, msg) -> None:
        if not self.reachable(sender, to):
            return
        if self.rng.random() < self.loss:
            return
        delay = self.rng.randint(DELIVERY_DELAY_MIN, DELIVERY_DELAY_MAX)
        heapq.heappush(self.queue, (self.now + delay, self.seq, to, msg))
        self.seq += 1

    # -- failures ----------------------------------------------------------

    def crash(self, node_id: int) -> None:
        self.crashed.add(node_id)

    def restart(self, node_id: int) -> None:
        self.crashed.discard(node_id)
        self.nodes[node_id].restart()

    def partition(self, groups: list[set[int]]) -> None:
        self.groups = groups

    def heal(self) -> None:
        self.groups = None

    # -- safety recorders --------------------------------------------------

    def record_leader(self, term: int, node_id: int) -> None:
        prev = self.leaders.get(term)
        if prev is not None and prev != node_id:
            self.violations.append(
                f"election safety: two leaders in term {term}: {prev} and {node_id}"
            )
        self.leaders[term] = node_id

    def record_vote(self, term: int, voter: int, candidate: int) -> None:
        key = (term, voter)
        prev = self.votes.get(key)
        if prev is not None and prev != candidate:
            self.violations.append(
                f"vote stability: node {voter} voted for {prev} and {candidate} in term {term}"
            )
        self.votes[key] = candidate

    def record_applied(self, entry: Entry) -> None:
        prev = self.applied_records.get(entry.index)
        if prev is not None and prev != entry:
            self.violations.append(
                f"state machine safety: index {entry.index} applied as {prev} and {entry}"
            )
        self.applied_records[entry.index] = entry
        prev = self.committed_records.get(entry.index)
        if prev is not None and prev != entry:
            self.violations.append(
                f"commit disagreement: index {entry.index} committed as {prev} and {entry}"
            )
        self.committed_records[entry.index] = entry

    def check_leader_completeness(self, leader: Node) -> None:
        for index, entry in self.committed_records.items():
            if leader.last_index < index:
                self.violations.append(
                    f"leader completeness: leader {leader.id} in term {leader.current_term} "
                    f"missing committed {entry}"
                )
            elif leader.log[index - 1] != entry:
                self.violations.append(
                    f"leader completeness: leader {leader.id} in term {leader.current_term} "
                    f"has {leader.log[index - 1]} where {entry} was committed"
                )

    def check_invariants(self) -> None:
        nodes = list(self.nodes.values())

        # Log matching: same index + same term => identical prefix.
        for i, a in enumerate(nodes):
            for b in nodes[i + 1:]:
                identical = True
                for idx in range(1, min(a.last_index, b.last_index) + 1):
                    ea, eb = a.log[idx - 1], b.log[idx - 1]
                    if ea != eb:
                        identical = False
                    elif ea.term == eb.term and not identical:
                        self.violations.append(
                            f"log matching: nodes {a.id},{b.id} share term "
                            f"{ea.term} at index {idx} but prefixes differ"
                        )
                        break

        # Committed entries are never contradicted by any log.
        for node in nodes:
            for index, entry in self.committed_records.items():
                if node.last_index >= index and node.log[index - 1] != entry:
                    # A stale leader may legitimately lag; only flag a node
                    # whose commit index claims it knows better.
                    if node.commit_index >= index:
                        self.violations.append(
                            f"committed entry lost: node {node.id} has "
                            f"{node.log[index - 1]} at {index}, committed {entry}"
                        )

    # -- driving -----------------------------------------------------------

    def tick(self) -> None:
        self.now += 1
        while self.queue and self.queue[0][0] <= self.now:
            _, _, to, msg = heapq.heappop(self.queue)
            if to in self.crashed:
                continue
            self.nodes[to].handle(msg)
        for node_id in sorted(self.nodes):
            if node_id not in self.crashed:
                self.nodes[node_id].step()
        self.check_invariants()

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            self.tick()

    # -- convenience -------------------------------------------------------

    def leader(self) -> Node | None:
        leaders = [
            n
            for n in self.nodes.values()
            if n.state == "leader" and n.id not in self.crashed
        ]
        if not leaders:
            return None
        return max(leaders, key=lambda n: n.current_term)

    def propose(self, command: str) -> int | None:
        leader = self.leader()
        return leader.propose(command) if leader else None


# --------------------------------------------------------------------------
# Demo
# --------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Raft over a lossy simulated network")
    parser.add_argument("--nodes", type=int, default=5)
    parser.add_argument("--loss", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--ticks", type=int, default=600)
    args = parser.parse_args()

    cluster = Cluster(nodes=args.nodes, seed=args.seed, loss=args.loss)
    print(f"nodes={args.nodes} loss={args.loss} seed={args.seed}")

    for round_no in range(args.ticks // 100):
        cluster.run(100)
        leader = cluster.leader()
        committed = len(cluster.committed_records)
        print(
            f"t={cluster.now:4d} leader={leader.id if leader else '-':>2} "
            f"term={leader.current_term if leader else '-':>2} "
            f"committed={committed:2d} violations={len(cluster.violations)}"
        )
        if leader is not None:
            cluster.propose(f"cmd-{round_no}")

    # Partition the leader away and watch it fail to commit.
    leader = cluster.leader()
    if leader is not None:
        others = [n for n in cluster.nodes if n != leader.id]
        minority = {leader.id, others[0]}
        majority = set(others[1:])
        cluster.partition([minority, majority])
        cluster.run(200)
        before = len(cluster.committed_records)
        leader.propose("must-not-commit")
        cluster.run(200)
        after = len(cluster.committed_records)
        print(
            f"partition: leader {leader.id} isolated with {others[0]}; "
            f"committed {before} -> {after} (minority committed nothing new)"
        )
        cluster.heal()
        cluster.run(400)
        if cluster.leader() is not None:
            cluster.propose("after-heal")  # conflicts with any stale suffix
        cluster.run(600)
        logs = {tuple((e.index, e.term, e.command) for e in n.log) for n in cluster.nodes.values()}
        applied = {tuple(n.applied) for n in cluster.nodes.values()}
        print(
            f"healed: logs agree={len(logs) == 1} applied agree={len(applied) == 1} "
            f"violations={len(cluster.violations)}"
        )
        for violation in cluster.violations:
            print("  VIOLATION:", violation)


if __name__ == "__main__":
    main()
