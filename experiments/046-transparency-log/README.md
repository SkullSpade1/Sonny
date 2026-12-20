# 046 -- A Merkle transparency log with monitored consistency

An append-only log whose head is a signed commitment to `(tree_size,
root_hash)`, following RFC 6962's Merkle tree (the Certificate
Transparency construction). Two proofs carry the trust:

- an **inclusion proof** shows that one entry is leaf `i` of a tree with a
  given root,
- a **consistency proof** shows that an older tree is a prefix of a newer
  one -- nothing the log ever published was rewritten.

The verifiers are written independently of the prover and are what the
tests attack: a proof is believed only because it checks, not because the
log says so.

## Run it

```sh
python3 merkle_log.py          # honest log: proofs verify, monitor accepts
python3 merkle_log.py --fork   # log rewrites an entry: the monitor raises the alarm
```

```
log with 5 entries, root 1aa68d3074905a58...
  inclusion of entry 3 (3 hashes): OK
  monitor accepted head at size 5
  consistency 5 -> 8 (4 hashes): OK
  monitor accepted head at size 8
--fork: entry 1 was rewritten behind the monitor's back
  inclusion in the old head: REJECTED
  monitor: ALARM split view: no consistency proof 8 -> 9
```

## Test it

```sh
python3 -m unittest discover -v
```

27 tests.

## Design

- **Domain-separated hashing.** `leaf_hash(data) = SHA256(0x00 || data)`,
  `node_hash(l, r) = SHA256(0x01 || l || r)`, empty root `SHA256()`. The
  prefixes stop a leaf hash from ever being reinterpreted as an interior
  node.
- **Two roots.** `mth()` is the RFC's recursive definition, kept as the
  reference because it is obviously correct; `MerkleTree.root()` is
  incremental -- a frontier of perfect subtrees (the binary decomposition
  of the leaf count) folded right-to-left, O(log n) amortised per append.
- **Proofs by the RFC's own generators.** `audit_path` is `PATH`, and
  `consistency_proof` is `SUBPROOF` (`b` tracks whether the old root is
  already known). `verify_inclusion` and `verify_consistency` implement
  RFC 9162's verifier algorithms, which walk the index bits with two
  counters (`fn`, `sn`) and rebuild both roots from the right.
- **Signed heads and monitors.** `SignedTreeHead` is `(size, root,
  timestamp)` with an HMAC-SHA256 signature (a stand-in for real public-key
  signatures, to stay dependency-free). `Monitor.update()` accepts a head
  only if the signature checks and the new head is provably consistent with
  the last accepted one; otherwise it records an alarm and keeps the old
  head.

## What is tested (27 tests)

- Incremental root equals recursive `mth` for every size 0..64.
- Exhaustive proofs: for every tree size up to 33, every inclusion path
  verifies; for every pair `m <= n <= 33`, the consistency proof verifies.
  Power-of-two old sizes (the branch where the old root is prepended) are
  also checked explicitly.
- Every way a proof can be wrong is rejected: each node replaced, proof
  truncated at every length, extra node appended, wrong root, wrong leaf,
  wrong index, empty tree.
- A fork that rewrites already-seen history fails consistency; a fork that
  starts *after* the monitor's size passes it -- the documented limit
  (gossip or an inclusion check is what exposes that one).
- The monitor: accepts honest growth, catches a same-size fork, catches a
  rewrite-and-grow via a failed consistency proof, catches a rollback,
  rejects a forged signature, and never moves its head on an alarm.
- The demo and the CLI exit status (`0` honest, `1` on alarm).

## Lessons

- The verifier, not the prover, is the interesting code: prover and
  verifier share nothing but the hash functions, and the exhaustive
  cross-check against the naive reference is what makes the bit-walking
  verifiers trustworthy.
- The first rollback test failed -- because the monitor correctly rejected
  an inconsistent head from a *different* log before it could ever see a
  rollback. The test was wrong, not the code: to test the rollback branch
  the monitor has to legitimately accept a bigger head first.
- Consistency is only as strong as what the monitor has already seen: a log
  can fork after the last observed size and still prove consistency. Real
  deployments close that with gossip between clients -- which is why a
  monitor network, not a single monitor, is the actual security argument.
