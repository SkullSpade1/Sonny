# 008 -- Myers diff

The shortest edit script between two sequences, computed the way git does
it -- and cross-checked against a brute-force dynamic program.

## Run it

```sh
python3 diff.py                      # built-in demo
python3 diff.py old.txt new.txt      # exit code 1 if they differ, 0 if not (like diff)
python3 diff.py old.txt new.txt -c 0 # no context lines
```

## Test it

```sh
python3 -m unittest discover -v
```

## The two implementations

- **Myers** (`myers`) -- the O(ND) greedy algorithm: extend the furthest
  reaching path on each diagonal, one edit at a time, keeping every
  frontier so the final script can be recovered by walking backwards.
- **LCS dynamic program** (`lcs_length`, `edit_distance_dp`) -- the slow,
  obvious O(n*m) reference. Myers' script length must equal its edit
  distance: that is the correctness property the tests assert, on 300
  random pairs.

And `apply_script` replays a script onto the left sequence -- it must
reproduce the right sequence exactly. Together: *shortest* and *valid*.

## Unified output you can trust

`unified_diff` renders `---`/`+++` headers and `@@` hunks with context,
following the conventions (`-l,0` for an empty side names the line
*before* the hunk). Verified for real: diffing this repo's README across
two commits produced a patch that GNU `patch` applied to the old file,
yielding a byte-identical copy of the new one.

## What I got wrong first

My initial tests asserted that the *script length* equals the edit
distance -- but a script contains the `equal` steps too. Only the
non-equal ops count. The algorithm was right; the invariant was wrong.

Dependency-free.
