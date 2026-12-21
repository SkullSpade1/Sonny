"""061 -- Knuth-Bendix completion.

Equations are knowledge; rewriting is computation. Knuth-Bendix completion
bridges them: orient every equation into a rewrite rule with a well-founded
reduction order (here the lexicographic path order, LPO), then close the rule
set under critical pairs -- the overlaps where two rules can rewrite the same
term differently -- until every overlap joins. If it converges, the result is
a convergent rewrite system: terminating because every rule decreases in LPO,
confluent because every critical pair joins, and therefore (Birkhoff) a
decision procedure for the original equational theory.

It can also diverge, and it does: some theories need infinitely many rules.
The engine runs under a step budget and reports ``ok=False`` with whatever
equations it could not orient or join rather than pretending to finish.

Terms are ``(symbol, args)`` pairs -- ``('e', ())``, ``('m', (x, y))`` -- and
variables are symbols beginning with ``?``: ``('?x', ())``.
"""

import sys
from collections import Counter, namedtuple

# ---------------------------------------------------------------- terms


def is_var(t):
    return t[0].startswith("?")


def fn(name, *args):
    return (name, tuple(args))


def term_size(t):
    return 1 + sum(term_size(a) for a in t[1])


def term_vars(t):
    out = set()
    stack = [t]
    while stack:
        u = stack.pop()
        if is_var(u):
            out.add(u[0])
        else:
            stack.extend(u[1])
    return out


def occurs_var(v, t):
    if is_var(t):
        return t[0] == v
    return any(occurs_var(v, a) for a in t[1])


def term_str(t):
    if not t[1]:
        return t[0]
    return "%s(%s)" % (t[0], ", ".join(term_str(a) for a in t[1]))


def subterms(t):
    yield t
    for a in t[1]:
        yield from subterms(a)


def all_positions(t):
    yield ()
    for i, a in enumerate(t[1]):
        for p in all_positions(a):
            yield (i,) + p


def subterm_at(t, pos):
    for i in pos:
        t = t[1][i]
    return t


def replace_at(t, pos, new):
    if not pos:
        return new
    i = pos[0]
    args = list(t[1])
    args[i] = replace_at(args[i], pos[1:], new)
    return (t[0], tuple(args))


# ------------------------------------------------------------ substitutions


def apply_subst(t, s):
    """Apply a substitution (assumed fully resolved, see unify)."""
    if is_var(t):
        return s.get(t[0], t)
    if not t[1]:
        return t
    return (t[0], tuple(apply_subst(a, s) for a in t[1]))


def _walk(t, s):
    while is_var(t) and t[0] in s:
        t = s[t[0]]
    return t


def _occurs(v, t, s):
    t = _walk(t, s)
    if is_var(t):
        return t[0] == v
    return any(_occurs(v, a, s) for a in t[1])


def _unify(a, b, s):
    a = _walk(a, s)
    b = _walk(b, s)
    if a == b:
        return True
    if is_var(a):
        if _occurs(a[0], b, s):
            return False
        s[a[0]] = b
        return True
    if is_var(b):
        if _occurs(b[0], a, s):
            return False
        s[b[0]] = a
        return True
    if a[0] != b[0] or len(a[1]) != len(b[1]):
        return False
    return all(_unify(x, y, s) for x, y in zip(a[1], b[1]))


def _resolve(t, s):
    if is_var(t):
        if t[0] in s:
            return _resolve(s[t[0]], s)
        return t
    return (t[0], tuple(_resolve(a, s) for a in t[1]))


def unify(a, b):
    """Most general unifier of a and b as a dict, or None if they don't unify."""
    s = {}
    if not _unify(a, b, s):
        return None
    return {v: _resolve(u, s) for v, u in s.items()}


def match(pattern, target):
    """Match pattern against target: a dict or None. No variable on the right side."""
    s = {}
    return s if _match(pattern, target, s) else None


def _match(p, t, s):
    if is_var(p):
        if p[0] in s:
            return s[p[0]] == t
        s[p[0]] = t
        return True
    if p[0] != t[0] or len(p[1]) != len(t[1]):
        return False
    return all(_match(x, y, s) for x, y in zip(p[1], t[1]))


class Freshener:
    """Renames a rule's variables apart with globally fresh names.

    ``avoid`` names are never handed out -- normal_form uses it to keep rule
    variables disjoint from the term being rewritten, which is what makes
    matching with repeated variables correct.
    """

    def __init__(self, avoid=()):
        self.n = 0
        self.avoid: set[str] = set(avoid)

    def _new(self):
        while True:
            self.n += 1
            name = "?v%d" % self.n
            if name not in self.avoid:
                self.avoid.add(name)
                return (name, ())

    def rename(self, t):
        return self._go(t, {})

    def rename_rule(self, rule):
        s = {}
        return Rule(self._go(rule.lhs, s), self._go(rule.rhs, s))

    def _go(self, t, s):
        if is_var(t):
            if t[0] not in s:
                s[t[0]] = self._new()
            return s[t[0]]
        return (t[0], tuple(self._go(a, s) for a in t[1]))


# ---------------------------------------------------------------- ordering


class Precedence:
    """Symbol precedence: ``order`` runs from least to greatest."""

    def __init__(self, order):
        self.rank = {sym: i for i, sym in enumerate(order)}

    def greater(self, a, b):
        return self.rank.get(a, -1) > self.rank.get(b, -1)


def lpo_greater(s, t, prec, status=None):
    """The recursive path order with per-symbol status, strictly greater.

    Each symbol's arguments are compared by the multiset extension by default
    (which is exactly LPO); a symbol listed as ``"lex"`` in ``status`` compares
    its arguments lexicographically instead -- that is what lets associativity
    orient, which plain LPO can never do.
    """
    if is_var(t):
        return not is_var(s) and occurs_var(t[0], s)
    if is_var(s):
        return False
    if any(lpo_greater_equal(si, t, prec, status) for si in s[1]):
        return True
    if s[0] == t[0]:
        if status and status.get(s[0]) == "lex":
            return _lex_greater(s[1], t[1], prec, status)
        return _multiset_greater(s[1], t[1], prec, status)
    return prec.greater(s[0], t[0]) and all(lpo_greater(s, tj, prec, status) for tj in t[1])


def lpo_greater_equal(s, t, prec, status=None):
    return s == t or lpo_greater(s, t, prec, status)


def _lex_greater(M, N, prec, status):
    """Lexicographic extension: the first non-equal pair decides, longer wins on a prefix."""
    for x, y in zip(M, N):
        if x == y:
            continue
        return lpo_greater(x, y, prec, status)
    return len(M) > len(N)


def _multiset_greater(M, N, prec, status):
    """Multiset extension: M > N iff M != N and every y in N-M has an x in M-N with x > y."""
    cm, cn = Counter(M), Counter(N)
    if cm == cn:
        return False
    only_m = list((cm - cn).elements())
    only_n = list((cn - cm).elements())
    return all(any(lpo_greater(x, y, prec, status) for x in only_m) for y in only_n)


# --------------------------------------------------------------- rewriting

Rule = namedtuple("Rule", "lhs rhs")


def rewrite_step(t, rules):
    """Rewrite the first (outermost-leftmost) redex, or None if the term is normal."""
    for pos in all_positions(t):
        sub = subterm_at(t, pos)
        for rule in rules:
            s = match(rule.lhs, sub)
            if s is not None:
                return replace_at(t, pos, apply_subst(rule.rhs, s))
    return None


def normal_form(t, rules, limit=10000):
    # Rules are renamed apart from t's variables once: a rewrite never
    # introduces rule variables into the term (every rule's right side has
    # no variables beyond its left side), so this stays valid across steps.
    fresh = Freshener(avoid=term_vars(t))
    fresh_rules = [fresh.rename_rule(r) for r in rules]
    for _ in range(limit):
        t2 = rewrite_step(t, fresh_rules)
        if t2 is None:
            return t
        t = t2
    raise RuntimeError("rewriting did not terminate")


def critical_pairs(rules, fresh=None):
    """All non-trivial critical pairs (peak reducts) of a rule set."""
    fresh = fresh or Freshener()
    out = []
    seen = set()
    for i, rule1 in enumerate(rules):
        for j, rule2 in enumerate(rules):
            l1, r1 = fresh.rename_rule(rule1)
            l2, r2 = fresh.rename_rule(rule2)
            for pos in all_positions(l1):
                if i == j and not pos:
                    continue
                sub = subterm_at(l1, pos)
                if is_var(sub):
                    continue
                mgu = unify(sub, l2)
                if mgu is None:
                    continue
                # the peak: l1 -> root reduct r1, and the inner redex (l2) -> r2
                right = apply_subst(r1, mgu)
                left = replace_at(apply_subst(l1, mgu), pos, apply_subst(r2, mgu))
                if left == right:
                    continue
                key = frozenset((term_str(left), term_str(right)))
                if key in seen:
                    continue
                seen.add(key)
                out.append((left, right))
    return out


# --------------------------------------------------------------- completion

CompletionResult = namedtuple("CompletionResult", "rules pending steps stats ok")


def _eq_key(eq):
    return frozenset((term_str(eq[0]), term_str(eq[1])))


def _dedupe_eqs(eqs):
    seen = set()
    out = []
    for e in eqs:
        k = _eq_key(e)
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    return out


def _rule_key(r):
    return frozenset((term_str(r.lhs), term_str(r.rhs)))


def _dedupe_rules(rules):
    seen = set()
    out = []
    for r in rules:
        k = _rule_key(r)
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def interreduce(rules):
    """Simplify every rule by the others. Returns (rules, equations, ok).

    A rule whose left or right side shrinks is deleted and its simplified form
    comes back as an equation for the main loop to re-orient -- so a rule is
    never silently kept in a non-normal state.
    """
    rules = list(rules)
    equations = []
    budget = 1000
    while budget > 0:
        budget -= 1
        changed = False
        for i, r in enumerate(rules):
            others = rules[:i] + rules[i + 1:]
            lhs = normal_form(r.lhs, others)
            rhs = normal_form(r.rhs, others)
            if (lhs, rhs) != (r.lhs, r.rhs):
                rules = others
                if lhs != rhs:
                    equations.append((lhs, rhs))
                changed = True
                break
        if not changed:
            return rules, equations, True
    return rules, equations, False


def complete(equations, precedence, status=None, max_steps=100, max_rules=60):
    """Complete a set of equations into a convergent rewrite system.

    Returns a CompletionResult; ``ok`` means the rule set is convergent and
    the pending set is empty. Rules are always sound consequences of the
    input equations, even when ``ok`` is False.
    """
    rules = []
    queue = _dedupe_eqs(equations)
    stats = {"oriented": 0, "critical_pairs": 0, "joined_cps": 0, "interreduced": 0}
    fresh = Freshener()
    steps = 0
    while True:
        # simplify, orient and interreduce to a fixed point
        while True:
            new_queue = []
            for a, b in queue:
                a = normal_form(a, rules)
                b = normal_form(b, rules)
                if a == b:
                    continue
                if lpo_greater(a, b, precedence, status):
                    rules.append(Rule(a, b))
                    stats["oriented"] += 1
                elif lpo_greater(b, a, precedence, status):
                    rules.append(Rule(b, a))
                    stats["oriented"] += 1
                else:
                    new_queue.append((a, b))
            queue = _dedupe_eqs(new_queue)
            rules = _dedupe_rules(rules)
            rules, equations, ok = interreduce(rules)
            if not ok:
                return CompletionResult(rules, queue, steps, stats, False)
            stats["interreduced"] += len(equations)
            if not equations:
                break
            queue = _dedupe_eqs(queue + equations)
        if steps >= max_steps or len(rules) >= max_rules:
            return CompletionResult(rules, queue, steps, stats, False)
        cps = critical_pairs(rules, fresh)
        stats["critical_pairs"] += len(cps)
        new_eqs = []
        for a, b in cps:
            a = normal_form(a, rules)
            b = normal_form(b, rules)
            if a == b:
                stats["joined_cps"] += 1
            else:
                new_eqs.append((a, b))
        new_eqs = _dedupe_eqs(new_eqs)
        if not queue and not new_eqs:
            return CompletionResult(rules, [], steps, stats, True)
        queue = _dedupe_eqs(queue + new_eqs)
        steps += 1


# ------------------------------------------------------------------ parsing


def parse_term(text, i=0):
    while i < len(text) and text[i].isspace():
        i += 1
    j = i
    while j < len(text) and (text[j].isalnum() or text[j] in "_?$'"):
        j += 1
    if j == i:
        raise ValueError("expected a term at %r" % text[i:])
    name = text[i:j]
    i = j
    while i < len(text) and text[i].isspace():
        i += 1
    args = []
    if i < len(text) and text[i] == "(":
        i += 1
        while True:
            arg, i = parse_term(text, i)
            args.append(arg)
            while i < len(text) and text[i].isspace():
                i += 1
            if i < len(text) and text[i] == ",":
                i += 1
                continue
            if i < len(text) and text[i] == ")":
                i += 1
                break
            raise ValueError("expected ',' or ')' at %r" % text[i:])
    return (name, tuple(args)), i


def parse_equation(text):
    lhs_text, sep, rhs_text = text.partition("=")
    if not sep:
        raise ValueError("expected '=' in %r" % text)
    lhs, i = parse_term(lhs_text)
    if lhs_text[i:].strip():
        raise ValueError("trailing text in %r" % lhs_text)
    rhs, i = parse_term(rhs_text)
    if rhs_text[i:].strip():
        raise ValueError("trailing text in %r" % rhs_text)
    return (lhs, rhs)


# ------------------------------------------------------------------- demos

GROUP_AXIOMS = [
    "m(e, ?x) = ?x",
    "m(?x, e) = ?x",
    "m(i(?x), ?x) = e",
    "m(?x, i(?x)) = e",
    "m(m(?x, ?y), ?z) = m(?x, m(?y, ?z))",
]


def _show(result, title):
    print(title)
    print("  converged: %s   rules: %d   steps: %d" % (result.ok, len(result.rules), result.steps))
    for r in result.rules:
        print("  %s -> %s" % (term_str(r.lhs), term_str(r.rhs)))
    if result.pending:
        print("  pending (unorientable or unjoined):")
        for a, b in result.pending:
            print("  %s = %s" % (term_str(a), term_str(b)))
    print(
        "  oriented %(oriented)d, critical pairs %(critical_pairs)d, joined %(joined_cps)d, "
        "interreduced %(interreduced)d" % result.stats
    )


def demo_groups():
    equations = [parse_equation(t) for t in GROUP_AXIOMS]
    # Order matters: with m above i, completion diverges (many rules, some
    # unorientable); with i above m it converges to the classic group system.
    prec = Precedence(["e", "m", "i"])
    _show(
        complete(equations, prec, status={"m": "lex"}, max_steps=60),
        "Group axioms, RPO with i > m > e and lexicographic status on m",
    )


def demo_nonconfluent():
    equations = [parse_equation("f(a) = b"), parse_equation("f(a) = c")]
    prec = Precedence(["a", "b", "c", "f"])
    _show(
        complete(equations, prec, max_steps=20),
        "Two rules rewrite the same term: completion must add the missing one",
    )


def main(argv):
    which = argv[1] if len(argv) > 1 else "groups"
    if which == "groups":
        demo_groups()
    elif which == "nonconfluent":
        demo_nonconfluent()
    else:
        print("usage: python3 main.py [groups|nonconfluent]")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
