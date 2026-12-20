"""Reed-Solomon error-correcting codes over GF(256).

A Reed-Solomon code treats a block of bytes as the coefficients of a
polynomial.  The encoder appends just enough parity to make the result a
multiple of a fixed generator polynomial g(x) = prod (x - a^i); the decoder
exploits the fact that a received word with errors evaluates to nonzero at
the roots of g -- those evaluations are the *syndromes*, and recovering the
error pattern from them is the whole game:

    syndromes -> Berlekamp-Massey -> error locator
              -> Chien search     -> error positions
              -> Forney           -> error values

With nsym parity bytes a block can be healed from t errors, or from any mix
of errors and erasures with 2*errors + erasures <= nsym (an erasure is a
position known to be bad -- a scratched CD sector, a lost packet).

Everything here is stdlib-only and pedagogical: one field, one code word
representation, one decoder, plus a set of independent cross-checks in the
tests (brute-force nearest codeword, and a syndrome-linear-solve decoder
that shares no code with Berlekamp-Massey).

Conventions
-----------
- Field elements are ints 0..255; the field is GF(2^8) modulo
  x^8 + x^4 + x^3 + x^2 + 1 (0x11d), with 2 as a primitive element.
- Polynomials that are code words are lists of coefficients *highest
  degree first* (so the message is a prefix of the code word, followed by
  the parity bytes).  Locator polynomials in the decoder are lowest degree
  first, the natural order for the Berlekamp-Massey recurrence.
- Positions are 0-based from the left of the code word; position j is the
  coefficient of x^(n-1-j).
"""

from __future__ import annotations

import random

# ---------------------------------------------------------------------------
# GF(256)
# ---------------------------------------------------------------------------

PRIMITIVE_POLY = 0x11D  # x^8 + x^4 + x^3 + x^2 + 1


class GF256:
    """GF(2^8) with exp/log tables (2 is primitive for this polynomial)."""

    def __init__(self, prim: int = PRIMITIVE_POLY) -> None:
        self.prim = prim
        exp = [0] * 512
        log = [0] * 256
        x = 1
        for i in range(255):
            exp[i] = x
            log[x] = i
            x <<= 1
            if x & 0x100:
                x ^= prim
        if x != 1:  # pragma: no cover - table sanity
            raise ValueError("primitive polynomial does not have order 255")
        for i in range(255, 512):
            exp[i] = exp[i - 255]
        self.exp = exp
        self.log = log

    def add(self, a: int, b: int) -> int:
        return a ^ b

    sub = add  # characteristic 2

    def mul(self, a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return self.exp[self.log[a] + self.log[b]]

    def div(self, a: int, b: int) -> int:
        if b == 0:
            raise ZeroDivisionError("division by zero in GF(256)")
        if a == 0:
            return 0
        return self.exp[(self.log[a] - self.log[b]) % 255]

    def pow(self, a: int, n: int) -> int:
        if n == 0:
            return 1
        if a == 0:
            return 0
        return self.exp[(self.log[a] * n) % 255]

    def inv(self, a: int) -> int:
        if a == 0:
            raise ZeroDivisionError("0 has no inverse")
        return self.exp[(255 - self.log[a]) % 255]


GF = GF256()
ALPHA = 2  # primitive element


# ---------------------------------------------------------------------------
# Polynomials (highest degree first, code-word order)
# ---------------------------------------------------------------------------


def poly_eval(p: list[int], x: int) -> int:
    """Horner evaluation of p(x) in GF(256)."""
    y = 0
    for c in p:
        y = GF.mul(y, x) ^ c
    return y


def poly_mul(p: list[int], q: list[int]) -> list[int]:
    r = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        if a:
            for j, b in enumerate(q):
                r[i + j] ^= GF.mul(a, b)
    return r


def poly_divmod(p: list[int], q: list[int]) -> tuple[list[int], list[int]]:
    """Divide p by q (q must be monic) -> (quotient, remainder)."""
    if q[0] != 1:
        raise ValueError("divisor must be monic")
    p = list(p)
    out = [0] * (len(p) - len(q) + 1)
    for i in range(len(out)):
        coef = p[i]
        out[i] = coef
        if coef:
            for j in range(1, len(q)):
                p[i + j] ^= GF.mul(q[j], coef)
    return out, p[len(out):]


def eval_lowest_first(p: list[int], x: int) -> int:
    """Evaluate a lowest-degree-first polynomial at x."""
    y = 0
    for c in reversed(p):
        y = GF.mul(y, x) ^ c
    return y


def poly_mul_lowest(p: list[int], q: list[int], trunc: int | None = None) -> list[int]:
    r = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        if a:
            for j, b in enumerate(q):
                r[i + j] ^= GF.mul(a, b)
    if trunc is not None:
        r = r[:trunc]
    return r


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------


def generator(nsym: int) -> list[int]:
    """g(x) = prod_{i=0}^{nsym-1} (x - a^i), highest degree first, monic."""
    g = [1]
    for i in range(nsym):
        g = poly_mul(g, [1, GF.exp[i]])
    return g


def encode(msg: bytes | list[int], nsym: int) -> bytes:
    """Systematic encoding: msg followed by nsym parity bytes."""
    msg = list(msg)
    if not msg:
        raise ValueError("empty message")
    if len(msg) + nsym > 255:
        raise ValueError("code word longer than 255 symbols")
    g = generator(nsym)
    parity = poly_divmod(msg + [0] * nsym, g)[1]
    return bytes(msg + parity)


def syndromes(word: bytes | list[int], nsym: int) -> list[int]:
    """S_i = word(a^i) for i in 0..nsym-1; all zero iff word is a code word."""
    return [poly_eval(list(word), GF.exp[i]) for i in range(nsym)]


class ReedSolomonError(ValueError):
    """Raised when a block cannot be decoded (too many errata)."""


# ---------------------------------------------------------------------------
# Decoding
# ---------------------------------------------------------------------------


def berlekamp_massey(synd: list[int]) -> list[int]:
    """Shortest LFSR (lowest-first) generating the syndrome sequence."""
    C = [1]
    B = [1]
    L = 0
    m = 1
    b = 1
    N = len(synd)
    for n in range(N):
        d = synd[n]
        for i in range(1, L + 1):
            d ^= GF.mul(C[i] if i < len(C) else 0, synd[n - i])
        if d == 0:
            m += 1
            continue
        coef = GF.div(d, b)
        T = list(C)
        if len(C) < len(B) + m:
            C = C + [0] * (len(B) + m - len(C))
        for j in range(len(B)):
            C[j + m] ^= GF.mul(coef, B[j])
        if 2 * L <= n:
            L = n + 1 - L
            B = T
            b = d
            m = 1
        else:
            m += 1
    while len(C) > 1 and C[-1] == 0:
        C.pop()
    return C


def chien_search(locator: list[int], n: int) -> list[int]:
    """Positions j in 0..n-1 where X_j^-1 is a root of the locator.

    Position j carries X_j = a^(n-1-j).
    """
    positions = []
    for j in range(n):
        Xinv = GF.inv(GF.pow(ALPHA, n - 1 - j))
        if eval_lowest_first(locator, Xinv) == 0:
            positions.append(j)
    return positions


def forney(omega: list[int], errata_locator: list[int], positions: list[int], n: int) -> list[int]:
    """Error values for the given positions.

    e_k = X_k * Omega(X_k^-1) / Psi'(X_k^-1), with Psi the errata locator
    and Omega = S * Psi mod x^nsym.
    """
    # formal derivative of Psi in characteristic 2: Psi'(x) = sum over the
    # odd powers Psi_m x^(m-1) -- keep the zeros so indices stay powers of x
    deriv = [0] * max(1, len(errata_locator) - 1)
    for m in range(1, len(errata_locator), 2):
        deriv[m - 1] = errata_locator[m]
    values = []
    for j in positions:
        X = GF.pow(ALPHA, n - 1 - j)
        Xinv = GF.inv(X)
        num = GF.mul(X, eval_lowest_first(omega, Xinv))
        den = eval_lowest_first(deriv, Xinv)
        if den == 0:
            raise ReedSolomonError("Forney denominator vanished")
        values.append(GF.div(num, den))
    return values


def decode(word: bytes | list[int], nsym: int, erasures: list[int] | tuple = ()) -> bytes:
    """Correct a code word in place; raise ReedSolomonError if impossible.

    erasures are 0-based positions known to be corrupt (their values are
    still unknown).  Decoding succeeds when 2*errors + erasures <= nsym.
    """
    word = list(word)
    n = len(word)
    if nsym < 1 or n > 255:
        raise ValueError("bad code parameters")
    erasures = list(erasures)
    if len(set(erasures)) != len(erasures) or any(j < 0 or j >= n for j in erasures):
        raise ValueError("invalid erasure positions")
    if len(erasures) > nsym:
        raise ReedSolomonError("more erasures than parity symbols")

    synd = syndromes(word, nsym)

    # erasure locator Gamma(x) = prod (1 - X_e x), lowest-first
    gamma = [1]
    for j in erasures:
        X = GF.pow(ALPHA, n - 1 - j)
        gamma = poly_mul_lowest(gamma, [1, X])

    if all(s == 0 for s in synd):
        return bytes(word)

    if erasures:
        # Forney syndromes: T = S * Gamma mod x^nsym.  The erasure factors
        # cancel from T_f onwards, leaving a plain error sequence that BM
        # can solve; the errata locator is Gamma * (error locator).
        f = len(erasures)
        modified = poly_mul_lowest(synd, gamma, trunc=nsym)[f:]
        err_loc = berlekamp_massey(modified)
        errata_loc = poly_mul_lowest(gamma, err_loc)
    else:
        errata_loc = berlekamp_massey(synd)

    positions = chien_search(errata_loc, n)
    if len(positions) != len(errata_loc) - 1:
        raise ReedSolomonError(
            f"locator degree {len(errata_loc) - 1} but {len(positions)} roots found"
        )
    # every declared erasure must be among the roots
    if not set(erasures) <= set(positions):
        raise ReedSolomonError("erasure position not among locator roots")

    omega = poly_mul_lowest(synd, errata_loc, trunc=nsym)
    values = forney(omega, errata_loc, positions, n)
    for j, e in zip(positions, values):
        word[j] ^= e

    if any(syndromes(word, nsym)):
        raise ReedSolomonError("correction failed: residual syndromes nonzero")
    return bytes(word)


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Reed-Solomon over GF(256): corrupt and heal")
    ap.add_argument("--nsym", type=int, default=6, help="parity symbols (corrects nsym//2 errors)")
    ap.add_argument("--errors", type=int, default=2, help="number of random errors to inject")
    ap.add_argument("--erasures", type=int, default=0, help="number of erasures to inject")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--message", default="hello world")
    args = ap.parse_args(argv)

    rng = random.Random(args.seed)
    msg = args.message.encode()
    code = encode(msg, args.nsym)
    bad = bytearray(code)
    positions = rng.sample(range(len(bad)), min(args.errors + args.erasures, len(bad)))
    for j in positions:
        bad[j] ^= rng.randrange(1, 256)
    erasures = positions[: args.erasures]

    print(f"message   {msg!r}")
    print(f"code word {bytes(code).hex(' ')}")
    print(f"received  {bytes(bad).hex(' ')}  ({len(positions)} errata, {len(erasures)} erasures)")
    try:
        healed = decode(bytes(bad), args.nsym, erasures)
    except ReedSolomonError as exc:
        print(f"decoder refused: {exc}")
        return 1
    print(f"healed    {healed.hex(' ')}")
    print(f"message   {healed[: len(msg)]!r}  ({'intact' if healed == code else 'WRONG'})")
    return 0 if healed == code else 2


if __name__ == "__main__":
    raise SystemExit(main())
