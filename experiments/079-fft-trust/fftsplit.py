"""Verbatim copy of 068's main.py (packing and split limbs), imported by 079.

064 found that a complex-double FFT multiplies integer polynomials correctly
only while product coefficients stay below roughly 2^52 (less for long
inputs), and that its rounding distance alone cannot vouch for an answer.
This experiment tries the two standard repairs and measures exactly how far
each moves the failure line, with 064's three-prime CRT product as the
exact oracle (fftntt.py is a verbatim copy of 064's main.py):

  * plain    -- 064's fft_mul: 2 forward transforms, 1 inverse.
  * packed   -- one complex FFT of a + i b; squaring the spectrum puts
                2 a*b in the imaginary part (since (a + ib)^2 =
                a^2 - b^2 + 2iab).  1 forward, 1 inverse: cheaper, but the
                a^2 and b^2 terms ride along in the real part and add
                rounding noise.
  * split    -- cut every coefficient into hi * 2^s + lo, multiply the
                halves with FFTs, and recombine with exact integer shifts:
                a b = hh 2^2s + (hl + lh) 2^s + ll.  4 forward transforms
                (a_hi, a_lo, b_hi, b_lo) and 3 inverse (hh, hl+lh, ll), each
                on numbers half as wide.
  * split3   -- three-way split for wider coefficients: 6 forward, 5 inverse.

Every method applies 064's two-part trust rule to each transform it inverts
(rounding distance < 0.25, magnitude bound < 2^52) and raises rather than
return a product it cannot vouch for.
"""
import math
import random

from fftntt import (
    TRUST_ERR, TRUST_MAGNITUDE, UntrustedResult, crt_mul, fft, fft_mul,
    magnitude_bound, naive_mul, next_pow2, random_poly,
)

# ---------------------------------------------------------------------------
# Shared pieces


def _round_check(vals, bound, label):
    """Round a list of floats to ints, enforcing the trust rule."""
    err = max((abs(v - round(v)) for v in vals), default=0.0)
    if err >= TRUST_ERR or bound >= TRUST_MAGNITUDE:
        raise UntrustedResult(f'{label}: rounding distance {err:.3g}, '
                              f'magnitude bound 2^{bound.bit_length()}')
    return [int(round(v)) for v in vals], err


class Product(list):
    """An integer product plus the worst rounding distance of any part."""
    max_err = 0.0
    transforms = 0


def plain_mul(a, b, checked=True):
    """064's fft_mul with the trust rule applied (3 transforms)."""
    r = fft_mul(a, b)
    out = Product(r)
    out.max_err = r.max_err
    out.transforms = 3
    if checked and (r.max_err >= TRUST_ERR or magnitude_bound(a, b) >= TRUST_MAGNITUDE):
        raise UntrustedResult('plain: failed the trust rule')
    return out


def packed_mul(a, b, checked=True):
    """a*b from one forward FFT of a + i b: imag(IFFT(FFT(a+ib)^2)) / 2.

    The real part carries a*a - b*b, so the noise the imaginary part sees
    scales with max(|a|, |b|)^2 rather than |a| |b|, and the value rounded is
    2ab, twice the size of the answer.
    """
    if not a or not b:
        return Product()
    m = len(a) + len(b) - 1
    n = next_pow2(m)
    z = [complex(x, 0) for x in a] + [0j] * (n - len(a))
    for k, y in enumerate(b):
        z[k] += 1j * y
    fz = fft(z)
    sq = fft([v * v for v in fz], invert=True)[:m]
    twice = [v.imag for v in sq]  # should be the even integers 2 a*b
    # the real part, a*a - b*b, shares every butterfly: bound both
    big = max(max(map(abs, a)), max(map(abs, b)))
    bound = 2 * max(len(a), len(b)) * big * big
    out = Product()
    if checked:
        vals, err = _round_check(twice, bound, 'packed')
    else:
        vals = [int(round(v)) for v in twice]
        err = max(abs(v - round(v)) for v in twice)
    out.extend(v // 2 for v in vals)
    out.max_err = err
    out.transforms = 2
    return out


def split_parts(a, s, pieces):
    """Split each coefficient into `pieces` signed digits base 2^s.

    a = sum_k part_k * 2^(k s), each digit in [-(2^(s-1)), 2^(s-1)), so the
    pieces are balanced around zero -- that halves their magnitude compared
    with unsigned digits, which is worth one bit of product.
    """
    base = 1 << s
    half = base >> 1
    parts = [[] for _ in range(pieces)]
    for x in a:
        for k in range(pieces):
            if k == pieces - 1:
                d = x
            else:
                d = ((x + half) % base) - half
            parts[k].append(d)
            x = (x - d) >> s
    return parts


def join_parts(parts, s):
    """Inverse of split_parts."""
    out = [0] * len(parts[0])
    for k in reversed(range(len(parts))):
        out = [(o << s) + p for o, p in zip(out, parts[k])]
    return out


def split_mul(a, b, pieces=2, s=None, checked=True):
    """Product via `pieces`-way split limbs.

    Forward transforms: 2 * pieces.  Each output diagonal
    c_t = sum_{i+j=t} A_i B_j is one inverse transform (2 pieces - 1 of
    them), rounded under the trust rule with its own magnitude bound, and
    the diagonals are recombined with exact integer shifts.
    """
    if not a or not b:
        return Product()
    width = max(max(abs(x) for x in a), max(abs(x) for x in b)).bit_length() + 1
    if s is None:
        s = max(1, -(-width // pieces))
    pa = split_parts(a, s, pieces)
    pb = split_parts(b, s, pieces)
    m = len(a) + len(b) - 1
    n = next_pow2(m)
    fa = [fft(p + [0] * (n - len(p))) for p in pa]
    fb = [fft(p + [0] * (n - len(p))) for p in pb]
    total = [0] * m
    worst = 0.0
    for t in range(2 * pieces - 1):
        acc = [0j] * n
        bound = 0
        for i in range(pieces):
            j = t - i
            if 0 <= j < pieces:
                acc = [x + u * v for x, u, v in zip(acc, fa[i], fb[j])]
                bound += magnitude_bound(pa[i], pb[j])
        diag = [v.real for v in fft(acc, invert=True)[:m]]
        if checked:
            vals, err = _round_check(diag, bound, f'split diagonal {t}')
        else:
            vals = [int(round(v)) for v in diag]
            err = max(abs(v - round(v)) for v in diag)
        worst = max(worst, err)
        shift = s * t
        total = [c + (v << shift) for c, v in zip(total, vals)]
    out = Product(total)
    out.max_err = worst
    out.transforms = 2 * pieces + 2 * pieces - 1
    return out


METHODS = {
    'plain': lambda a, b, checked=True: plain_mul(a, b, checked),
    'packed': lambda a, b, checked=True: packed_mul(a, b, checked),
    'split2': lambda a, b, checked=True: split_mul(a, b, 2, checked=checked),
    'split3': lambda a, b, checked=True: split_mul(a, b, 3, checked=checked),
}


# ---------------------------------------------------------------------------
# An exact oracle with no range limit
#
# 064's crt_mul stops at |c| < ~2^85, which split limbs outrun.  Kronecker
# substitution packs a polynomial into one big integer (a(2^k) with k wide
# enough that no coefficient of the product overflows its slot), lets
# Python's own integer multiply do the work, and unpacks balanced digits.


def kronecker_mul(a, b):
    """Exact signed product of integer polynomials via one big-int multiply."""
    if not a or not b:
        return []
    k = magnitude_bound(a, b).bit_length() + 2
    def pack(p):
        v = 0
        for c in reversed(p):
            v = (v << k) + c
        return v
    c = pack(a) * pack(b)
    base = 1 << k
    half = base >> 1
    out = []
    for _ in range(len(a) + len(b) - 1):
        d = ((c + half) % base) - half
        out.append(d)
        c = (c - d) >> k
    if c != 0:
        raise AssertionError('Kronecker unpack left a remainder')
    return out


# ---------------------------------------------------------------------------
# Measuring the failure line


def outcome(method, a, b, exact):
    """'ok' (right and vouched for), 'refused' (raised), or 'WRONG'.

    WRONG means the method returned an incorrect product *without* raising:
    the failure the trust rule exists to prevent.
    """
    try:
        r = METHODS[method](a, b)
    except UntrustedResult:
        return 'refused'
    return 'ok' if list(r) == exact else 'WRONG'


def raw_correct(method, a, b, exact):
    """Is the unchecked result right?  (Where the arithmetic really breaks.)"""
    return list(METHODS[method](a, b, checked=False)) == exact


def lines(rng, n, bits_range, trials=2):
    """Per method: [widest width with every raw result right, widest width
    the trust rule accepts every result, number of WRONG results].

    A method stops being tested once it has failed both ways at some width.
    """
    stats = {m: [None, None, 0] for m in METHODS}
    alive_raw = {m: True for m in METHODS}
    alive_ok = {m: True for m in METHODS}
    for bits in bits_range:
        live = [m for m in METHODS if alive_raw[m] or alive_ok[m]]
        if not live:
            break
        bound = (1 << bits) - 1
        cases = []
        for _ in range(trials):
            a = random_poly(rng, n, bound, signed=True)
            b = random_poly(rng, n, bound, signed=True)
            cases.append((a, b, kronecker_mul(a, b)))
        for m in live:
            for a, b, exact in cases:
                o = outcome(m, a, b, exact)
                if o == 'WRONG':
                    stats[m][2] += 1
                if o != 'ok':
                    alive_ok[m] = False
                if not raw_correct(m, a, b, exact):
                    alive_raw[m] = False
            if alive_raw[m]:
                stats[m][0] = bits
            if alive_ok[m]:
                stats[m][1] = bits
    return stats


def main():
    rng = random.Random(68)

    print('one product, n=256, signed 24-bit coefficients (plain fails here):')
    a = random_poly(rng, 256, 2 ** 24 - 1, signed=True)
    b = random_poly(rng, 256, 2 ** 24 - 1, signed=True)
    exact = kronecker_mul(a, b)
    for m in METHODS:
        r = METHODS[m](a, b, checked=False)
        print(f'  {m:<7} transforms={r.transforms}  max rounding distance '
              f'{r.max_err:.2e}  correct={list(r) == exact}  '
              f'checked: {outcome(m, a, b, exact)}')
    print()

    print('failure lines: widest signed coefficient width (bits) that is')
    print('  raw-correct / accepted by the trust rule, 2 random pairs per width')
    print(f'  {"n":>5} ' + ''.join(f'{m:>14}' for m in METHODS))
    wrong_total = 0
    for n in (64, 256, 1024, 4096):
        st = lines(rng, n, range(16, 80), trials=2)
        cells = [f'{st[m][0]} / {st[m][1]}' for m in METHODS]
        wrong_total += sum(st[m][2] for m in METHODS)
        print(f'  {n:>5} ' + ''.join(f'{c:>14}' for c in cells))
    print(f'  returned-but-wrong products across all of the above: {wrong_total}')
    print('  (oracle: Kronecker substitution through Python big ints, exact at any width)')
    print()

    print('cost: transforms per product and wall time at n=1024, 16-bit:')
    import time
    a = random_poly(rng, 1024, 2 ** 15, signed=True)
    b = random_poly(rng, 1024, 2 ** 15, signed=True)
    for m in METHODS:
        t0 = time.perf_counter()
        for _ in range(3):
            r = METHODS[m](a, b)
        dt = (time.perf_counter() - t0) / 3
        print(f'  {m:<7} {r.transforms:>2} transforms  {dt * 1000:7.1f} ms')
    t0 = time.perf_counter()
    crt_mul(a, b)
    print(f'  crt     ~9 NTTs        {(time.perf_counter() - t0) * 1000:7.1f} ms  (exact)')


if __name__ == '__main__':
    main()
