"""Experiment 037 -- Raft snapshots and membership change.

Depth on 034: the same deterministic simulator, plus two features that
are where real Raft deployments actually get into trouble.

  * Log compaction -- the state machine is snapshotted and the log
    prefix discarded; a follower whose next entry is already compacted
    away is caught up with InstallSnapshot instead of AppendEntries.
  * Single-server membership changes -- the configuration is carried in
    the log, one server added or removed at a time, and elections and
    quorum counts always use the LATEST configuration in a server's log,
    committed or not.  The safety argument (any majority of the old
    configuration intersects any majority of the new one) is encoded as
    tests rather than assumed.

The invariants from 034 are checked after every simulated tick and
must survive both features: election safety, leader completeness, log
matching, state machine safety, vote stability.
"""

from __future__ import annotations

import argparse
import heapq
import random
from dataclasses import dataclass, field


HEARTBEAT_INTERVAL = 5
ELECTION_TIMEOUT_MIN = 15
ELECTION_TIMEOUT_MAX = 30
DELIVERY_DELAY_MIN = 1
DELIVERY_DELAY_MAX = 3


# --------------------------------------------------------------------------
# Log entries, snapshots and messages
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    index: int
    term: int
    command: str | None = None  # None: a no-op or a config entry
    config: tuple[int, ...] | None = None  # set: a configuration change


@dataclass(frozen=True)
class Snapshot:
    """The state machine at a point in the log.

    `entries` is every entry applied up to `last_index` -- for this
    experiment the state machine is just the applied history, so the
    snapshot is the history itself.  `config` is the configuration in
    effect at `last_index`, so a server restored from a snapshot knows
    the cluster it belongs to.
    """

    last_index: int
    last_term: int
    entries: tuple[Entry, ...]
    config: tuple[int, ...] | None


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


@dataclass(frozen=True)
class InstallSnapshot:
    term: int
    leader: int
    snapshot: Snapshot


@dataclass(frozen=True)
class InstallSnapshotResponse:
    term: int
    follower: int
    match_index: int  # what the follower now has at least up to


# --------------------------------------------------------------------------
# A Raft node
# --------------------------------------------------------------------------


class Node:
    def __init__(self, node_id: int, cluster: "Cluster", config=None):
        self.id = node_id
        self.cluster = cluster
        self.bootstrap_config = (
            tuple(sorted(config)) if config is not None else None
        )

        # Persistent state (survives a crash/restart): term, vote, log
        # and snapshot.
        self.current_term = 0
        self.voted_for = None
        self.log: list[Entry] = []
        self.snapshot: Snapshot | None = None

        # Volatile state (reset by a restart).
        self.state = "follower"
        self.commit_index = 0
        self.last_applied = 0
        self.applied_log: list[Entry] = []
        self.votes: set[int] = set()
        self.next_index: dict[int, int] = {}
        self.match_index: dict[int, int] = {}
        self.election_deadline = 0
        self.heartbeat_deadline = 0
        self.config: tuple[int, ...] | None = self.bootstrap_config
        self.reset_election_timer()

    # -- log helpers -------------------------------------------------------

    @property
    def peers(self) -> list[int]:
        return [p for p in self.cluster.nodes if p != self.id]

    @property
    def base(self) -> int:
        """Last index covered by the snapshot (0 when there is none)."""
        return self.snapshot.last_index if self.snapshot else 0

    @property
    def last_index(self) -> int:
        return self.log[-1].index if self.log else self.base

    @property
    def last_term(self) -> int:
        if self.log:
            return self.log[-1].term
        return self.snapshot.last_term if self.snapshot else 0

    @property
    def applied(self) -> list[str]:
        """Applied commands -- what the state machine has executed."""
        return [e.command for e in self.applied_log if e.command is not None]

    def term_at(self, index: int) -> int | None:
        """Term of entry `index`; None if it lies below the snapshot."""
        if index < self.base:
            return None
        if index == self.base:
            return self.snapshot.last_term if self.snapshot else 0
        if index > self.last_index:
            return 0
        return self.log[index - 1 - self.base].term

    def entry(self, index: int) -> Entry | None:
        if index <= self.base or index > self.last_index:
            return None
        return self.log[index - 1 - self.base]

    def history(self) -> list[Entry]:
        """Every entry from index 1 regardless of compaction."""
        return (list(self.snapshot.entries) if self.snapshot else []) + list(self.log)

    def majority(self) -> int:
        if self.config is None:
            return len(self.peers) + 2  # unreachable: nobody can win
        return len(self.config) // 2 + 1

    def config_at(self, index: int) -> tuple[int, ...] | None:
        config = self.snapshot.config if self.snapshot else self.bootstrap_config
        for entry in self.log:
            if entry.index > index:
                break
            if entry.config is not None:
                config = entry.config
        return config

    def refresh_config(self) -> None:
        """Recompute the latest configuration in the log."""
        for entry in reversed(self.log):
            if entry.config is not None:
                self.config = entry.config
                return
        if self.snapshot is not None and self.snapshot.config is not None:
            self.config = self.snapshot.config
            return
        self.config = self.bootstrap_config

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
        # without waiting for a client write.
        self.log.append(Entry(self.last_index + 1, self.current_term))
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
            # Rule 4 of section 6: a server not in its own latest
            # configuration must not campaign.  A server that does not
            # know any configuration (freshly added) stays quiet too.
            if self.config is not None and self.id in self.config:
                self.become_candidate()

    # -- outgoing ----------------------------------------------------------

    def send(self, to: int, msg) -> None:
        self.cluster.send(self.id, to, msg)

    def replicate(self, peer: int | None = None) -> None:
        for p in [peer] if peer is not None else self.peers:
            next_i = self.next_index.get(p, self.last_index + 1)
            if next_i <= self.base and self.snapshot is not None:
                # The entry the follower needs is already compacted away.
                self.send(p, InstallSnapshot(self.current_term, self.id, self.snapshot))
                continue
            prev = next_i - 1
            prev_term = self.term_at(prev)
            assert prev_term is not None  # next_i > base, so prev >= base
            self.send(
                p,
                AppendEntries(
                    self.current_term,
                    self.id,
                    prev,
                    prev_term,
                    tuple(self.log[prev - self.base:]),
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

    def propose_config(self, new_config) -> int | None:
        """Single-server change: add or remove exactly one server.

        Refused unless the leader knows a configuration, the change is
        exactly one server, and the previous config entry (if any) has
        committed -- the paper's one-at-a-time rule.
        """
        if self.state != "leader" or self.config is None:
            return None
        new_config = tuple(sorted(new_config))
        if len(set(self.config) ^ set(new_config)) != 1:
            return None
        if any(
            e.config is not None and e.index > self.commit_index for e in self.log
        ):
            return None
        entry = Entry(self.last_index + 1, self.current_term, config=new_config)
        self.log.append(entry)
        self.config = new_config
        self.replicate()
        self.advance_commit()
        return entry.index

    # -- commit / apply ----------------------------------------------------

    def advance_commit(self) -> None:
        for n in range(self.last_index, self.commit_index, -1):
            if self.term_at(n) != self.current_term:
                break
            replicated = sum(
                1
                for p in self.config or (self.id,)
                if p == self.id or self.match_index.get(p, 0) >= n
            )
            if replicated >= self.majority():
                self.commit_index = n
                self.apply()
                break

    def apply(self) -> None:
        while self.last_applied < self.commit_index:
            self.last_applied += 1
            entry = self.entry(self.last_applied)
            if entry is None:
                raise RuntimeError(f"node {self.id} applied a missing entry {self.last_applied}")
            self.applied_log.append(entry)
            self.cluster.record_applied(entry)
            if (
                entry.config is not None
                and self.state == "leader"
                and self.id not in entry.config
            ):
                # A leader that removed itself steps down once the change
                # it proposed has committed.
                self.become_follower(self.current_term)
        self.maybe_compact()

    def maybe_compact(self) -> None:
        if self.last_applied - self.base >= self.cluster.snapshot_threshold:
            self.compact(self.last_applied)

    def compact(self, upto: int | None = None) -> None:
        """Snapshot the applied prefix and drop it from the log."""
        upto = self.commit_index if upto is None else min(upto, self.commit_index)
        if upto <= self.base or self.last_applied < upto:
            return
        entries = tuple(e for e in self.applied_log if e.index <= upto)
        term = self.term_at(upto)
        if term is None:
            return
        snapshot = Snapshot(upto, term, entries, self.config_at(upto))
        drop = upto - self.base
        self.snapshot = snapshot
        del self.log[:drop]
        self.refresh_config()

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
        elif isinstance(msg, InstallSnapshot):
            self.on_install_snapshot(msg)
        elif isinstance(msg, InstallSnapshotResponse):
            self.on_install_snapshot_response(msg)

    def on_request_vote(self, msg: RequestVote) -> None:
        if msg.term > self.current_term:
            self.become_follower(msg.term)
        # Rule 3 of section 6: voters ignore candidates that are not in
        # the voter's latest configuration.  A server that does not know
        # any configuration (freshly added) does not vote, and neither
        # does one that knows it has been removed.
        member = (
            self.config is not None
            and msg.candidate in self.config
            and self.id in self.config
        )
        granted = (
            msg.term == self.current_term
            and member
            and self.voted_for in (None, msg.candidate)
            and (msg.last_log_term, msg.last_log_index)
            >= (self.last_term, self.last_index)
        )
        if granted:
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
            # Only votes from servers in our configuration count: a
            # stray vote from a server outside it would let a stale
            # candidate assemble a 'majority' that does not intersect
            # the real one.
            and msg.voter in (self.config or (self.id,))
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

        # Entries entirely below the committed index are already known
        # (they may live in our snapshot): answering with our commit
        # index lets the leader jump forward instead of walking back one
        # index per round trip.
        if msg.prev_log_index + len(msg.entries) < self.commit_index:
            self.send(
                msg.leader,
                AppendEntriesResponse(
                    self.current_term,
                    self.id,
                    True,
                    match_index=self.commit_index,
                ),
            )
            return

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

        truncated = False
        appended = False
        for entry in msg.entries:
            if entry.index <= self.base:
                continue  # already covered by our snapshot
            if entry.index <= self.last_index:
                if self.term_at(entry.index) != entry.term:
                    del self.log[entry.index - 1 - self.base:]
                    truncated = True
            if entry.index > self.last_index:
                self.log.append(entry)
                appended = True
        if truncated or (appended and any(e.config for e in msg.entries)):
            self.refresh_config()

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
            if match > self.match_index.get(msg.follower, 0):
                self.match_index[msg.follower] = match
                self.next_index[msg.follower] = match + 1
                self.advance_commit()
        else:
            next_i = self.next_index.get(msg.follower, self.last_index + 1)
            self.next_index[msg.follower] = max(
                1, min(next_i - 1, msg.last_index + 1)
            )
            self.replicate(msg.follower)

    def on_install_snapshot(self, msg: InstallSnapshot) -> None:
        if msg.term < self.current_term:
            self.send(
                msg.leader,
                InstallSnapshotResponse(self.current_term, self.id, 0),
            )
            return
        if msg.term > self.current_term or self.state != "follower":
            self.become_follower(msg.term)
        self.reset_election_timer()

        snap = msg.snapshot
        if snap.last_index <= self.commit_index:
            # Stale: we already have everything in it.  Say so with our
            # commit index so the leader stops retrying the install.
            self.send(
                msg.leader,
                InstallSnapshotResponse(
                    self.current_term, self.id, self.commit_index
                ),
            )
            return

        # Keep a matching suffix; a conflicting one is discarded.
        if (
            self.last_index > snap.last_index
            and self.term_at(snap.last_index) == snap.last_term
        ):
            keep = self.log[snap.last_index - self.base:]
        else:
            keep = []

        self.cluster.record_install(self.id)
        self.snapshot = snap
        self.log = keep
        self.commit_index = snap.last_index
        self.last_applied = snap.last_index
        self.applied_log = list(snap.entries)
        for entry in snap.entries:
            self.cluster.record_applied(entry)
        self.refresh_config()

        self.send(
            msg.leader,
            InstallSnapshotResponse(self.current_term, self.id, self.last_index),
        )

    def on_install_snapshot_response(self, msg: InstallSnapshotResponse) -> None:
        if msg.term > self.current_term:
            self.become_follower(msg.term)
            return
        if self.state != "leader" or msg.term != self.current_term:
            return
        match = min(msg.match_index, self.last_index)
        if match > self.match_index.get(msg.follower, 0):
            self.match_index[msg.follower] = match
            self.next_index[msg.follower] = match + 1
            self.advance_commit()

    # -- crash / restart ---------------------------------------------------

    def restart(self) -> None:
        """Keep persistent state, drop everything volatile.

        One deliberate deviation from the paper's table: a server that
        restarts from a snapshot knows the entries in it were committed,
        so commit_index starts at the snapshot boundary rather than 0.
        (Real implementations persist that too; the paper lists commit
        index as volatile because it is re-learned from the leader.)
        """
        self.state = "follower"
        self.commit_index = self.base
        self.last_applied = self.base
        self.applied_log = list(self.snapshot.entries) if self.snapshot else []
        self.votes = set()
        self.next_index = {}
        self.match_index = {}
        self.refresh_config()
        self.reset_election_timer()


# --------------------------------------------------------------------------
# Deterministic simulated network
# --------------------------------------------------------------------------


class Cluster:
    def __init__(
        self,
        nodes: int = 5,
        seed: int = 0,
        loss: float = 0.0,
        snapshot_threshold: int = 10_000,
    ):
        self.rng = random.Random(seed)
        self.now = 0
        self.loss = loss
        self.snapshot_threshold = snapshot_threshold
        self.nodes: dict[int, Node] = {
            i: Node(i, self, config=range(nodes)) for i in range(nodes)
        }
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
        self.installs: int = 0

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

    # -- failures and membership ------------------------------------------

    def crash(self, node_id: int) -> None:
        self.crashed.add(node_id)

    def restart(self, node_id: int) -> None:
        self.crashed.discard(node_id)
        self.nodes[node_id].restart()

    def partition(self, groups: list[set[int]]) -> None:
        self.groups = groups

    def heal(self) -> None:
        self.groups = None

    def add_server(self, node_id: int) -> None:
        """A brand new server: empty log, no configuration yet."""
        assert node_id not in self.nodes
        self.nodes[node_id] = Node(node_id, self)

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

    def record_install(self, node_id: int) -> None:
        self.installs += 1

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
        history = leader.history()
        for index, entry in self.committed_records.items():
            if leader.last_index < index:
                self.violations.append(
                    f"leader completeness: leader {leader.id} in term {leader.current_term} "
                    f"missing committed {entry}"
                )
            elif history[index - 1] != entry:
                self.violations.append(
                    f"leader completeness: leader {leader.id} in term {leader.current_term} "
                    f"has {history[index - 1]} where {entry} was committed"
                )

    def check_invariants(self) -> None:
        nodes = list(self.nodes.values())

        # Snapshots only ever cover committed entries, and their payload
        # must end exactly at their declared last index.
        for node in nodes:
            snap = node.snapshot
            if snap is None:
                continue
            if snap.last_index > node.commit_index:
                self.violations.append(
                    f"snapshot beyond commit: node {node.id} snapshot at "
                    f"{snap.last_index} commit {node.commit_index}"
                )
            if snap.entries and snap.entries[-1].index != snap.last_index:
                self.violations.append(
                    f"snapshot shape: node {node.id} entries end at "
                    f"{snap.entries[-1].index}, declared {snap.last_index}"
                )
            for entry in snap.entries:
                known = self.committed_records.get(entry.index)
                if known is not None and known != entry:
                    self.violations.append(
                        f"snapshot contradicts committed entry: node {node.id} "
                        f"has {entry} at {entry.index}, committed {known}"
                    )

        # Log matching: same index + same term => identical prefix.
        for i, a in enumerate(nodes):
            for b in nodes[i + 1:]:
                identical = True
                for idx in range(1, min(a.last_index, b.last_index) + 1):
                    ea, eb = a.entry(idx), b.entry(idx)
                    if ea is None or eb is None:
                        continue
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
                have = node.entry(index)
                if have is not None and have != entry:
                    # A stale server may legitimately lag; only flag one
                    # whose commit index claims it knows better.
                    if node.commit_index >= index:
                        self.violations.append(
                            f"committed entry lost: node {node.id} has "
                            f"{have} at {index}, committed {entry}"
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
        """The highest-term server that leads a cluster it belongs to."""
        leaders = [
            n
            for n in self.nodes.values()
            if n.state == "leader"
            and n.id not in self.crashed
            and n.config is not None
            and n.id in n.config
        ]
        if not leaders:
            return None
        return max(leaders, key=lambda n: n.current_term)

    def propose(self, command: str) -> int | None:
        leader = self.leader()
        return leader.propose(command) if leader else None

    def propose_config(self, new_config) -> int | None:
        leader = self.leader()
        return leader.propose_config(new_config) if leader else None


# --------------------------------------------------------------------------
# Demo
# --------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Raft with snapshots and membership changes")
    parser.add_argument("--nodes", type=int, default=5)
    parser.add_argument("--loss", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--ticks", type=int, default=600)
    parser.add_argument("--snapshot", type=int, default=8)
    args = parser.parse_args()

    cluster = Cluster(
        nodes=args.nodes, seed=args.seed, loss=args.loss,
        snapshot_threshold=args.snapshot,
    )
    print(
        f"nodes={args.nodes} loss={args.loss} seed={args.seed} "
        f"snapshot_threshold={args.snapshot}"
    )

    for round_no in range(args.ticks // 100):
        cluster.run(100)
        leader = cluster.leader()
        committed = len(cluster.committed_records)
        print(
            f"t={cluster.now:4d} leader={leader.id if leader else '-':>2} "
            f"term={leader.current_term if leader else '-':>2} "
            f"committed={committed:2d} "
            f"base={leader.base if leader else '-':>2} "
            f"installs={cluster.installs} violations={len(cluster.violations)}"
        )
        if leader is not None:
            cluster.propose(f"cmd-{round_no}")

    # Add a sixth server; it must catch up (from a snapshot, most likely)
    # and join the configuration.
    cluster.add_server(5)
    index = cluster.propose_config((0, 1, 2, 3, 4, 5))
    cluster.run(400)
    new = cluster.nodes[5]
    leader = cluster.leader()
    print(
        f"add server 5: config entry {index}, "
        f"leader config {leader.config if leader else '-'}, "
        f"new server config={new.config} base={new.base} last={new.last_index}"
    )

    # Remove it again.
    cluster.propose_config((0, 1, 2, 3, 4))
    cluster.run(400)
    leader = cluster.leader()
    print(f"remove server 5: leader config {leader.config if leader else '-'}")

    # Force one fresh entry and let everyone catch up before comparing logs:
    # a stale uncommitted suffix only truncates when a conflicting entry
    # arrives, so convergence checks have to settle the cluster first.
    cluster.run(100)
    cluster.propose("final")
    cluster.run(600)
    logs = {tuple(n.history()) for n in cluster.nodes.values() if n.config and n.id in n.config}
    applied = {
        tuple(n.applied) for n in cluster.nodes.values() if n.config and n.id in n.config
    }
    print(
        f"final: members logs agree={len(logs) == 1} applied agree={len(applied) == 1} "
        f"installs={cluster.installs} violations={len(cluster.violations)}"
    )
    for violation in cluster.violations:
        print("  VIOLATION:", violation)


if __name__ == "__main__":
    main()
