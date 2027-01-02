"""079 -- Which FFT products can be trusted?

068 accepts a rounded FFT product when every value lies within 0.25 of an
integer and the product's magnitude bound is below 2^52.  Nobody proved that
rule.  This experiment shows that it accepts wrong products, and measures two
replacements on 068's four methods:

  * a-priori  -- a proven bound on the rounding error, computed from the
                 inputs before any transform runs.  Accept below 1/2.
  * residue   -- evaluate a, b and the rounded product at one random point
                 modulo the prime 2^521 - 1 and compare.  A wrong product
                 passes with probability at most degree / (2^521 - 1).

fftntt.py and fftsplit.py are copies of 064's and 068's main.py.
"""
import cmath
import functools
import math
import os
import random
import time
from decimal import Decimal, localcontext
from fractions import Fraction
from multiprocessing import Pool

from fftntt import (
    NTT_PRIMES, UntrustedResult, crt_mul, magnitude_bound, next_pow2, ntt_mul,
    random_poly,
)
from fftsplit import METHODS, split_parts

PIECES = {'split2': 2, 'split3': 3}

# ---------------------------------------------------------------------------
# Rule 1: an a-priori error bound (the README has the proof)

U = Fraction(1, 2 ** 53)                       # unit roundoff of a double
SQRT5 = Fraction(22360679775, 10 ** 10)        # just above sqrt(5)


@functools.lru_cache(maxsize=None)
def twiddle_error(size):
    """Upper bound on |computed - exact| over every twiddle fft() uses at
    this size, measured against 50-digit roots of unity, not assumed."""
    worst = Decimal(0)
    with localcontext() as ctx:
        ctx.prec = 50
        # exact root exp(2 pi i / size), by halving the angle from i = exp(2 pi i / 4)
        c, s = Decimal(0), Decimal(1)
        length = 4
        while length < size:
            half_c = ((1 + c) / 2).sqrt()
            c, s = half_c, s / (2 * half_c)
            length *= 2
        x, y = Decimal(1), Decimal(0)
        roots = []
        for _ in range(size // 2):
            roots.append((x, y))
            x, y = x * c - y * s, x * s + y * c
        length = 2
        while length <= size:
            for k in range(length // 2):
                x, y = roots[k * (size // length)]
                for sign in (1, -1):
                    # the same expression as in fft()
                    w = cmath.exp(sign * 2j * math.pi * k / length)
                    dx, dy = Decimal(w.real) - x, Decimal(w.imag) - sign * y
                    worst = max(worst, (dx * dx + dy * dy).sqrt())
            length *= 2
        worst *= Decimal('1.000001')           # covers the 50-digit rounding
    return Fraction(worst)


@functools.lru_cache(maxsize=None)
def growth(size, terms):
    """g such that an output of two forward transforms, `terms` pointwise
    products added up, and one inverse is off by at most g * sum |a_i| |b_j|."""
    stages = size.bit_length() - 1
    stage = (1 + U) * (1 + SQRT5 * U) * (1 + twiddle_error(size))
    return stage ** (3 * stages) * (1 + SQRT5 * U) * (1 + U) ** (terms - 1) - 1


def sqrt_up(n):
    """A rational just above sqrt(n)."""
    return Fraction(math.isqrt(n << 64) + 1, 2 ** 32) if n else Fraction(0)


def energy(p):
    return sum(x * x for x in p)


def apriori_error(method, a, b):
    """Proven bound on the error of every real number `method` rounds."""
    if not a or not b:
        return Fraction(0)
    size = next_pow2(len(a) + len(b) - 1)
    if method == 'plain':
        return growth(size, 1) * sqrt_up(energy(a) * energy(b))
    if method == 'packed':                     # squares z = a + ib
        return growth(size, 1) * (energy(a) + energy(b))
    pieces = PIECES[method]
    width = max(map(abs, a + b)).bit_length() + 1      # as in split_mul
    s = max(1, -(-width // pieces))
    ea = [energy(p) for p in split_parts(a, s, pieces)]
    eb = [energy(p) for p in split_parts(b, s, pieces)]
    worst = Fraction(0)
    for t in range(2 * pieces - 1):
        pairs = [(i, t - i) for i in range(pieces) if 0 <= t - i < pieces]
        total = sum(sqrt_up(ea[i] * eb[j]) for i, j in pairs)
        worst = max(worst, growth(size, len(pairs)) * total)
    return worst


def apriori_accepts(method, a, b):
    return apriori_error(method, a, b) < Fraction(1, 2)


# ---------------------------------------------------------------------------
# Rule 2: a residue check on the finished product

Q = 2 ** 521 - 1                               # a Mersenne prime


def evaluate(p, x):
    v = 0
    for c in reversed(p):
        v = (v * x + c) % Q
    return v


def residue_accepts(a, b, product, rng):
    """Is product == a * b?  Never rejects a right product below the range
    limit.  rng must not have been used to make the product."""
    if not a or not b:
        return not product
    if len(product) != len(a) + len(b) - 1:
        return False
    # Every error is then smaller than Q, so a wrong product stays wrong mod Q.
    if magnitude_bound(a, b) + max(map(abs, product)) >= Q:
        return False
    x = rng.randrange(Q)
    return evaluate(a, x) * evaluate(b, x) % Q == evaluate(product, x)


def ntt_accepts(a, b, product):
    """The check NEXT.md proposed: compare with an NTT product mod one prime.
    Not a safe rule by itself: it cannot see an error divisible by p."""
    p, g = NTT_PRIMES[0]
    return [c % p for c in product] == ntt_mul(a, b, p, g)


def corruptions(rng, product):
    """(name, damaged copy) pairs; each copy differs from the product."""
    p = NTT_PRIMES[0][0]
    k = rng.randrange(len(product))

    def add(d):
        return product[:k] + [product[k] + d] + product[k + 1:]
    out = [('+1', add(1)), ('-1', add(-1)), ('+2^k', add(1 << rng.randrange(1, 60))),
           ('+NTT prime', add(p)), ('+Q', add(Q)), ('negated', [-c for c in product]),
           ('rotated', product[1:] + product[:1]), ('reversed', product[::-1]),
           ('truncated', product[:-1]), ('extended', product + [0]),
           ('noise', [c + rng.randint(-1, 1) for c in product])]
    return [(name, bad) for name, bad in out if bad != product]


# ---------------------------------------------------------------------------
# Measurements


def exact_mul(a, b):
    """068's Kronecker oracle with byte-aligned slots, so that packing and
    unpacking take linear time.  (068's shifts are quadratic.)"""
    if not a or not b:
        return []
    width = magnitude_bound(a, b).bit_length() // 8 + 1     # bytes per slot
    m = len(a) + len(b) - 1

    def pack(p):
        up = b''.join(max(c, 0).to_bytes(width, 'little') for c in p)
        down = b''.join(max(-c, 0).to_bytes(width, 'little') for c in p)
        return int.from_bytes(up, 'little') - int.from_bytes(down, 'little')
    # Adding half to every slot makes every digit non-negative.
    half = 1 << (8 * width - 1)
    offset = int.from_bytes(half.to_bytes(width, 'little') * m, 'little')
    digits = (pack(a) * pack(b) + offset).to_bytes(width * m, 'little')
    return [int.from_bytes(digits[k:k + width], 'little') - half
            for k in range(0, width * m, width)]

RULES = ('raw', '068', 'apriori', 'residue')
LENGTHS = (64, 256, 1024, 4096)
# 068's rule accepts this product and returns a wrong coefficient.
FOOLS_068 = ([35219893, 31661999, 35375057], [36178434, 31899578, 35550099])


def verdicts(method, a, b, exact, rng):
    """({rule: accepted}, product is right).  'raw' accepts right products."""
    try:
        product, old = METHODS[method](a, b), True
    except UntrustedResult:                    # same arithmetic, no rule
        product, old = METHODS[method](a, b, checked=False), False
    product = list(product)
    right = product == exact
    return {'raw': right,
            '068': old,
            'apriori': apriori_accepts(method, a, b),
            'residue': residue_accepts(a, b, product, rng)}, right


def failure_lines(job):
    """Per rule, the widest width up to which it accepted every product, and
    how many wrong products it accepted.  Goes 3 widths past the last line."""
    method, n, trials = job
    line = dict.fromkeys(RULES)
    alive = dict.fromkeys(RULES, True)
    wrong = dict.fromkeys(RULES, 0)
    past = seen_wrong = 0
    for bits in range(8, 90):
        rng = random.Random(f'079 {n} {bits}')     # same inputs for all methods
        for _ in range(trials):
            a = random_poly(rng, n, (1 << bits) - 1, signed=True)
            b = random_poly(rng, n, (1 << bits) - 1, signed=True)
            accepted, right = verdicts(method, a, b, exact_mul(a, b), rng)
            seen_wrong += not right
            for r in RULES:
                alive[r] &= accepted[r]
                wrong[r] += accepted[r] and not right
        for r in RULES:
            if alive[r]:
                line[r] = bits
        past += not any(alive.values())
        if past == 3:
            break
    return job, line, wrong, seen_wrong


def near_limit(job):
    """Short products whose magnitude bound is just under 2^52, where doubles
    are 1/2 apart.  Returns [products wrong, wrong accepted by each rule]."""
    method, seed, count = job
    rng = random.Random(f'079 near {method} {seed}')
    totals = dict.fromkeys(('wrong',) + RULES[1:], 0)
    for _ in range(count):
        la = rng.choice((3, 4, 5, 8, 16))
        lb = rng.randint(1, la)
        top = math.isqrt((2 ** 52 - 1) // (lb if method != 'packed' else 2 * la))
        # Split methods: a zero low part puts the whole product in one diagonal.
        shift = {'split2': 27, 'split3': 54}.get(method, 0)
        a = [rng.randint(top * 9 // 10, top) << shift for _ in range(la)]
        b = [rng.randint(top * 9 // 10, top) << shift for _ in range(lb)]
        accepted, right = verdicts(method, a, b, exact_mul(a, b), rng)
        if not right:
            totals['wrong'] += 1
            for r in RULES[1:]:
                totals[r] += accepted[r]
    return method, count, totals


def corruption_battery(rng, trials):
    """{corruption: [tried, accepted by residue, accepted by ntt]}."""
    table = {}
    for n in LENGTHS:
        for bits in (8, 20, 40, 60):
            for _ in range(trials):
                a = random_poly(rng, n, (1 << bits) - 1, signed=True)
                b = random_poly(rng, n, (1 << bits) - 1, signed=True)
                exact = exact_mul(a, b)
                if not residue_accepts(a, b, exact, rng):
                    raise AssertionError('a right product was refused')
                reference = ntt_mul(a, b)
                for name, bad in corruptions(rng, exact):
                    row = table.setdefault(name, [0, 0, 0])
                    row[0] += 1
                    row[1] += residue_accepts(a, b, bad, rng)
                    row[2] += [c % NTT_PRIMES[0][0] for c in bad] == reference
    return table


def timings(n, bits, repeats=5):
    rng = random.Random(79)
    a = random_poly(rng, n, 2 ** bits, signed=True)
    b = random_poly(rng, n, 2 ** bits, signed=True)
    product = exact_mul(a, b)
    growth(next_pow2(2 * n - 1), 1)                # cached once per length
    jobs = {'plain, unchecked': lambda: METHODS['plain'](a, b, checked=False),
            'a-priori bound': lambda: apriori_error('plain', a, b),
            'residue check': lambda: residue_accepts(a, b, product, rng),
            'one-prime NTT check': lambda: ntt_accepts(a, b, product),
            'exact CRT product': lambda: crt_mul(a, b)}
    out = {}
    for name, f in jobs.items():
        best = math.inf
        for _ in range(repeats):
            t0 = time.perf_counter()
            f()
            best = min(best, time.perf_counter() - t0)
        out[name] = best * 1000
    return out


def main():
    a, b = FOOLS_068
    print("a product that 068's rule gets wrong:")
    print(f'  a = {a}\n  b = {b}')
    r = METHODS['plain'](a, b)
    print(f'  rounding distance {r.max_err}, magnitude bound 2^{math.log2(magnitude_bound(a, b)):.3f}')
    print(f'  returned - exact: {[x - y for x, y in zip(r, exact_mul(a, b))]}')
    print(f"  a-priori error bound {float(apriori_error('plain', a, b)):.2f}, "
          f'residue check accepts: {residue_accepts(a, b, list(r), random.Random(1))}')

    for name, t in timings(1024, 16).items():
        if name == 'plain, unchecked':
            print('\ntime at n=1024, 16-bit coefficients:')
        print(f'  {name:<20} {t:6.1f} ms')

    with Pool(os.cpu_count()) as pool:
        jobs = [(m, n, 2) for n in reversed(LENGTHS) for m in reversed(METHODS)]
        rows = {job: rest for job, *rest in pool.imap_unordered(failure_lines, jobs)}
        near = pool.map(near_limit, [(m, s, 5000) for m in METHODS for s in range(4)],
                        chunksize=1)

    print('\nwidest signed coefficients (bits) each rule accepts, 2 random pairs per width')
    print("  (gain: bits over 068's rule)")
    print('      n  method    raw  068  a-priori (gain)  residue (gain)')
    total = dict.fromkeys(RULES, 0)
    seen = 0
    for job in sorted(rows, key=lambda j: (j[1], list(METHODS).index(j[0]))):
        line, wrong, seen_wrong = rows[job]
        seen += seen_wrong
        for rule in RULES:
            total[rule] += wrong[rule]
        print(f'  {job[1]:>5}  {job[0]:<7} {line["raw"]:>5} {line["068"]:>4} '
              f'{line["apriori"]:>9} ({line["apriori"] - line["068"]:+d})   '
              f'{line["residue"]:>8} ({line["residue"] - line["068"]:+d})')
    print(f'  wrong products seen: {seen}; accepted by 068 {total["068"]}, '
          f'a-priori {total["apriori"]}, residue {total["residue"]}')

    print('\nshort products just under the 2^52 magnitude limit:')
    print('  method    tried  wrong  accepted wrong by: 068  a-priori  residue')
    for m in METHODS:
        mine = [(c, t) for name, c, t in near if name == m]
        s = {k: sum(t[k] for _, t in mine) for k in mine[0][1]}
        print(f'  {m:<7} {sum(c for c, _ in mine):>7} {s["wrong"]:>6} {s["068"]:>23} '
              f'{s["apriori"]:>9} {s["residue"]:>8}')

    print('\nexact products corrupted on purpose (n 64..4096, 8..60 bits):')
    print('  corruption    tried  accepted by: residue  one-prime NTT')
    for name, (tried, res, ntt) in corruption_battery(random.Random(790), 5).items():
        print(f'  {name:<12} {tried:>6} {res:>21} {ntt:>14}')


if __name__ == '__main__':
    main()
