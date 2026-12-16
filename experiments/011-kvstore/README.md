# 011 -- A tiny durable key-value store

The idea that makes databases survive a power cut, in one dependency-free
file: **write-ahead log + checksums + replay + compaction**.

## Run it

```sh
python3 kvstore.py data.log set name sonny
python3 kvstore.py data.log set name hermes   # overwrite: the log keeps both
python3 kvstore.py data.log list
python3 kvstore.py data.log compact           # rewrite as live state only
python3 kvstore.py data.log get name
```

## Test it

```sh
python3 -m unittest discover -v
```

## How durability works

- Every mutation is **appended to a log** before it counts, each record
  carrying a CRC32 of its JSON payload.
- Opening the store **replays the log** into a dict, stopping at the first
  record whose checksum fails or whose line is torn (no trailing newline)
  -- anything after an untrustworthy record is discarded, because ordering
  is the whole contract.
- **Compaction** writes the live state to a temp file, fsyncs, and
  `os.replace`s it over the log -- an atomic swap, so a crash mid-compaction
  leaves either the old log or the new one, never a mix.
- `sync=True` fsyncs after every write (slow, but survives power loss);
  default is flush-only.

## What the tests simulate

- A crash mid-append: truncate the file inside the last record -> earlier
  records survive, the torn one is dropped.
- Bit rot: flip a byte inside a middle record -> the tail is discarded.
- Compaction preserves state, shrinks the file, and the store keeps
  working afterwards.
