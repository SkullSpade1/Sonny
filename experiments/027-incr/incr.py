"""A demand-driven incremental computation engine.

The model is small:

* an **input** holds a value set from outside;
* a **derived** node holds a function of other nodes.

Every node remembers when its value last changed and when it was last
verified.  Reading a node after an edit revalidates its dependency cone:
a node is recomputed only if some dependency changed since it was last
verified, and a recomputed node that produces the same value stops the
change from propagating (early cutoff).  Dependencies are recorded during
evaluation, so they may change from one revision to the next.

This is the spreadsheet of experiment 026 generalized: a cell is a node,
a formula is a derived function, and an edit is a revision.
"""

from __future__ import annotations


class CycleError(Exception):
    """A derived node's dynamic dependencies form a cycle."""


class _Node:
    __slots__ = (
        "name", "kind", "fn", "value", "deps", "computed",
        "changed_at", "verified_at", "evals",
    )

    def __init__(self, name, kind, fn=None, value=None):
        self.name = name
        self.kind = kind
        self.fn = fn
        self.value = value
        self.deps: tuple[str, ...] = ()
        self.computed = kind == "input"
        self.changed_at = 0
        self.verified_at = 0
        self.evals = 0


class Engine:
    """A graph of inputs and derived nodes, evaluated on demand."""

    def __init__(self):
        self._nodes: dict[str, _Node] = {}
        self._revision = 1
        self._stack: list[str] = []

    # -- construction ----------------------------------------------------

    def input(self, name: str, value) -> None:
        """Create an input node."""
        if name in self._nodes:
            raise ValueError(f"node {name!r} already exists")
        node = _Node(name, "input", value=value)
        node.changed_at = self._revision
        node.verified_at = self._revision
        self._nodes[name] = node

    def derived(self, name: str, fn) -> None:
        """Create a derived node computing ``fn(get)``.

        ``get(name)`` inside ``fn`` reads another node and records the
        dependency for this revision.
        """
        if name in self._nodes:
            raise ValueError(f"node {name!r} already exists")
        self._nodes[name] = _Node(name, "derived", fn=fn)

    # -- mutation --------------------------------------------------------

    def set(self, name: str, value) -> None:
        """Set an input's value, starting a new revision."""
        node = self._nodes[name]
        if node.kind != "input":
            raise TypeError(f"{name!r} is derived, not an input")
        self._revision += 1
        node.verified_at = self._revision
        if node.value != value:
            node.value = value
            node.changed_at = self._revision

    # -- observation -----------------------------------------------------

    def get(self, name: str):
        """Read a node, revalidating only what is demanded."""
        node = self._nodes[name]
        self._validate(node)
        return node.value

    def deps(self, name: str) -> tuple[str, ...]:
        """The dependencies recorded during the node's last evaluation."""
        return self._nodes[name].deps

    def evals(self, name: str) -> int:
        """How many times the node's function has actually run."""
        return self._nodes[name].evals

    @property
    def revision(self) -> int:
        return self._revision

    # -- the algorithm ---------------------------------------------------

    def _validate(self, node: _Node) -> None:
        rev = self._revision
        if node.computed and node.verified_at == rev:
            return
        if node.kind == "input":
            node.verified_at = rev
            return
        if node.name in self._stack:
            path = " -> ".join(self._stack + [node.name])
            raise CycleError(path)
        self._stack.append(node.name)
        try:
            stale = not node.computed
            for dep_name in node.deps:
                dep = self._nodes[dep_name]
                self._validate(dep)
                if dep.changed_at > node.verified_at:
                    stale = True
            if stale:
                self._recompute(node)
            node.verified_at = rev
        finally:
            self._stack.pop()

    def _recompute(self, node: _Node) -> None:
        rev = self._revision
        recorded: list[str] = []

        def get(name: str):
            dep = self._nodes[name]
            self._validate(dep)
            recorded.append(name)
            return dep.value

        assert node.fn is not None
        node.evals += 1
        value = node.fn(get)
        node.deps = tuple(dict.fromkeys(recorded))
        if not node.computed or value != node.value:
            node.value = value
            node.changed_at = rev
        node.computed = True


def _demo() -> None:
    eng = Engine()
    eng.input("price", 10)
    eng.input("qty", 3)
    eng.derived("subtotal", lambda get: get("price") * get("qty"))
    eng.derived("tax", lambda get: round(get("subtotal") * 0.08, 2))
    eng.derived("total", lambda get: get("subtotal") + get("tax"))

    print("total:", eng.get("total"))
    eng.set("qty", 4)
    print("after qty=4 -> total:", eng.get("total"))
    eng.set("price", 10)  # same value: a revision, but nothing to recompute
    eng.get("total")
    counts = {n: eng.evals(n) for n in ("subtotal", "tax", "total")}
    print("evaluations:", counts)


if __name__ == "__main__":
    _demo()
