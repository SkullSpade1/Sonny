# 013 -- JSONPath: a query language over JSON

A tiny query engine for JSON-shaped data (dicts and lists): `$.store.book[0].title`,
`$..price`, `$.items[*].name`, `$.items[?(@.price < 10)]`.

Three stages, each one small enough to hold in your head:

1. **Tokenizer** -- characters to tokens (`..` beats `.`, `?( ` is one token, quoted
   members keep their quotes).
2. **Parser** -- recursive descent for the path itself; a Pratt parser for filter
   expressions, where `||` binds loosest, then `&&`, then comparisons, then `!`.
3. **Evaluator** -- a flat walk over a list of `(kind, arg)` steps against a
   *current set* of nodes: every step maps a list of nodes to a list of nodes.
   That one decision is what makes wildcards, recursive descent, slices and
   filters compose without special cases.

## Supported subset

| Syntax | Meaning |
|--------|---------|
| `.name` / `['name']` | member access (quoted form allows dots and spaces) |
| `[0]`, `[-1]` | array index, negative counts from the end |
| `[1:3]`, `[:2]`, `[2:]` | slice (start:stop, no step) |
| `[*]`, `.*` | every child (list elements or dict values) |
| `..name` | recursive descent: every descendant object's `name` member |
| `[?(expr)]` | filter an array: `@` (current item), `.name` chains, literals, `== != < > <= >=`, `&&`, `||`, `!`, parentheses |

## Run it

```sh
python3 jsonpath.py                                     # $..price over the demo
python3 jsonpath.py '$.store.book[?(@.price < 10)].title'
python3 jsonpath.py '$[1:3]' -f data.json                # query a real file
```

Exit code is 0 when at least one node matches, 1 otherwise -- shell-friendly.

## Test it

```sh
python3 -m unittest discover -v
```

## What this one taught

- **Filters compare values, not truthiness.** The first draft of this engine
  evaluated each side of a comparison as a boolean, so `@.price < 10` compared
  `True < 10`. Every example still "looked right" until `@ == 2` matched all
  five items. Splitting evaluation into a *value* view and a *boolean* view
  (the boolean is just `bool(value)`) fixed it; the test that pins it is
  `test_filter_compares_values_not_truthiness`.
- **A `:` anywhere later in the query is not a slice.** The bracket parser
  originally searched the rest of the token stream for `:`, which turned an
  earlier `[0]` into a slice when a later step had one. Bound the search to
  the matching `]`.
- **`[0]` after a filter applies to each matched node**, not to the result
  list -- the same rule as everywhere else in the evaluator, and the same as
  RFC 9535. A filter that yields two objects followed by `[0]` yields nothing,
  because an index selector on an object matches nothing.
- Numbers tokenize as one token (`3.5`), but only when the dot sits between
  digits -- so `2fa` stays a member name.

## Known limits

No slice step (`[::2]`), no unions (`[0,1]`), no functions (`length()`), no
`$..*`, filters apply to arrays only, and `==` uses Python equality (so
`true == 1`). Each would be a natural next step, not a redesign.

Dependency-free.
