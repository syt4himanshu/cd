# AutoMac Semantic Analysis

This document describes Phase 5 of the compiler: the pass that walks a
parsed AST (`docs/AST.md`) and rejects programs that lex and parse fine but
don't mean anything — `if 5GB:`, `notify 42`, comparing a size against a
string, referencing a name that doesn't exist. The implementation lives in
`automac/semantic/` (`types.py`, `symbols.py`, `analyzer.py`).

## 1. The Type System

Every expression is assigned exactly one of:

| Type     | Produced by                                                |
|----------|-------------------------------------------------------------|
| `STRING` | string literals (`"~/Pictures"`)                             |
| `NUMBER` | number literals (`42`, `3.14`)                                |
| `SIZE`   | size literals (`5GB`, `200MB`)                                 |
| `BOOL`   | comparisons (`==`/`>`/`<`), boolean ops (`and`/`or`/`not`), and `exists(...)` |

`PATH` is also a member of the `Type` enum, but — see the design decision
below — no expression is ever *inferred* as `PATH`. It exists only as a
*requirement* certain positions declare.

**Design decision — `NUMBER` and `SIZE` are distinct, non-interchangeable
types.** `5` and `5GB` look similar but mean different things (a count vs.
a quantity of bytes), and the spec is explicit that they must not be
interchangeable. `5 == 5GB` is a type error, not an implicit unit-less
comparison.

**Design decision — `PATH` is "STRING usable as a path," not a distinct
literal type.** The lexer already decided that a path has no distinct
token — it's always written as a plain `STRING` literal (see
`docs/GRAMMAR.md`'s note on paths). Semantic analysis carries that decision
forward: `copy`/`move`'s source and destination, `open`'s target, and
`exists(...)`'s argument all declare they need `Type.PATH`, and that
requirement is satisfied by any expression of type `STRING` — full stop, no
content sniffing. A rejected alternative was checking that the *literal
text* starts with `~`, `/`, or `./` and rejecting other strings; this was
deliberately **not** implemented, because (a) it would make `copy "notes" to
"backup"` (relative-looking but prefix-less path fragments) a false-positive
error, and (b) once the language can hold a string in anything other than a
literal (e.g. future string concatenation), content-based checking stops
being a static, syntactic property anyway. Keeping `PATH` == `STRING` is the
simplest rule that satisfies every example in the spec.

## 2. Type Rules Enforced

| # | Rule | Example that fails |
|---|------|---------------------|
| 1 | Comparison operands (`==`/`>`/`<`) must have the *same* type. | `if free_space > "photos":` (SIZE vs STRING) |
| 2 | `<` and `>` additionally require that shared type to be `NUMBER` or `SIZE` — AutoMac defines no string ordering, so string comparison only supports `==`. | `if "a" > "b":` |
| 3 | `and`/`or` require both operands to be `BOOL`; `not` requires its operand to be `BOOL`. All three produce `BOOL`. | `if 5GB and free_space > 1MB:` |
| 4 | An `if` condition must be `BOOL`. There is no implicit truthiness. | `if 5GB:` |
| 5 | `copy`/`move`'s source and destination must be path-like (`STRING`). | `copy free_space to "~/Backup"` |
| 6 | `open`'s target must be path-like (`STRING`). | `open 5GB` |
| 7 | `notify`'s message must be `STRING`. | `notify 42` |
| 8 | Every `Identifier` must resolve to a known built-in. | `if unknown_var > 5GB:` |
| 9 | Every `CallExpr` must resolve to a known function, with the right arity and argument types. | `exists(42)` (wrong arg type); see §4 for why wrong-arity/unknown-function calls can't currently arise from real source |

## 3. Symbol Table & Built-Ins

`automac/semantic/symbols.py` defines a `Scope` (name → `Symbol`, with an
optional parent for fallback lookup) and two kinds of symbol:

- `VariableSymbol(name, type)` — a bare name that resolves directly to a
  value, e.g. `free_space : SIZE`.
- `FunctionSymbol(name, param_types, return_type)` — a callable name, e.g.
  `exists(path: PATH) -> BOOL`.

**Design decision — scopes are a chain, even though AutoMac only has one
today.** AutoMac has no user-definable names (no variables, no task-local
bindings), so `build_global_scope()` returns a single scope with no parent,
pre-populated with every built-in. `Scope.resolve()` still walks a
`parent` chain, unused today, so that a future milestone (task-local
variables, say) can push a child scope without changing how name resolution
works anywhere else.

**Design decision — built-ins are two flat lists, not inline `.define()`
calls.** `BUILTIN_VARIABLES` and `BUILTIN_FUNCTIONS` are the single source
of truth: adding a new built-in (a new query, a new callable) is one new
entry in one of those lists — `build_global_scope()` and the analyzer never
need to change.

## 4. The Analyzer

`automac/semantic/analyzer.py`'s `SemanticAnalyzer` walks the tree using
`match`/`case` dispatch on node type (one branch per AST node, mirroring the
parser's one-method-per-grammar-rule style). Two design decisions shape how
it works:

**Type assignment is transient, not stored on the AST.** `_infer_type`
computes a `Type` for every `Expr` bottom-up as part of the walk; it is
returned to the caller, not written back onto the node. Nothing downstream
of this milestone needs to re-ask "what type is this expression" outside of
a fresh analysis pass, so there's no side-table or AST mutation to keep in
sync. If a later phase (IR generation) needs types again, re-running
inference is cheap and keeps the AST itself immutable.

**Errors accumulate; the analyzer never raises.** `analyze()` collects
every `SemanticError` it finds into a list and returns it once the whole
tree has been walked — one invocation surfaces every problem in a script
instead of a fix-one-rerun loop. This is a deliberate contrast with the
lexer and parser, which fail fast: a syntax error leaves no valid tree to
keep walking, so there's nothing to gain from continuing, whereas a type
error in one statement has no bearing on whether the next statement is
well-typed. `tests/test_semantic.py::test_errors_accumulate_across_independent_statements`
verifies a two-error program reports exactly two errors.

**Cascade suppression via `Type.ERROR`.** A sub-expression that already
failed a check (an undefined identifier, an unresolvable call) returns
`Type.ERROR` instead of its "would-be" type. `accepts()` treats `Type.ERROR`
as satisfying every requirement, so one real mistake doesn't also trigger
derived, redundant errors everywhere its result is used — e.g.
`if unknown_var > 5GB:` reports only "undefined name `unknown_var`", not a
second "cannot compare ERROR and SIZE".

**The analyzer resolves calls generically, not hardcoded to `exists`.**
`_infer_call` looks up whatever name it's given in the scope, checks it's a
`FunctionSymbol`, checks arity against `param_types`, then checks each
argument's type — none of that logic mentions `exists` by name. Today the
grammar only ever produces a `CallExpr` node for the `exists` keyword (see
`docs/GRAMMAR.md`), which always resolves successfully to a real,
fixed-arity function — so "call to an undefined function" and "wrong arity"
can't actually happen from valid AutoMac source yet. They're still
implemented and tested (by constructing the AST by hand in
`tests/test_semantic.py`, bypassing the parser) because the milestone calls
for the *rule*, and writing the general check now means the day the grammar
grows a second built-in or user-callable syntax, this code needs no changes.

## 5. CLI

`automac run <script> --check` runs lex → parse → semantic analysis and
prints `OK` (exit 0) if there are no semantic errors, or every located error
(one per line, exit 1) if there are. A `LexerError`/`ParseError` still short
-circuits before semantic analysis ever runs, since there's no valid tree to
check without a successful parse.
