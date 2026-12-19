# 033 -- An LSM-tree key-value store

The storage engine under LevelDB, RocksDB and Cassandra, in miniature:
writes land in a **write-ahead log** and a sorted in-memory **memtable**;
a full memtable is flushed to an immutable **SSTable**; **compaction**
merges tables and drops tombstones; reads walk memtable then tables
newest-to-oldest, with a **Bloom filter** skipping files that cannot
contain the key.

## Run it

```sh
python3 lsm.py
```

```sh
python3 lsm.py --dir /some/dir   # keep the database after the demo
```

```
scan after 12 puts, a delete and an update:
  key-00 = value-00
  ...
stats: {'tables': 2, 'table_keys': 10, 'memtable_keys': 4, 'wal_bytes': 186}
after reopen (WAL replayed):
  key-07 = updated  key-03 = None
```

## Test it

```sh
python3 -m unittest discover -v
```

17 tests.

## Design

- **WAL** (`wal.log`): one JSON record per line, flushed to the OS on
  every write; `sync()` adds fsync for machine-crash durability. Reopen
  replays it into the memtable -- so `close()` needs no flush, and a
  crash loses nothing that was acknowledged. A torn tail (crash
  mid-write) is cut at the last complete record before appending again.
- **SSTable**: one file -- a metadata line (key bounds, Bloom filter,
  sparse index of key -> offset) then sorted `[key, value]` JSON lines,
  `null` marking a tombstone. Lookup is Bloom check, then binary-search
  the index to a block, then scan the block.
- **Bloom filter**: bit array, k hash functions by double hashing over
  sha256. Sized from `-n ln p / (ln 2)^2` for a target false-positive
  rate; false positives cost a disk read, false negatives would be
  correctness bugs.
- **Manifest** (`MANIFEST.json`): which SSTables are live, written
  atomically (temp + fsync + rename). Unreferenced files left by a crash
  are deleted on open.
- **Compaction**: when the table count reaches the threshold, merge all
  tables into one. Tombstones may be dropped only because the merge
  covers *every* table -- nothing older remains underneath.

## The properties the tests lean on

- **Model agreement**: 300 random ops x 3 seeds against a plain dict,
  with periodic reopens, comparing every `get` and the full `scan`.
- **No Bloom false negatives** on 500 written keys; observed
  false-positive rate under 5% at a 1% target.
- **Recovery**: unflushed writes survive a reopen; a torn WAL tail does
  not eat the records after it.
- **Bounded tables**: 100 writes with tiny limits stay under the
  compaction threshold; a full compaction removes tombstones from disk.

## Notable

Delete is a write: a tombstone must shadow older tables, and it can only
be dropped when a merge proves nothing older exists. Getting that rule
wrong resurrects deleted keys -- the tombstone tests pin it down.

Dependency-free.
