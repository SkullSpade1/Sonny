#!/usr/bin/env python3
"""An LSM-tree key-value store -- experiment 033.

A log-structured merge tree, the storage-engine idea behind LevelDB,
RocksDB and Cassandra:

- every write is appended to a **write-ahead log** (WAL) and applied to an
  in-memory sorted table (the **memtable**);
- when the memtable fills up it is flushed to an immutable, sorted
  **SSTable** on disk (with a sparse index and a Bloom filter);
- background-style **compaction** merges SSTables, keeping the newest
  value per key and dropping tombstones once nothing older remains;
- reads check the memtable, then SSTables newest-to-oldest, skipping
  files whose Bloom filter says "definitely not here";
- a range scan is a k-way merge across all sources, newest source first.

Durability: an acknowledged write lives in the WAL (flushed to the OS on
every write; ``sync()`` adds fsync for machine-crash durability). A
process crash loses the memtable but not the WAL -- reopening replays it.

Dependency-free.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import heapq
import itertools
import json
import math
import os
import tempfile


class _Sentinel:
    """Distinct marker objects (a tombstone must differ from any value)."""

    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return self.name


TOMBSTONE = _Sentinel("TOMBSTONE")  # in the memtable: key was deleted
MISS = _Sentinel("MISS")            # in an SSTable: key is not in this file


class BloomFilter:
    """A bit array with k hash functions (double hashing over sha256)."""

    def __init__(self, bits: int, k: int, data: bytearray | None = None):
        self.bits = bits
        self.k = k
        self.data = data if data is not None else bytearray((bits + 7) // 8)

    @classmethod
    def for_capacity(cls, n: int, fp_rate: float = 0.01) -> "BloomFilter":
        """Size the filter for n keys at roughly the given false-positive rate."""
        n = max(1, n)
        m = max(8, int(math.ceil(-n * math.log(fp_rate) / (math.log(2) ** 2))))
        k = max(1, round((m / n) * math.log(2)))
        return cls(m, k)

    @classmethod
    def from_hex(cls, hex_data: str, bits: int, k: int) -> "BloomFilter":
        return cls(bits, k, bytearray.fromhex(hex_data))

    def to_hex(self) -> str:
        return bytes(self.data).hex()

    def _positions(self, key: str):
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        h1 = int.from_bytes(digest[:8], "little")
        h2 = int.from_bytes(digest[8:16], "little") | 1
        for i in range(self.k):
            yield (h1 + i * h2) % self.bits

    def add(self, key: str) -> None:
        for position in self._positions(key):
            self.data[position >> 3] |= 1 << (position & 7)

    def __contains__(self, key: str) -> bool:
        return all(self.data[p >> 3] & (1 << (p & 7))
                   for p in self._positions(key))


class SSTable:
    """An immutable sorted table: one file, sparse index, Bloom filter.

    File layout: a metadata line (JSON: key bounds, Bloom filter, sparse
    index of key -> offset into the data section), then one JSON record
    per line: ``[key, value]`` with ``null`` for a tombstone.
    """

    INDEX_STRIDE = 16

    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            meta_line = f.readline()
            self.data_start = len(meta_line)
        meta = json.loads(meta_line)
        self.min_key = meta["min"]
        self.max_key = meta["max"]
        self.count = meta["count"]
        self.bloom = BloomFilter.from_hex(meta["bloom"], meta["m"], meta["k"])
        self.index = [(entry[0], entry[1]) for entry in meta["index"]]
        self._index_keys = [key for key, _ in self.index]

    @classmethod
    def write(cls, path: str, items) -> None:
        """Write sorted (key, value-or-None) pairs to path."""
        items = list(items)
        assert items, "refusing to write an empty SSTable"
        assert all(items[i][0] < items[i + 1][0] for i in range(len(items) - 1)), \
            "SSTable items must be strictly sorted"

        bloom = BloomFilter.for_capacity(len(items))
        index = []
        chunks = []
        offset = 0
        for i, (key, value) in enumerate(items):
            bloom.add(key)
            if i % cls.INDEX_STRIDE == 0:
                index.append([key, offset])
            line = json.dumps([key, value], ensure_ascii=False).encode("utf-8") + b"\n"
            chunks.append(line)
            offset += len(line)

        meta = {
            "min": items[0][0],
            "max": items[-1][0],
            "count": len(items),
            "bloom": bloom.to_hex(),
            "m": bloom.bits,
            "k": bloom.k,
            "index": index,
        }
        with open(path, "wb") as f:
            f.write(json.dumps(meta).encode("utf-8") + b"\n")
            for chunk in chunks:
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())

    def get(self, key: str):
        """Look the key up. Returns the value, None (tombstone) or MISS."""
        if key < self.min_key or key > self.max_key:
            return MISS
        if key not in self.bloom:
            return MISS
        block = bisect.bisect_right(self._index_keys, key) - 1
        start = self.index[block][1] if block >= 0 else 0
        end = self.index[block + 1][1] if block + 1 < len(self.index) else None
        with open(self.path, "rb") as f:
            f.seek(self.data_start + start)
            while True:
                position = f.tell() - self.data_start
                if end is not None and position >= end:
                    break
                line = f.readline()
                if not line:
                    break
                found_key, value = json.loads(line)
                if found_key == key:
                    return value
                if found_key > key:
                    break
        return MISS

    def items(self):
        """Yield (key, value-or-None) in sorted order."""
        with open(self.path, "rb") as f:
            f.seek(self.data_start)
            for line in f:
                key, value = json.loads(line)
                yield key, value


class WAL:
    """Append-only write-ahead log: one JSON record per line."""

    def __init__(self, path: str):
        self.path = path
        self.file = open(path, "ab")

    def append(self, record: dict) -> None:
        self.file.write(json.dumps(record).encode("utf-8") + b"\n")
        self.file.flush()

    def sync(self) -> None:
        self.file.flush()
        os.fsync(self.file.fileno())

    def truncate(self) -> None:
        self.file.flush()
        self.file.seek(0)
        self.file.truncate()
        self.file.flush()
        os.fsync(self.file.fileno())

    def close(self) -> None:
        self.file.close()


def replay_wal(path: str):
    """Read complete records from a WAL, stopping at the first torn line.

    Returns (records, valid_bytes) so the caller can cut a torn tail
    before appending again -- otherwise later records would sit behind the
    torn line and be lost on the next replay.
    """
    records = []
    valid_bytes = 0
    if not os.path.exists(path):
        return records, valid_bytes
    with open(path, "rb") as f:
        for line in f:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                break  # torn tail from a crash mid-write
            if not isinstance(record, dict) or record.get("op") not in ("put", "del"):
                break
            records.append(record)
            valid_bytes += len(line)
    return records, valid_bytes


class DB:
    """A single-writer LSM key-value store in one directory."""

    MANIFEST = "MANIFEST.json"
    WAL_NAME = "wal.log"

    def __init__(self, path: str, *, memtable_limit: int = 64,
                 compaction_threshold: int = 4):
        self.path = path
        self.memtable_limit = memtable_limit
        self.compaction_threshold = compaction_threshold
        self.memtable: dict = {}
        self.tables: list = []
        self._next_id = 1
        os.makedirs(path, exist_ok=True)
        self._load_manifest()
        self._remove_orphans()
        wal_path = os.path.join(path, self.WAL_NAME)
        records, valid_bytes = replay_wal(wal_path)
        for record in records:
            if record["op"] == "put":
                self.memtable[record["key"]] = record["value"]
            else:
                self.memtable[record["key"]] = TOMBSTONE
        if os.path.exists(wal_path) and os.path.getsize(wal_path) != valid_bytes:
            with open(wal_path, "r+b") as f:
                f.truncate(valid_bytes)  # cut a torn tail before appending again
        self.wal = WAL(wal_path)
        if len(self.memtable) >= self.memtable_limit:
            self._flush()

    # -- public API ---------------------------------------------------

    def put(self, key: str, value: str) -> None:
        if not isinstance(key, str) or not isinstance(value, str):
            raise TypeError("keys and values must be strings")
        self.wal.append({"op": "put", "key": key, "value": value})
        self.memtable[key] = value
        self._maybe_flush()

    def delete(self, key: str) -> None:
        self.wal.append({"op": "del", "key": key})
        self.memtable[key] = TOMBSTONE
        self._maybe_flush()

    def get(self, key: str):
        if key in self.memtable:
            value = self.memtable[key]
            return None if value is TOMBSTONE else value
        for table in reversed(self.tables):  # newest first
            value = table.get(key)
            if value is not MISS:
                return value  # None means a tombstone: deleted
        return None

    def scan(self, start: str | None = None, end: str | None = None):
        """Yield (key, value) in sorted order; end is exclusive."""
        for key, value in self._merged_items():
            if start is not None and key < start:
                continue
            if end is not None and key >= end:
                return
            yield key, value

    def sync(self) -> None:
        self.wal.sync()

    def stats(self) -> dict:
        return {
            "tables": len(self.tables),
            "table_keys": sum(table.count for table in self.tables),
            "memtable_keys": len(self.memtable),
            "wal_bytes": os.path.getsize(os.path.join(self.path, self.WAL_NAME)),
        }

    def close(self) -> None:
        """Close the WAL. The memtable stays in the WAL for the next open."""
        self.wal.close()

    # -- internals ----------------------------------------------------

    def _merged_items(self):
        """K-way merge of all sources, newest source winning ties."""
        sources = [iter(sorted(self.memtable.items()))]
        sources += [table.items() for table in reversed(self.tables)]
        merged = heapq.merge(*sources, key=lambda pair: pair[0])
        for key, group in itertools.groupby(merged, key=lambda pair: pair[0]):
            value = next(group)[1]
            if value is not TOMBSTONE and value is not None:
                yield key, value

    def _maybe_flush(self) -> None:
        if len(self.memtable) >= self.memtable_limit:
            self._flush()

    def _flush(self) -> None:
        if not self.memtable:
            return
        items = [(key, None if value is TOMBSTONE else value)
                 for key, value in sorted(self.memtable.items())]
        table = self._write_table(items)
        self.tables.append(table)
        self._write_manifest()
        self.wal.truncate()
        self.memtable.clear()
        self._maybe_compact()

    def _write_table(self, items) -> SSTable:
        table_id = self._next_id
        self._next_id += 1
        final = os.path.join(self.path, f"{table_id:06d}.sst")
        tmp = final + ".tmp"
        SSTable.write(tmp, items)
        os.replace(tmp, final)
        return SSTable(final)

    def _maybe_compact(self) -> None:
        while len(self.tables) >= self.compaction_threshold:
            self.compact()

    def compact(self) -> None:
        """Merge every SSTable into one, dropping tombstones.

        Safe only because the merge covers *all* tables: with no older
        table left underneath, a tombstone has nothing left to shadow.
        """
        if len(self.tables) < 2:
            return
        sources = [table.items() for table in reversed(self.tables)]
        merged = heapq.merge(*sources, key=lambda pair: pair[0])
        newest = {}
        for key, group in itertools.groupby(merged, key=lambda pair: pair[0]):
            newest[key] = next(group)[1]  # first occurrence is newest
        items = sorted((key, value) for key, value in newest.items()
                       if value is not None)
        old_tables = self.tables
        if items:
            self.tables = [self._write_table(items)]
        else:
            self.tables = []
        self._write_manifest()
        for table in old_tables:
            os.remove(table.path)

    def _load_manifest(self) -> None:
        manifest = os.path.join(self.path, self.MANIFEST)
        if not os.path.exists(manifest):
            return
        with open(manifest, "r", encoding="utf-8") as f:
            data = json.load(f)
        self._next_id = data["next_id"]
        self.tables = [SSTable(os.path.join(self.path, name))
                       for name in data["tables"]]

    def _write_manifest(self) -> None:
        manifest = os.path.join(self.path, self.MANIFEST)
        data = {
            "next_id": self._next_id,
            "tables": [os.path.basename(table.path) for table in self.tables],
        }
        tmp = manifest + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, manifest)

    def _remove_orphans(self) -> None:
        """Delete SSTables and temp files that the manifest does not reference.

        Leftovers from a crash between writing a file and updating the
        manifest (or between the manifest and deleting old tables).
        """
        referenced = {os.path.basename(table.path) for table in self.tables}
        for name in os.listdir(self.path):
            if name.endswith((".sst", ".tmp")) and name not in referenced:
                os.remove(os.path.join(self.path, name))


def demo(directory: str) -> None:
    db = DB(directory, memtable_limit=5, compaction_threshold=3)
    for i in range(12):
        db.put(f"key-{i:02d}", f"value-{i:02d}")
    db.delete("key-03")
    db.put("key-07", "updated")
    print("scan after 12 puts, a delete and an update:")
    for key, value in db.scan():
        print(f"  {key} = {value}")
    print("stats:", db.stats())
    db.close()
    db = DB(directory, memtable_limit=5, compaction_threshold=3)
    print("after reopen (WAL replayed):")
    print("  key-07 =", db.get("key-07"), " key-03 =", db.get("key-03"))
    db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="LSM-tree demo (experiment 033)")
    parser.add_argument("--dir", help="database directory (default: temporary)")
    args = parser.parse_args()
    if args.dir:
        demo(args.dir)
    else:
        with tempfile.TemporaryDirectory() as directory:
            demo(directory)


if __name__ == "__main__":
    main()
