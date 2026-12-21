"""064 -- FFT vs NTT (copied verbatim from experiments/064-fft-ntt/main.py).

Multiply integer polynomials (equivalently: convolve integer sequences) with

  * naive_mul    -- the O(n^2) schoolbook product: the oracle;
  * fft_mul      -- an iterative radix-2 Cooley-Tukey FFT over complex
                    doubles, rounded back to integers;
  * ntt_mul      -- the same butterfly network over Z/pZ for an NTT-friendly
                    prime p = c * 2^k + 1: exact, but only modulo p;
  * crt_mul      -- three NTTs under three primes, recombined by the Chinese
                    remainder theorem into the exact signed integer product
                    while it fits in (p1 p2 p3) / 2.

The question this experiment asks: the FFT is fast and the NTT is exact --
where does the FFT stop being trustworthy, and how far does the NTT carry
exactness before the modulus wraps?  The FFT reports its own worst rounding
distance (how far any output sat from the nearest integer), and the battery
measures how that distance grows with length and coefficient size, where
rounding first produces a wrong coefficient, and whether a small reported
distance can be read as "the answer is right".

Everything is plain Python: complex arithmetic from the language, modular
arithmetic from pow().
"""
import cmath
import math
import random

# ---------------------------------------------------------------------------
# The oracle


def naive_mul(a, b):
    """Schoolbook product of coefficient lists (lowest degree first)."""
    if not a or not b:
        return []
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                out[i + j] += x * y
    return out


def next_pow2(n):
    """Smallest power of two >= n (and >= 1)."""
    m = 1
    while m < n:
        m <<= 1
    return m


def bit_reverse_permute(a):
    """Reorder a (length a power of two) into bit-reversed index order, in place."""
    n = len(a)
    if n & (n - 1):
        raise ValueError('length must be a power of two')
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    return a


# ---------------------------------------------------------------------------
# Complex FFT


def fft(a, invert=False):
    """Iterative radix-2 DFT of a list of complex numbers (length 2^k).

    Forward uses w = exp(-2 pi i / n); the inverse uses the conjugate root
    and divides by n, so fft(fft(a), invert=True) == a up to rounding.
    Twiddles are computed directly per stage (not by repeated multiplication)
    so their error does not accumulate across a stage.
    """
    a = [complex(x) for x in a]
    n = len(a)
    if n == 0:
        return a
    bit_reverse_permute(a)
    sign = 1 if invert else -1
    length = 2
    while length <= n:
        half = length // 2
        tw = [cmath.exp(sign * 2j * math.pi * k / length) for k in range(half)]
        for start in range(0, n, length):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * tw[k]
                a[start + k] = u + v
                a[start + k + half] = u - v
        length <<= 1
    if invert:
        a = [x / n for x in a]
    return a


def dft_naive(a, invert=False):
    """O(n^2) DFT straight from the definition: an oracle for fft()."""
    n = len(a)
    sign = 1 if invert else -1
    out = []
    for k in range(n):
        s = 0j
        for j, x in enumerate(a):
            s += x * cmath.exp(sign * 2j * math.pi * j * k / n)
        out.append(s / n if invert else s)
    return out


class FFTResult(list):
    """The rounded product, carrying the worst rounding distance seen.

    max_err is max |x - round(x)| over the real parts of the inverse
    transform, plus the largest stray imaginary part -- the FFT's own
    estimate of how close it came to rounding the wrong way.
    """
    max_err = 0.0
    max_imag = 0.0


def fft_mul(a, b):
    """Integer product via complex FFT, rounded.  Returns an FFTResult."""
    if not a or not b:
        r = FFTResult()
        return r
    m = len(a) + len(b) - 1
    n = next_pow2(m)
    fa = fft(list(a) + [0] * (n - len(a)))
    fb = fft(list(b) + [0] * (n - len(b)))
    prod = fft([x * y for x, y in zip(fa, fb)], invert=True)[:m]
    out = FFTResult(int(round(z.real)) for z in prod)
    out.max_err = max(abs(z.real - round(z.real)) for z in prod)
    out.max_imag = max(abs(z.imag) for z in prod)
    return out


# The FFT's self-check.  max_err alone is not enough: once a product
# coefficient's magnitude passes 2^53, doubles are spaced >= 1 apart, every
# output *is* an integer, and max_err reads 0.0 on a wrong answer.  So trust
# needs both a small rounding distance and a magnitude bound below 2^53.
TRUST_ERR = 0.25
TRUST_MAGNITUDE = 2 ** 52


def magnitude_bound(a, b):
    """Upper bound on |c_k| for every coefficient of a*b."""
    if not a or not b:
        return 0
    return min(len(a), len(b)) * max(map(abs, a)) * max(map(abs, b))


def fft_trustworthy(result, a, b):
    """True when fft_mul's result passes both halves of the self-check."""
    return (result.max_err < TRUST_ERR
            and magnitude_bound(a, b) < TRUST_MAGNITUDE)


class UntrustedResult(ArithmeticError):
    """fft_mul could not vouch for its rounding."""


def fft_mul_checked(a, b):
    """fft_mul, but raise instead of returning an answer it cannot vouch for."""
    r = fft_mul(a, b)
    if not fft_trustworthy(r, a, b):
        raise UntrustedResult(
            f'rounding distance {r.max_err:.3g}, magnitude bound '
            f'2^{magnitude_bound(a, b).bit_length()}')
    return r


# ---------------------------------------------------------------------------
# Number-theoretic transform

# (prime, primitive root); each prime is c * 2^k + 1 with k >= 22, so the NTT
# reaches length 2^22 under all three.
NTT_PRIMES = (
    (998244353, 3),   # 119 * 2^23 + 1
    (167772161, 3),   #   5 * 2^25 + 1
    (469762049, 3),   #   7 * 2^26 + 1
)


def is_prime(n):
    """Deterministic trial division (the primes here are < 2^30)."""
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    f = 3
    while f * f <= n:
        if n % f == 0:
            return False
        f += 2
    return True


def factorize(n):
    """Prime factors of n (as a sorted list of distinct primes)."""
    out = []
    f = 2
    while f * f <= n:
        if n % f == 0:
            out.append(f)
            while n % f == 0:
                n //= f
        f += 1 if f == 2 else 2
    if n > 1:
        out.append(n)
    return out


def two_adicity(p):
    """Largest k with 2^k dividing p - 1: the longest power-of-two NTT mod p."""
    k = 0
    m = p - 1
    while m % 2 == 0:
        m //= 2
        k += 1
    return k


def is_primitive_root(g, p):
    """g generates (Z/pZ)^* iff g^((p-1)/q) != 1 for every prime q | p-1."""
    return all(pow(g, (p - 1) // q, p) != 1 for q in factorize(p - 1))


def ntt(a, p, g, invert=False):
    """Iterative radix-2 NTT over Z/pZ (length a power of two dividing p-1)."""
    a = [x % p for x in a]
    n = len(a)
    if n == 0:
        return a
    if (p - 1) % n:
        raise ValueError(f'length {n} does not divide p-1 for p={p}')
    bit_reverse_permute(a)
    length = 2
    while length <= n:
        w = pow(g, (p - 1) // length, p)
        if invert:
            w = pow(w, p - 2, p)
        half = length // 2
        tw = [1] * half
        for k in range(1, half):
            tw[k] = tw[k - 1] * w % p
        for start in range(0, n, length):
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * tw[k] % p
                a[start + k] = (u + v) % p
                a[start + k + half] = (u - v) % p
        length <<= 1
    if invert:
        n_inv = pow(n, p - 2, p)
        a = [x * n_inv % p for x in a]
    return a


def ntt_mul(a, b, p=NTT_PRIMES[0][0], g=NTT_PRIMES[0][1]):
    """Product of a and b with every coefficient reduced into [0, p)."""
    if not a or not b:
        return []
    m = len(a) + len(b) - 1
    n = next_pow2(m)
    fa = ntt(list(a) + [0] * (n - len(a)), p, g)
    fb = ntt(list(b) + [0] * (n - len(b)), p, g)
    return ntt([x * y % p for x, y in zip(fa, fb)], p, g, invert=True)[:m]


def crt(residues, moduli):
    """Smallest non-negative x with x = r_i (mod m_i), moduli pairwise coprime."""
    x, m = 0, 1
    for r, mi in zip(residues, moduli):
        # Solve x + m*t = r (mod mi)
        t = (r - x) * pow(m, -1, mi) % mi
        x += m * t
        m *= mi
    return x


CRT_MODULUS = math.prod(p for p, _ in NTT_PRIMES)


def crt_mul(a, b):
    """Exact signed integer product via three NTTs and CRT.

    Correct as long as every true product coefficient c satisfies
    |c| < CRT_MODULUS / 2 (about 2^85); raises OverflowError when the
    inputs' bound says that cannot be guaranteed.
    """
    if not a or not b:
        return []
    bound = magnitude_bound(a, b)
    if 2 * bound >= CRT_MODULUS:
        raise OverflowError('product coefficients may exceed the CRT range')
    parts = [ntt_mul(a, b, p, g) for p, g in NTT_PRIMES]
    moduli = [p for p, _ in NTT_PRIMES]
    out = []
    for residues in zip(*parts):
        x = crt(residues, moduli)
        if x > CRT_MODULUS // 2:
            x -= CRT_MODULUS
        out.append(x)
    return out


# ---------------------------------------------------------------------------
# Big integers through the convolution


def to_limbs(x, base):
    """Non-negative int -> little-endian limbs in the given base."""
    if x < 0:
        raise ValueError('non-negative only')
    out = []
    while x:
        x, r = divmod(x, base)
        out.append(r)
    return out or [0]


def from_limbs(limbs, base):
    """Little-endian limbs (any size, carries allowed) -> int."""
    x = 0
    for limb in reversed(limbs):
        x = x * base + limb
    return x


def bigint_mul(x, y, base=10 ** 4, engine=crt_mul):
    """Multiply Python ints by convolving their limbs; sign handled outside."""
    sign = -1 if (x < 0) != (y < 0) else 1
    c = engine(to_limbs(abs(x), base), to_limbs(abs(y), base))
    # Carry propagation turns the convolution back into canonical limbs.
    carry = 0
    limbs = []
    for v in c:
        carry, r = divmod(v + carry, base)
        limbs.append(r)
    while carry:
        carry, r = divmod(carry, base)
        limbs.append(r)
    return sign * from_limbs(limbs, base)


# ---------------------------------------------------------------------------
# The error study


def random_poly(rng, n, bound, signed=False):
    lo = -bound if signed else 0
    return [rng.randint(lo, bound) for _ in range(n)]


def error_row(rng, n, bits, trials=3, worst=False):
    """Run fft_mul at length n with coefficients < 2^bits.

    Returns (max reported rounding distance, number of wrong products,
    number of trials).  worst=True uses all-maximal coefficients, which
    make every product coefficient as large as possible.
    """
    bound = (1 << bits) - 1
    max_err = 0.0
    wrong = 0
    for _ in range(trials):
        if worst:
            a = [bound] * n
            b = [bound] * n
        else:
            a = random_poly(rng, n, bound)
            b = random_poly(rng, n, bound)
        r = fft_mul(a, b)
        max_err = max(max_err, r.max_err)
        if list(r) != crt_mul(a, b):
            wrong += 1
    return max_err, wrong, trials


def first_failure(rng, n, trials=3, start=10, stop=40):
    """Smallest coefficient bit-width at which fft_mul is wrong at length n."""
    for bits in range(start, stop + 1):
        _, wrong, _ = error_row(rng, n, bits, trials)
        if wrong:
            return bits
    return None


def main():
    rng = random.Random(64)

    print('NTT primes (p, g, 2-adicity, primitive root checked):')
    for p, g in NTT_PRIMES:
        print(f'  p = {p:>10}  g = {g}  p-1 = 2^{two_adicity(p)} * '
              f'{(p - 1) >> two_adicity(p)}  prime={is_prime(p)}  '
              f'primitive={is_primitive_root(g, p)}')
    print(f'  CRT range: |c| < {CRT_MODULUS // 2} (~2^{CRT_MODULUS.bit_length() - 1})')

    print()
    a, b = [1, 2, 3], [4, 5, 6]
    print(f'(1 + 2x + 3x^2)(4 + 5x + 6x^2):')
    print(f'  naive {naive_mul(a, b)}')
    print(f'  fft   {list(fft_mul(a, b))}')
    print(f'  ntt   {ntt_mul(a, b)}')
    print(f'  crt   {crt_mul(a, b)}')

    print()
    print('random agreement (200 pairs, length 1..64, signed 16-bit):')
    agree = 0
    for _ in range(200):
        a = random_poly(rng, rng.randint(1, 64), 2 ** 15, signed=True)
        b = random_poly(rng, rng.randint(1, 64), 2 ** 15, signed=True)
        ref = naive_mul(a, b)
        p = NTT_PRIMES[0][0]
        ok = (list(fft_mul(a, b)) == ref and crt_mul(a, b) == ref
              and ntt_mul(a, b) == [x % p for x in ref])
        agree += ok
    print(f'  all four agree on {agree}/200')

    print()
    print('FFT rounding distance, random coefficients < 2^bits (3 trials each):')
    lengths = [64, 256, 1024, 4096]
    bit_list = [8, 12, 16, 18, 20, 22, 24]
    print('  bits ' + ''.join(f'{"n=" + str(n):>16}' for n in lengths))
    for bits in bit_list:
        cells = []
        for n in lengths:
            err, wrong, trials = error_row(rng, n, bits)
            mark = f' ({wrong} bad)' if wrong else ''
            cells.append(f'{err:.1e}{mark}')
        print(f'  {bits:>4} ' + ''.join(f'{c:>16}' for c in cells))

    print()
    print('first coefficient width at which fft_mul gives a wrong product:')
    for n in lengths:
        bits = first_failure(rng, n)
        mag = 2 * bits + math.log2(n)
        print(f'  n={n:>5}: {bits} bits (product coefficients up to ~2^{mag:.0f})')

    print()
    print('all-maximal coefficients (worst case for magnitude), n=1024:')
    for bits in (16, 18, 19, 20, 21):
        err, wrong, _ = error_row(rng, 1024, bits, trials=1, worst=True)
        print(f'  {bits} bits: rounding distance {err:.1e}, '
              f'{"WRONG" if wrong else "correct"}')

    print()
    print('the self-check: is a small rounding distance enough to trust?')
    trusted = trusted_wrong = small_err_wrong = 0
    for _ in range(300):
        n = rng.choice([16, 64, 256, 1024])
        bits = rng.randint(14, 28)
        a = random_poly(rng, n, (1 << bits) - 1)
        b = random_poly(rng, n, (1 << bits) - 1)
        r = fft_mul(a, b)
        right = list(r) == crt_mul(a, b)
        if fft_trustworthy(r, a, b):
            trusted += 1
            trusted_wrong += not right
        if r.max_err < TRUST_ERR and not right:
            small_err_wrong += 1
    print(f'  300 random products (n 16..1024, 14..28 bits): {trusted} trusted, '
          f'{trusted_wrong} of those wrong')
    print(f'  wrong answers with rounding distance < {TRUST_ERR} '
          f'(distance check alone): {small_err_wrong}')

    print()
    x = rng.getrandbits(20000)
    y = rng.getrandbits(20000)
    z = bigint_mul(x, y)
    print(f'big integers: {x.bit_length()}-bit x {y.bit_length()}-bit via '
          f'base-10^4 limbs and CRT-NTT: matches Python int: {z == x * y}')
    zf = bigint_mul(x, y, base=10 ** 4, engine=fft_mul)
    print(f'  same limbs via complex FFT: matches: {zf == x * y}')
    zf = bigint_mul(x, y, base=2 ** 24, engine=fft_mul)
    print(f'  base 2^24 limbs via complex FFT: matches: {zf == x * y}')


if __name__ == '__main__':
    main()
