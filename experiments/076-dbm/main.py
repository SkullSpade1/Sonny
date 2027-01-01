"""076 -- difference-bound matrices on 060's language.

060's intervals bound each variable alone, so they cannot see that
``x - y == 0`` after ``x = y``.  This experiment swaps the domain and keeps
the rest: language, control-flow graph, concrete semantics and worklist
order all come from 060 (``absint.py``).

A difference-bound matrix (DBM) stores one bound ``a - b <= c`` for every
ordered pair of variables, plus a constant zero, so ``x <= 5`` is
``x - 0 <= 5`` and intervals are a special case.

Three analyses are compared:

- ``AbstractMachine``: 060's intervals, unchanged;
- ``LinearMachine``: intervals with the DBM machine's better expression
  handling (``x - x`` cancels, ``x < y`` narrows both sides) but no
  relations.  It shows which gains do not come from the domain;
- ``DbmMachine``: the relational domain.
"""

import random

from absint import (
    AbstractMachine, AnalysisResult, Assert, Assign,
    Bin, Iv, Num, Step, StepLimit, Unknown, Var, add, concrete_run,
    definitely_false, definitely_true, eq, ge, gt, le, lt, mul, ne, parse,
    random_program, subset,
)

ZERO = None  # the name of the constant-zero variable

# ---------------------------------------------------------------------------
# the matrix: m[i][j] bounds v_i - v_j from above; None is "no bound"
# ---------------------------------------------------------------------------


def plus(a, b):
    return None if a is None or b is None else a + b


def tighter(a, b):
    """The smaller of two upper bounds."""
    if a is None:
        return b
    return a if b is None else min(a, b)


def looser(a, b):
    return None if a is None or b is None else max(a, b)


def at_most(a, b):
    """Bound a is at least as tight as bound b."""
    return b is None or (a is not None and a <= b)


class Dbm:
    """Constraints ``a - b <= c`` over named integers.  Never modified in
    place.  Every state except a just-widened one is closed: no entry can
    be tightened by going through a third variable."""

    def __init__(self, names, m=None):
        self.names = list(names)
        self.index = {ZERO: 0}
        for i, name in enumerate(self.names):
            self.index[name] = i + 1
        size = len(self.index)
        self.m = m if m is not None else [
            [0 if i == j else None for j in range(size)] for i in range(size)]

    def like(self, m):
        return Dbm(self.names, m)

    def __eq__(self, other):
        return (isinstance(other, Dbm) and self.names == other.names
                and self.m == other.m)

    def __repr__(self):
        label = {i: "0" if n is ZERO else n for n, i in self.index.items()}
        return "{" + ", ".join(
            "{}-{}<={}".format(label[i], label[j], c)
            for i, row in enumerate(self.m) for j, c in enumerate(row)
            if i != j and c is not None) + "}"

    def diff(self, a, b):
        """The interval of a - b."""
        i, j = self.index[a], self.index[b]
        low = self.m[j][i]
        return Iv(None if low is None else -low, self.m[i][j])

    def __getitem__(self, name):
        return self.diff(name, ZERO)

    def contains(self, env):
        values = [0] + [env[name] for name in self.names]
        return all(c is None or values[i] - values[j] <= c
                   for i, row in enumerate(self.m) for j, c in enumerate(row))

    def close(self):
        """Floyd-Warshall.  ``None`` if the constraints are unsatisfiable."""
        m = [row[:] for row in self.m]
        size = range(len(m))
        for k in size:
            for i in size:
                for j in size:
                    m[i][j] = tighter(m[i][j], plus(m[i][k], m[k][j]))
        if any(m[i][i] < 0 for i in size):
            return None
        return self.like(m)

    def meet(self, a, b, c):
        """Add ``a - b <= c`` to a closed matrix and re-close it in O(n^2):
        a shorter path can only use the new edge once."""
        if c is None:
            return self
        p, q = self.index[a], self.index[b]
        if at_most(self.m[p][q], c):
            return self
        if self.m[q][p] is not None and self.m[q][p] + c < 0:
            return None
        m = self.m
        return self.like([
            [tighter(m[i][j], plus(plus(m[i][p], c), m[q][j]))
             for j in range(len(m))] for i in range(len(m))])

    def forget(self, name):
        """Drop every constraint on ``name``; a closed matrix stays closed."""
        k = self.index[name]
        return self.like([
            [c if i == j or k not in (i, j) else None for j, c in enumerate(row)]
            for i, row in enumerate(self.m)])

    def _zip(self, other, pick):
        return self.like([[pick(a, b) for a, b in zip(r, s)]
                          for r, s in zip(self.m, other.m)])

    def join(self, other):
        """Least upper bound of two closed matrices, itself closed."""
        return self._zip(other, looser)

    def widen(self, other):
        """Drop every bound that ``other`` exceeds.  ``self`` must be the
        previous *unclosed* result: closing it would bring dropped bounds
        back, and the chain might never stop."""
        return self._zip(other, lambda a, b: a if at_most(b, a) else None)

    def subset(self, other):
        return all(at_most(a, b) for r, s in zip(self.m, other.m)
                   for a, b in zip(r, s))


# ---------------------------------------------------------------------------
# linear forms: expressions as (coefficients, constant)
# ---------------------------------------------------------------------------


def combine(f, g, sign):
    """f + sign * g."""
    coefs = dict(f[0])
    for name, k in g[0].items():
        coefs[name] = coefs.get(name, 0) + sign * k
    return {n: k for n, k in coefs.items() if k}, f[1] + sign * g[1]


def linear(expr):
    """The linear form of ``expr``, or ``None``.  Divisions have none, so an
    expression with a form can always be evaluated."""
    if isinstance(expr, Num):
        return {}, expr.value
    if isinstance(expr, Var):
        return {expr.name: 1}, 0
    if expr.op not in ("+", "-", "*"):
        return None
    f, g = linear(expr.left), linear(expr.right)
    if f is None or g is None:
        return None
    if expr.op != "*":
        return combine(f, g, 1 if expr.op == "+" else -1)
    if f[0] and g[0]:
        return None
    if f[0]:
        f, g = g, f
    return combine(({}, 0), g, f[1])


def as_difference(form):
    """``(a, b)`` when the form is ``a - b + constant``, else ``None``."""
    a = b = ZERO
    for name, k in form[0].items():
        if k == 1 and a is ZERO:
            a = name
        elif k == -1 and b is ZERO:
            b = name
        else:
            return None
    return a, b


def intersect(a, b):
    lo = a.lo if b.lo is None else b.lo if a.lo is None else max(a.lo, b.lo)
    return Iv(lo, tighter(a.hi, b.hi))


COMPARE = {"<": lt, "<=": le, ">": gt, ">=": ge, "==": eq, "!=": ne}
NEGATE = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}


# ---------------------------------------------------------------------------
# the two machines
# ---------------------------------------------------------------------------


class LinearMachine(AbstractMachine):
    """060's interval states with linear forms in evaluation and guards."""

    def bound(self, form, state):
        """The interval of a linear form."""
        total = Iv(form[1], form[1])
        for name, k in form[0].items():
            total = add(total, mul(Iv(k, k), state[name]))
        return total

    def meet(self, state, a, b, c):
        """Assume ``a - b <= c``.  Intervals keep only its effect on each
        variable alone."""
        zero = Iv(0, 0)
        va = zero if a is ZERO else state[a]
        vb = zero if b is ZERO else state[b]
        new_a = intersect(va, Iv(None, plus(vb.hi, c)))
        new_b = intersect(vb, Iv(plus(va.lo, -c), None))
        if new_a.is_empty() or new_b.is_empty():
            return None
        out = dict(state)
        if a is not ZERO:
            out[a] = new_a
        if b is not ZERO:
            out[b] = new_b
        return out

    def eval_expr(self, expr, state, alarms):
        value = super().eval_expr(expr, state, alarms)
        if not isinstance(expr, Bin):
            return value
        if expr.op in COMPARE:
            f, g = linear(expr.left), linear(expr.right)
            if f is None or g is None:
                return value
            gap = self.bound(combine(f, g, -1), state)
            return intersect(value, COMPARE[expr.op](gap, Iv(0, 0)))
        form = linear(expr)
        return value if form is None else intersect(value, self.bound(form, state))

    def refine_cmp(self, op, left, right, state, truth):
        if not truth:
            op = NEGATE[op]
        if op in ("<", "<=", "=="):
            state = self.assume(left, right, -1 if op == "<" else 0, state)
        if op in (">", ">=", "==") and state is not None:
            state = self.assume(right, left, -1 if op == ">" else 0, state)
        return state

    def assume(self, left, right, k, state):
        """Assume ``left - right <= k``, as far as single differences can:
        both sides together, then each side against the other's interval."""
        f, g = linear(left), linear(right)
        low = self.eval_expr(left, state, set()).lo
        high = self.eval_expr(right, state, set()).hi
        facts = []
        if f is not None and g is not None:
            facts.append((combine(f, g, -1), k))
        if f is not None and high is not None:
            facts.append((f, high + k))
        if g is not None and low is not None:
            facts.append((combine(({}, 0), g, -1), k - low))
        for form, limit in facts:
            pair = as_difference(form)
            if pair is not None:
                state = self.meet(state, *pair, limit - form[1])
                if state is None:
                    return None
        return state


class DbmMachine(LinearMachine):
    """The same analysis with a difference-bound matrix as its state."""

    def init_state(self):
        return Dbm(self.vars)

    def bound(self, form, state):
        pair = as_difference(form)
        if pair is None:
            return super().bound(form, state)
        return add(state.diff(*pair), Iv(form[1], form[1]))

    def meet(self, state, a, b, c):
        return state.meet(a, b, c)

    def assign(self, name, expr, state, alarms):
        """Bound ``new - v`` for every other v in the old state.  This is
        exact for ``x = y + c``, and for ``x = x + c``."""
        facts = [(ZERO, self.eval_expr(expr, state, alarms))]
        form = linear(expr)
        if form is not None:
            facts += [(v, self.bound(combine(form, ({v: 1}, 0), -1), state))
                      for v in self.vars if v != name]
        out = state.forget(name)
        for v, iv in facts:
            out = out.meet(name, v, iv.hi)
            out = out.meet(v, name, None if iv.lo is None else -iv.lo)
        return out

    def transfer(self, node, state):
        stmt = self.cfg.stmt_of.get(node)
        alarms = set()
        if node is self.cfg.entry:
            out = state
        elif isinstance(stmt, Assign):
            out = self.assign(stmt.name, stmt.expr, state, alarms)
        elif isinstance(stmt, Unknown):
            out = state.forget(stmt.name)
        else:
            return super().transfer(node, state)
        return Step({s: out for s in self.cfg.succ[node]}, alarms)

    def run(self):
        """060's worklist, except that loop heads keep their unclosed
        widened matrix in ``raw`` for the next widening."""
        cfg = self.cfg
        in_state = {node: None for node in cfg.nodes}
        raw = {}
        in_state[cfg.entry] = self.init_state()
        worklist = [cfg.entry]
        counts = {node: 0 for node in cfg.nodes}
        alarms, assert_status = {}, {}
        widen_count = steps = 0
        while worklist:
            node = worklist.pop(0)
            steps += 1
            if steps > self.max_steps:
                raise StepLimit("no convergence in {} steps".format(self.max_steps))
            step = self.transfer(node, in_state[node])
            if step.alarms:
                alarms.setdefault(node, set()).update(step.alarms)
            value = step.assert_value
            if value is not None:
                assert_status[node] = ("proven" if definitely_true(value) else
                                       "fails" if definitely_false(value) else
                                       "may-fail")
            counts[node] += 1
            for succ, new in step.succs.items():
                old = in_state[succ]
                if old is not None:
                    if new.subset(old):
                        continue
                    new = old.join(new)
                    if (succ in cfg.loop_heads and self.widen_after is not None
                            and counts[succ] >= self.widen_after):
                        raw[succ] = raw.get(succ, old).widen(new)
                        new = raw[succ].close()
                        widen_count += 1
                in_state[succ] = new
                if succ not in worklist:
                    worklist.append(succ)
        return AnalysisResult(in_state, alarms, assert_status, widen_count, steps)


# ---------------------------------------------------------------------------
# soundness: 060's fuzz loop, holding the whole matrix to the concrete runs
# ---------------------------------------------------------------------------


def soundness_fuzz(programs=60, runs=8, seed=20261221, concrete_budget=400):
    """Same random draws as 060's ``soundness_fuzz``, so the same programs,
    inputs and concrete states."""
    rng = random.Random(seed)
    checked = relations = 0
    problems = []
    outcomes = {"exit": 0, "assert": 0, "div0": 0, "timeout": 0}
    for _ in range(programs):
        machine = DbmMachine(random_program(rng))
        result = machine.run()
        for _ in range(runs):
            env = {name: rng.randint(-5, 5) for name in machine.vars}
            run = concrete_run(machine.cfg, env, max_steps=concrete_budget, rng=rng)
            outcomes[run.outcome] += 1
            for node, state in run.visited:
                checked += 1
                abstract = result.state_in[node]
                if abstract is None:
                    problems.append("visited unreachable {!r}".format(node))
                    continue
                relations += is_relational(abstract)
                if not abstract.contains(state):
                    problems.append("{!r}: {} not in {}".format(node, state, abstract))
            status = result.assert_status.get(run.at)
            if run.outcome == "assert" and status == "proven":
                problems.append("proven assert failed at {!r}".format(run.at))
            if run.outcome == "div0" and "div0" not in result.alarms.get(run.at, ()):
                problems.append("unflagged division by zero at {!r}".format(run.at))
    return {"checked": checked, "relational": relations,
            "problems": problems, "outcomes": outcomes}


def is_relational(state):
    """Some difference is bounded more tightly than the intervals imply."""
    return any(not subset(add(state[a], Iv(None if state[b].hi is None else -state[b].hi,
                                           None if state[b].lo is None else -state[b].lo)),
                          state.diff(a, b))
               for a in state.names for b in state.names if a != b)


# ---------------------------------------------------------------------------
# which asserts does the relational domain prove?
# ---------------------------------------------------------------------------

MACHINES = (("060", AbstractMachine), ("linear", LinearMachine), ("dbm", DbmMachine))

BENCH = [
    ("copy", "x = y; assert(x - y == 0);"),
    ("offset", "x = y + 3; assert(x > y);"),
    ("guard", "if (x < y) { assert(y - x >= 1); }"),
    ("transitive", "if (x < y) { if (y < z) { assert(x + 2 <= z); } }"),
    ("max", "if (x < y) { m = y; } else { m = x; } assert(m >= x && m >= y);"),
    ("sort", "if (x < y) { t = x; x = y; y = t; } assert(x >= y);"),
    ("lockstep", "x = 0; y = 0; while (x < n) { x = x + 1; y = y + 1; } assert(x == y);"),
    ("count-to-n",
     "if (n >= 0) { i = 0; while (i < n) { i = i + 1; } assert(i == n); }"),
    ("divide-gap", "if (x < y) { z = 1 / (y - x); }"),
    ("cancel", "assert(x - x == 0);"),
    ("countdown", "n = 10; while (n > 0) { n = n - 1; } assert(n == 0);"),
    ("sum", "z = x + y; assert(z - x == y);"),
    ("double", "y = 2 * x; assert(y - x == x);"),
    ("not-equal", "if (x != y) { assert(x - y != 0); }"),
]


def verdict(machine_class, text):
    """The assert's status, or the division's if there is no assert."""
    result = machine_class(parse(text)).run()
    if result.assert_status:
        [status] = result.assert_status.values()
        return status
    return "div0 alarm" if result.alarms else "no alarm"


def compare_random(programs=3000, seed=76):
    """Every assert, division and node of random programs, in all analyses."""
    rng = random.Random(seed)
    stats = {"asserts": 0, "gained": 0, "lost": 0, "nodes": 0,
             "tighter": 0, "looser": 0, "relational": 0}
    for name, _ in MACHINES:
        stats[name] = {"proven": 0, "unreachable": 0, "fails": 0,
                       "may-fail": 0, "alarms": 0}
    for _ in range(programs):
        program = random_program(rng)
        runs = {}
        for name, machine_class in MACHINES:
            machine = machine_class(program)
            runs[name] = machine.run()
            stats[name]["alarms"] += len(runs[name].alarms)
        # build_cfg numbers nodes the same way each time
        for node in machine.cfg.nodes:
            old, new = (runs[name].state_in[node] for name in ("060", "dbm"))
            if isinstance(machine.cfg.stmt_of.get(node), Assert):
                stats["asserts"] += 1
                status = {}
                for name, _ in MACHINES:
                    status[name] = runs[name].assert_status.get(node, "unreachable")
                    stats[name][status[name]] += 1
                safe = {n: s in ("proven", "unreachable") for n, s in status.items()}
                stats["gained"] += safe["dbm"] and not safe["060"]
                stats["lost"] += safe["060"] and not safe["dbm"]
            if old is None and new is None:
                continue
            stats["nodes"] += 1
            if new is None:
                stats["tighter"] += 1
                continue
            stats["relational"] += is_relational(new)
            if old is None or not all(subset(new[v], old[v]) for v in old):
                stats["looser"] += 1
            elif any(new[v] != old[v] for v in old):
                stats["tighter"] += 1
    return stats


def demo():
    row = "{:<12}{:>12}{:>12}{:>12}"
    print(row.format("program", *(name for name, _ in MACHINES)))
    for name, text in BENCH:
        print(row.format(name, *(verdict(cls, text) for _, cls in MACHINES)))

    fuzz = soundness_fuzz()
    print("\nsoundness fuzz: {checked} concrete states checked ({relational} against "
          "a relational state),".format(**fuzz))
    print("{} problems; outcomes {}".format(len(fuzz["problems"]), fuzz["outcomes"]))

    stats = compare_random()
    print("\n3000 random programs, {asserts} asserts".format(**stats))
    row = "{:<8}{:>8}{:>13}{:>7}{:>10}{:>13}"
    print(row.format("", "proven", "unreachable", "fails", "may-fail", "div0 alarms"))
    for name, _ in MACHINES:
        print(row.format(name, *stats[name].values()))
    print("dbm against 060: {gained} asserts gained, {lost} lost".format(**stats))
    print("intervals read off the dbm at {nodes} nodes: {tighter} tighter, {looser} "
          "looser; {relational} nodes relational".format(**stats))


if __name__ == "__main__":
    demo()
