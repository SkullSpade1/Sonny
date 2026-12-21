"""LALR(1) parser generator built from canonical LR(1) item sets.

Pipeline: grammar text -> augmented productions -> FIRST sets -> canonical
LR(1) automaton -> merge states with equal cores (LALR) -> parse table with
conflict reporting -> shift/reduce parser.

The two automata are the point of the experiment: canonical LR(1) keeps
lookaheads inside the state, so it can be arbitrarily large; LALR merges
every pair of states with the same LR(0) core, which shrinks the table but
can turn two compatible reductions into a reduce/reduce conflict.

Usage:
    python3 lalr.py GRAMMAR.cfg "token1 token2 ..."
    python3 lalr.py --demo
"""

from __future__ import annotations

from collections import defaultdict

EOF = "$"


class Grammar:
    """A context-free grammar with an augmented start production."""

    def __init__(self, start, productions):
        self.start = start
        self.user_prods = [(lhs, tuple(rhs)) for lhs, rhs in productions]
        nonterminals = {lhs for lhs, _ in self.user_prods} | {start}
        # A fresh augmented start symbol that cannot collide with any symbol.
        aug = start
        while aug in nonterminals or any(
            aug in rhs for _, rhs in self.user_prods
        ):
            aug += "'"
        self.aug_start = aug
        self.prods = [(aug, (start,))] + self.user_prods
        self.nonterminals = {lhs for lhs, _ in self.prods}
        terminals = set()
        for _, rhs in self.prods:
            for sym in rhs:
                if sym not in self.nonterminals:
                    terminals.add(sym)
        if EOF in terminals:
            raise ValueError("%r is reserved as the end-of-input marker" % EOF)
        self.terminals = terminals | {EOF}
        self.prods_for = defaultdict(list)
        for p, (lhs, _) in enumerate(self.prods):
            self.prods_for[lhs].append(p)
        self._first = None

    @classmethod
    def from_text(cls, text):
        """Parse the tiny grammar format: `LHS -> sym sym | sym` per line.

        `#` starts a comment; an empty alternative (or `ε`) is epsilon.
        The first left-hand side is the start symbol.
        """
        start = None
        productions = []
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            if "->" not in line:
                raise ValueError("bad production line: %r" % line)
            lhs, rhs = line.split("->", 1)
            lhs = lhs.strip()
            if not lhs:
                raise ValueError("empty left-hand side: %r" % line)
            if start is None:
                start = lhs
            for alt in rhs.split("|"):
                syms = tuple(alt.split())
                if syms == ("ε",):
                    syms = ()
                productions.append((lhs, syms))
        if start is None:
            raise ValueError("empty grammar")
        return cls(start, productions)

    # -- FIRST --------------------------------------------------------------

    def first_sets(self):
        """Return ({nonterminal: set of terminals}, set of nullable symbols)."""
        if self._first is not None:
            return self._first
        first = {nt: set() for nt in self.nonterminals}
        nullable = set()
        changed = True
        while changed:
            changed = False
            for lhs, rhs in self.prods:
                for sym in rhs:
                    if sym in self.terminals:
                        if sym not in first[lhs]:
                            first[lhs].add(sym)
                            changed = True
                        break
                    new = first[sym] - first[lhs]
                    if new:
                        first[lhs] |= new
                        changed = True
                    if sym not in nullable:
                        break
                else:
                    if lhs not in nullable:
                        nullable.add(lhs)
                        changed = True
        self._first = (first, nullable)
        return self._first

    def first_of(self, symbols, la):
        """FIRST(symbols la): terminals beginning `symbols`, `la` if nullable."""
        first, nullable = self.first_sets()
        out = set()
        for sym in symbols:
            if sym in self.terminals:
                out.add(sym)
                return out
            out |= first[sym]
            if sym not in nullable:
                return out
        out.add(la)
        return out

    # -- automata -----------------------------------------------------------

    def closure(self, items):
        """Close a set of (production, dot, lookahead) items under prediction."""
        result = set(items)
        work = list(result)
        while work:
            p, dot, la = work.pop()
            rhs = self.prods[p][1]
            if dot < len(rhs) and rhs[dot] in self.nonterminals:
                sym = rhs[dot]
                for look in self.first_of(rhs[dot + 1:], la):
                    for q in self.prods_for[sym]:
                        item = (q, 0, look)
                        if item not in result:
                            result.add(item)
                            work.append(item)
        return frozenset(result)

    def lr1_automaton(self):
        """Canonical LR(1): states are closed item sets, transitions by goto."""
        start = self.closure({(0, 0, EOF)})
        states = [start]
        index = {start: 0}
        transitions = {}
        i = 0
        while i < len(states):
            kernels = defaultdict(set)
            for p, dot, la in states[i]:
                rhs = self.prods[p][1]
                if dot < len(rhs):
                    kernels[rhs[dot]].add((p, dot + 1, la))
            for sym in sorted(kernels):
                target = self.closure(kernels[sym])
                if target not in index:
                    index[target] = len(states)
                    states.append(target)
                transitions[(i, sym)] = index[target]
            i += 1
        return states, transitions

    def lalr_automaton(self):
        """Merge LR(1) states that share an LR(0) core, unioning lookaheads."""
        states, transitions = self.lr1_automaton()
        core_id = {}
        state_core = []
        for items in states:
            core = frozenset((p, dot) for p, dot, _ in items)
            if core not in core_id:
                core_id[core] = len(core_id)
            state_core.append(core_id[core])
        merged = [set() for _ in core_id]
        for i, items in enumerate(states):
            merged[state_core[i]] |= items
        merged = [frozenset(s) for s in merged]
        merged_transitions = {}
        for (i, sym), j in transitions.items():
            key = (state_core[i], sym)
            target = state_core[j]
            if merged_transitions.setdefault(key, target) != target:
                raise AssertionError("core merge broke goto consistency")
        return merged, merged_transitions


class ParseTable:
    """Actions per (state, terminal), gotos per (state, nonterminal)."""

    def __init__(self, actions, gotos, conflicts):
        self.actions = actions
        self.gotos = gotos
        # (state, terminal, kept action, dropped action), in discovery order.
        self.conflicts = conflicts


def build_table(grammar, states, transitions):
    """Turn an item-set automaton into a parse table, recording conflicts."""
    actions = defaultdict(dict)
    gotos = {}
    conflicts = []

    def add(state, tok, action):
        old = actions[state].get(tok)
        if old is None:
            actions[state][tok] = action
        elif old != action:
            conflicts.append((state, tok, old, action))
            # yacc-style default resolution: shift beats reduce; else keep first.
            if action[0] == "shift" and old[0] != "shift":
                actions[state][tok] = action

    for (i, sym), j in transitions.items():
        if sym in grammar.terminals:
            add(i, sym, ("shift", j))
        else:
            gotos[(i, sym)] = j
    for i, items in enumerate(states):
        for p, dot, la in sorted(items):
            rhs = grammar.prods[p][1]
            if dot == len(rhs):
                if p == 0:
                    add(i, EOF, ("accept",))
                else:
                    add(i, la, ("reduce", p))
    return ParseTable(dict(actions), gotos, conflicts)


def parse(grammar, table, tokens, max_steps=100000):
    """Run the shift/reduce parser; True iff the input is in the language."""
    stack = [0]
    pos = 0
    tokens = list(tokens) + [EOF]
    for _ in range(max_steps):
        state = stack[-1]
        tok = tokens[pos]
        action = table.actions.get(state, {}).get(tok)
        if action is None:
            return False
        kind = action[0]
        if kind == "shift":
            stack.append(action[1])
            pos += 1
        elif kind == "reduce":
            lhs, rhs = grammar.prods[action[1]]
            if rhs:
                del stack[-len(rhs):]
            target = table.gotos.get((stack[-1], lhs))
            if target is None:  # cannot happen for a correctly built table
                return False
            stack.append(target)
        else:  # accept
            return True
    raise RuntimeError("parser exceeded step limit (cyclic grammar?)")


class Parser:
    """A ready-to-run parser over a grammar, in canonical LR(1) or LALR mode."""

    def __init__(self, grammar, mode="lalr"):
        self.grammar = grammar
        if mode == "lr1":
            self.states, transitions = grammar.lr1_automaton()
        elif mode == "lalr":
            self.states, transitions = grammar.lalr_automaton()
        else:
            raise ValueError("mode must be 'lr1' or 'lalr'")
        self.table = build_table(grammar, self.states, transitions)

    def accepts(self, tokens):
        return parse(self.grammar, self.table, tokens)


DEMO_GRAMMARS = {
    "ambiguous-expr": "E -> E + E | E * E | id | ( E )",
    "expr": "E -> E + T | T\nT -> T * F | F\nF -> id | ( E )",
    "lr1-not-lalr": "S -> a A d | b B d | a B e | b A e\nA -> c\nB -> c",
}

DEMO_WORDS = {
    "ambiguous-expr": ["id", "+", "id", "*", "id"],
    "expr": ["id", "+", "id", "*", "id"],
    "lr1-not-lalr": ["a", "c", "e"],
}


def _describe(action):
    if action[0] == "shift":
        return "shift state %d" % action[1]
    if action[0] == "reduce":
        return "reduce p%d" % action[1]
    return "accept"


def demo():
    for name, text in DEMO_GRAMMARS.items():
        g = Grammar.from_text(text)
        lr1_states, lr1_trans = g.lr1_automaton()
        lalr_states, lalr_trans = g.lalr_automaton()
        lr1_table = build_table(g, lr1_states, lr1_trans)
        lalr_table = build_table(g, lalr_states, lalr_trans)
        print("== %s ==" % name)
        print("  states: LR(1) %d -> LALR %d" % (len(lr1_states), len(lalr_states)))
        print("  conflicts: LR(1) %d, LALR %d"
              % (len(lr1_table.conflicts), len(lalr_table.conflicts)))
        for state, tok, kept, dropped in lalr_table.conflicts[:6]:
            print("    state %d on %r: kept %s, dropped %s"
                  % (state, tok, _describe(kept), _describe(dropped)))
        word = DEMO_WORDS[name]
        lr1_ok = parse(g, lr1_table, word)
        lalr_ok = parse(g, lalr_table, word)
        print("  %r: LR(1) %s, LALR %s"
              % (" ".join(word), "accepts" if lr1_ok else "rejects",
                 "accepts" if lalr_ok else "rejects"))
        print()


def main(argv=None):
    import sys

    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] == "--demo":
        demo()
        return 0
    with open(argv[0], encoding="utf-8") as fh:
        grammar = Grammar.from_text(fh.read())
    tokens = argv[1].split() if len(argv) > 1 else []
    lr1 = Parser(grammar, "lr1")
    lalr = Parser(grammar, "lalr")
    print("states: LR(1) %d -> LALR %d"
          % (len(lr1.states), len(lalr.states)))
    print("conflicts: LR(1) %d, LALR %d"
          % (len(lr1.table.conflicts), len(lalr.table.conflicts)))
    for state, tok, kept, dropped in lalr.table.conflicts:
        print("  state %d on %r: kept %s, dropped %s"
              % (state, tok, _describe(kept), _describe(dropped)))
    result = lalr.accepts(tokens)
    print("%s: %r" % ("accepts" if result else "rejects", tokens))
    return 0 if result else 1


if __name__ == "__main__":
    raise SystemExit(main())
