# 042 -- Reed-Solomon error-correcting codes

Store data on a scratched CD, a smudged QR code, or a lossy network and it
still comes back. The workhorse behind that is Reed-Solomon: a block of bytes
is one polynomial, the encoder appends parity so the whole thing is divisible
by `g(x) = prod (x - a^i)`, and the decoder recovers *which* symbols are wrong
and *by how much* from the fact that a corrupted word no longer vanishes at
`g`'s roots.

This experiment is the full pipeline over GF(256), stdlib only:

    syndromes -> Berlekamp-Massey -> error locator
              -> Chien search     -> error positions
              -> Forney           -> error values

With `nsym` parity bytes a block heals from `t = nsym//2` errors, or any mix
with `2*errors + erasures <= nsym` -- an erasure being a position already
known to be bad (a scratched sector, a dropped packet), whose *value* is
still unknown.

## Run it

```sh
python3 reed_solomon.py                     # 2 errors, heal "hello world"
python3 reed_solomon.py --errors 2 --erasures 1 --seed 7
python3 reed_solomon.py --errors 4          # beyond capacity: refuses
```

```
message   b'hello world'
code word 68 65 6c 6c 6f 20 77 6f 72 6c 64 4f 2f 0f 7f 3c 0c
received  68 65 6c 6c 62 20 64 6f 72 6c c3 4f 2f 0f 7f 3c 0c  (3 errata, 1 erasures)
healed    68 65 6c 6c 6f 20 77 6f 72 6c 64 4f 2f 0f 7f 3c 0c
message   b'hello world'  (intact)
```

## Test it

```sh
python3 -m unittest discover -v
```

19 tests. The decoder is held to **independent oracles** that share no code
with Berlekamp-Massey, Chien or Forney:

- **Brute-force nearest code word** for the `[10, 1]` code, where all 255
  nonzero code words fit in a list: the decoder must return the nearest, or
  refuse when nothing is within `t`.
- **Syndrome linear solve**: for every position subset of size `<= t`, solve
  `S_i = sum e_k X_k^i` by Gaussian elimination over GF(256); every consistent
  solution must be the same code word the decoder returns.
- **MDS minimum distance** by enumeration: for the `[6, 2]` code all 65536
  code words are generated from two basis words, and the minimum nonzero
  weight is exactly `n - k + 1 = 5` -- proving the code is as good as
  Singleton allows.

Plus the contracts: correction up to capacity (errors, erasures and mixed),
the "never lies" property beyond capacity (either refuses, or returns a real
code word within `t` -- never a bogus one), full-length 255-symbol blocks,
and the field axioms themselves.

## Design notes

- Field: GF(2^8) mod `x^8 + x^4 + x^3 + x^2 + 1` (0x11d), with 2 primitive.
- Code-word polynomials are highest-first, so the message is a prefix and
  the parity bytes follow it (the QR-code convention). Locator polynomials
  inside the decoder are lowest-first, the natural order for the
  Berlekamp-Massey recurrence.
- Erasures use Forney syndromes: `T = S * Gamma mod x^nsym` with `Gamma` the
  erasure locator; the erasure factors cancel from `T_f` on, so plain BM
  solves `T_f..T_{nsym-1}` for the remaining errors and the errata locator
  is `Gamma * (error locator)`.
- After correcting, the word's syndromes are re-checked. A decoder that
  cannot verify its own answer should not return it.

## What went wrong (kept honest)

- The Chien search initially tested `Lambda(X)` instead of `Lambda(X^-1)`:
  the roots of `prod (1 - X_k x)` are the *inverses* of the position values.
  Every decoder test failed at once -- a nice demonstration that a wrong
  root convention is not a subtle bug, it is a total one.
- The formal derivative was built by packing only the nonzero terms
  (`Psi_1, Psi_3, ...`), which put `Psi_3` at `x^1` instead of `x^2`. The
  error positions were all correct and the values all wrong: exactly the
  fingerprint of a Forney bug, since positions come from Chien and values
  from the derivative.
- The naive "pre-load the erasure locator into BM" formulation produced a
  locator of the wrong degree. Pre-loading is only valid if the erasure
  locator already generates the syndrome prefix -- it doesn't. The Forney
  syndrome route is the correct one.
