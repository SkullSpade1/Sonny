"""Tabling: memoized resolution that turns a looping Prolog search into a terminating one.

A definite-clause engine in the Prolog tradition, but every subgoal is tabled:
its answers are collected once, shared by every caller, and the evaluation is a
monotone fixpoint -- a table is re-examined whenever some table has grown new
answers, and the loop ends when nothing changes.

The strategy is the answer-set fixpoint of SLG resolution without SLG's
suspension machinery: the same least fixpoint over the same call graph,
reached by chaotic iteration instead of by resuming suspended consumers.  For
definite programs the answers are therefore SLG's answers; the README is
explicit about the trade-off.

Terms are two-tuples ``(functor, args)``: an atom or constant ``c`` is
``(c, ())``, a compound ``f(a, b)`` is ``(f, (a, b))``, and a variable is a
``Var``.  The empty list is ``('nil', ())`` and a cons cell is
``('cons', (head, tail))``.

A program is a list of clauses, each ``(head, body)`` with body a tuple of
goals; a fact has an empty body::

    edge = [(('edge', (('a', ()), ('b', ()))), ())]

CLI (from this directory)::

    python3 tabling.py            the left-recursive path demo
    python3 tabling.py grammar    the left-recursive grammar demo
"""

import sys


class Var:
    """A logic variable.  Ids are globally unique, so instantiating a clause is fresh."""

    __slots__ = ("id",)
    _next = 0

    def __init__(self):
        Var._next += 1
        self.id = Var._next

    def __repr__(self):
        return "$%d" % self.id


NIL = ("nil", ())


def cons(head, tail):
    return ("cons", (head, tail))


def py_list(items, tail=NIL):
    """Turn a Python list into the term representation."""
    result = tail
    for item in reversed(items):
        result = cons(item, result)
    return result


# -- substitution -----------------------------------------------------------

def walk(term, binding):
    while isinstance(term, Var) and term.id in binding:
        term = binding[term.id]
    return term


def unify(a, b, binding):
    """Unify a and b, extending binding in place.  Returns True on success.

    Iterative with an explicit work list, so deep terms cannot blow the stack.
    No occurs check, as in Prolog.
    """
    work = [(a, b)]
    while work:
        x, y = work.pop()
        x = walk(x, binding)
        y = walk(y, binding)
        if x is y:
            continue
        if isinstance(x, Var):
            binding[x.id] = y
        elif isinstance(y, Var):
            binding[y.id] = x
        elif isinstance(x, tuple) and isinstance(y, tuple):
            if x[0] != y[0] or len(x[1]) != len(y[1]):
                return False
            work.extend(zip(x[1], y[1]))
        else:
            return False
    return True


def resolve(term, binding):
    """Substitute binding into term (returns a new term; unbound variables stay)."""
    term = walk(term, binding)
    if isinstance(term, tuple):
        return (term[0], tuple(resolve(arg, binding) for arg in term[1]))
    return term


def rename(term, renaming=None):
    """Rename every variable in term to a fresh one (shared renaming if given)."""
    renaming = {} if renaming is None else renaming
    if isinstance(term, Var):
        if term.id not in renaming:
            renaming[term.id] = Var()
        return renaming[term.id]
    if isinstance(term, tuple):
        return (term[0], tuple(rename(arg, renaming) for arg in term[1]))
    return term


def fresh_clause(clause):
    """Rename a clause's variables so each use is independent."""
    head, body = clause
    renaming = {}
    return rename(head, renaming), tuple(rename(goal, renaming) for goal in body)


def canonical(term):
    """Rename variables to $0, $1, ... by first occurrence: a variant-independent key."""
    order = {}

    def key(t):
        if isinstance(t, Var):
            if t.id not in order:
                order[t.id] = len(order)
            return ("$", order[t.id])
        if isinstance(t, tuple):
            return (t[0], tuple(key(arg) for arg in t[1]))
        return t

    return key(term)


# -- tabled evaluation ------------------------------------------------------

class Table:
    """One canonical subgoal and the answers derived for it so far."""

    __slots__ = ("goal", "answers", "keys", "clauses")

    def __init__(self, goal):
        self.goal = goal
        self.answers = []   # answer terms, duplicates removed
        self.keys = set()   # canonical keys of the answers
        self.clauses = []   # (head, body) templates whose head is a variant of goal

    def add(self, answer):
        key = canonical(answer)
        if key in self.keys:
            return False
        self.keys.add(key)
        self.answers.append(answer)
        return True


def query_answers(program, query, max_rounds=1000):
    """Evaluate program for query and return the answers of its table.

    Tables are created on demand: solving a body goal that has no table yet
    makes one (with every clause whose head can match it) and continues with
    no answers -- the next round picks up whatever it derives.  Each round
    re-solves every clause of every table against the current answers; the
    loop stops when a full round adds nothing.  That is chaotic iteration to
    the least fixpoint, which for definite programs is exactly SLG's answer
    set, only without suspensions and with plenty of redundant work.
    """
    tables = {}

    def table_for(goal):
        key = canonical(goal)
        if key not in tables:
            table = tables[key] = Table(goal)
            for clause in program:
                head, body = fresh_clause(clause)
                if unify(goal, head, {}):
                    table.clauses.append((head, body))
        return tables[key]

    def solve(body, index, binding):
        if index == len(body):
            yield binding
            return
        goal = resolve(body[index], binding)
        table = table_for(goal)
        for answer in table.answers:
            new_binding = dict(binding)
            if unify(goal, rename(answer), new_binding):
                yield from solve(body, index + 1, new_binding)

    table_for(query)
    rounds = 0
    while True:
        rounds += 1
        if rounds > max_rounds:
            raise RuntimeError("tabling did not converge in %d rounds" % max_rounds)
        before = (len(tables), sum(len(t.answers) for t in tables.values()))
        for table in list(tables.values()):
            for head, body in table.clauses:
                binding = {}
                assert unify(table.goal, head, binding)
                for solution in solve(body, 0, binding):
                    table.add(resolve(table.goal, solution))
        after = (len(tables), sum(len(t.answers) for t in tables.values()))
        if after == before:
            break
    return tables[canonical(query)].answers


def sld_answers(program, query, max_steps=10000):
    """Plain untabled SLD resolution with a step budget.

    Returns (answers, steps, exhausted).  On a left-recursive program the
    search dives forever into the same subgoal, so exhausted is True.
    """
    answers = []
    steps = 0
    stack = [([query], {})]
    while stack:
        steps += 1
        if steps > max_steps:
            return answers, steps, True
        goals, binding = stack.pop()
        if not goals:
            answers.append(resolve(query, binding))
            continue
        first, rest = goals[0], goals[1:]
        for clause in program:
            head, body = fresh_clause(clause)
            new_binding = dict(binding)
            if unify(resolve(first, binding), head, new_binding):
                stack.append((list(body) + rest, new_binding))
    return answers, steps, False


# -- demos ------------------------------------------------------------------

def path_program(edges=(("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"))):
    clauses: list = [(("edge", ((u, ()), (v, ()))), ()) for u, v in edges]
    x, y, z = Var(), Var(), Var()
    clauses.append((("path", (x, y)), (("edge", (x, y)),)))
    clauses.append((("path", (x, y)), (("path", (x, z)), ("edge", (z, y)))))
    return clauses


def demo_path():
    program = path_program()
    query = ("path", (("a", ()), Var()))
    answers = sorted(pretty(a) for a in query_answers(program, query))
    print("query: path(a, Y)   over a -> b -> c -> a, c -> d")
    print("tabled answers:", answers)
    plain, steps, exhausted = sld_answers(program, query, max_steps=5000)
    print("untabled SLD  : %d answers, %d steps, exhausted=%s"
          % (len(plain), steps, exhausted))


def grammar_program(implicit):
    """A left-recursive expression grammar over the terminals a, + and *.

    Hand-written difference lists, or DCG-style productions expanded by
    expand_dcg.  Both describe:  expr --> expr + term | term ;
    term --> term * atom | atom ;  atom --> a.
    """
    clauses = []
    for c in "a+*":
        x = Var()
        # char(c, [c | X], X).
        clauses.append((("char", ((c, ()), cons((c, ()), x), x)), ()))

    if implicit:
        rules = {
            ("expr", 2): [[("expr",), ("plus",), ("term",)], [("term",)]],
            ("term", 2): [[("term",), ("star",), ("atom",)], [("atom",)]],
            ("plus", 2): [[("char", (("+", ()),))]],
            ("star", 2): [[("char", (("*", ()),))]],
            ("atom", 2): [[("char", (("a", ()),))]],
        }
        return expand_dcg(rules) + clauses

    def rule(name, args, body=()):
        clauses.append(((name, tuple(args)), tuple(body)))

    x, y, z, w = Var(), Var(), Var(), Var()
    rule("expr", [x, y], [("expr", (x, z)), ("plus", (z, w)), ("term", (w, y))])
    x, y = Var(), Var()
    rule("expr", [x, y], [("term", (x, y))])
    x, y, z, w = Var(), Var(), Var(), Var()
    rule("term", [x, y], [("term", (x, z)), ("star", (z, w)), ("atom", (w, y))])
    x, y = Var(), Var()
    rule("term", [x, y], [("atom", (x, y))])
    x, y = Var(), Var()
    rule("plus", [x, y], [("char", (("+", ()), x, y))])
    x, y = Var(), Var()
    rule("star", [x, y], [("char", (("*", ()), x, y))])
    x, y = Var(), Var()
    rule("atom", [x, y], [("char", (("a", ()), x, y))])
    return clauses


def expand_dcg(rules):
    """Expand {nonterminal: [[body...], ...]} for arity-2 nonterminals (difference lists)."""
    clauses = []
    for head, bodies in rules.items():
        for body in bodies:
            inp, out = Var(), Var()
            goals = []
            current = inp
            for i, goal in enumerate(body):
                last = i == len(body) - 1
                end = out if last else Var()
                args = () if len(goal) == 1 else goal[1]
                goals.append((goal[0], args + (current, end)))
                current = end
            clauses.append(((head[0], (inp, out)), tuple(goals)))
    return clauses


def pretty(term):
    if isinstance(term, Var):
        return "Y"
    if isinstance(term, tuple):
        name, args = term
        if name == "nil":
            return "[]"
        if name == "cons":
            items = []
            t = term
            while isinstance(t, tuple) and t[0] == "cons":
                items.append(pretty(t[1][0]))
                t = t[1][1]
            if isinstance(t, tuple) and t[0] == "nil":
                return "[" + ", ".join(items) + "]"
            return "[" + ", ".join(items) + " | " + pretty(t) + "]"
        if args:
            return "%s(%s)" % (name, ", ".join(pretty(a) for a in args))
        return str(name)
    return str(term)


def demo_grammar():
    word = py_list([("a", ()), ("+", ()), ("a", ()), ("*", ()), ("a", ())])
    print("word: [a, +, a, *, a]")
    for implicit in (False, True):
        program = grammar_program(implicit)
        answers = query_answers(program, ("expr", (word, NIL)))
        print("%-14s expr(word, []) -> %s"
              % ("DCG-style" if implicit else "hand-written",
                 "accepted" if answers else "rejected"))


def main(argv):
    if len(argv) > 1 and argv[1] == "grammar":
        demo_grammar()
    else:
        demo_path()


if __name__ == "__main__":
    main(sys.argv)
