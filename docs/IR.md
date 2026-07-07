# AutoMac Intermediate Representation

This document describes Phase 7 of the compiler: a flat, target-neutral
**intermediate representation** (IR) that sits between the type-checked AST
(`docs/AST.md`) and any future code generator. The implementation lives in
`automac/ir/` (`ir_nodes.py` for the data model and pretty-printer,
`lowering.py` for the AST->IR transformation).

## 1. Why an IR exists at all

AutoMac has exactly **one** front end (lexer -> parser -> semantic
analysis) and a locked decision to support **two** backends to start:
PowerShell (primary target, Windows) and AppleScript (macOS), with more
targets implied later as the project grows. That's the concrete shape of
this project's "N frontends x M backends" problem: 1 frontend, 2 backends,
today.

Without an IR, each backend's code generator would have to walk the full
AST directly — which means each one has to understand automac's entire
node hierarchy (`Program`, `Task`, `IfStmt`, `CopyStmt`, `BinaryExpr`,
`UnaryExpr`, `CallExpr`, `Identifier`, `Literal`, ...) and its entire type
system (`Type.STRING`/`NUMBER`/`SIZE`/`BOOL`/`PATH`, the `accepts()` rules).
With 1 frontend and 2 backends that's already two full copies of "how do I
walk an AutoMac AST" logic, each independently keeping up with every future
grammar change (a new statement kind, a new operator, a new literal type)
in lockstep. Add a third backend later (say, a Bash target) and that
backend's author has to learn the whole AST from scratch too — the cost of
one frontend change now multiplies by however many backends exist.

A flat, minimal IR breaks that coupling. The frontend (via `lowering.py`)
targets the IR exactly **once**. Each backend only ever needs to understand
the roughly dozen small instruction/operand shapes defined in
`ir_nodes.py` — not the AST, not the type system, not the grammar. Adding
backend N+1 touches neither the frontend nor any existing backend's code:
it's a brand new module that walks `IRProgram`/`IRTask` and knows nothing
about `automac.ast` at all. This is the classic "N+M instead of N x M"
argument for an IR, made concrete with AutoMac's own numbers: today it's
1 frontend + 2 backends = 3 modules that need to understand *something*
about the language, instead of 1 frontend x 2 backends = 2 modules that
each need to understand the *entire* language.

## 2. The IR data model

### Containers

```
IRProgram(tasks: list[IRTask])
IRTask(name: str, instructions: list[Instr])
```

Both are pure containers with **no source location fields** — unlike every
other node in this compiler (`automac.ast.nodes.Node` carries `line`/
`column`, and so does `Instr`, below). There's nothing to point at: an
`IRProgram`/`IRTask` doesn't correspond to a single token the way a `Task`
node does; it's just "the lowered form of the whole file" / "the lowered
form of one task's body." Location tracking starts at the instruction
level, where it's actually useful.

**Naming.** These are named `IRProgram`/`IRTask`, not `Program`/`Task`,
because `automac/ir/lowering.py` deals with *both* the AST's `Program`/
`Task` (its input) and these IR containers (its output) in the same module.
`lowering.py` currently sidesteps the clash by importing the AST module
qualified (`import automac.ast.nodes as ast_nodes`), so the bare names never
actually collide today — but prefixing the IR containers with `IR` means
that qualified-import style isn't load-bearing: anyone importing both
modules elsewhere is still free to `from automac.ast.nodes import Program,
Task` unqualified without a clash. Every other IR node name (`Label`,
`Copy`, `Move`, ...) doesn't collide with anything in `automac.ast.nodes`
either way, so only the two container types needed the `IR` prefix.

### The `Instr` hierarchy (carries location)

```
Instr                                    # base: line, column (kw_only, like Node)
├── Label(name: str)
├── JumpIfFalse(cond: Operand, target: str)
├── Jump(target: str)
├── Copy(src: Operand, dest: Operand)
├── Move(src: Operand, dest: Operand)
├── Open(target: Operand)
└── Notify(message: Operand)
```

Every `Instr` carries `line`/`column`, mirroring `automac.ast.nodes.Node`
exactly (including the `kw_only` `field()` pattern). Unlike containers,
instructions *do* need location: once a future backend generates real
PowerShell/AppleScript from these and runs it, a runtime failure (a `copy`
whose source doesn't exist, say) needs to be traceable back to a specific
line in the original `.amac` file — an `Instr` is the natural unit to
attach that to, since it's the thing that becomes one (or a few) lines of
generated target code.

### The `Operand` hierarchy (no location)

```
Operand                                  # marker base class, no fields
├── Const(value: object, type: Type)
├── BuiltinVar(name: str)
├── BuiltinCall(name: str, args: list[Operand])
├── Compare(op: str, left: Operand, right: Operand)
└── BoolOp(op: str, operands: list[Operand])
```

`Operand` itself is a plain marker class — no dataclass, no fields — and
every real variant is a **frozen** dataclass, mirroring
`automac/semantic/symbols.py`'s `VariableSymbol`/`FunctionSymbol`: an
operand tree is a value, built once during lowering and never mutated
afterward, so there's no reason to allow mutation.

`Const.type` reuses `automac.semantic.types.Type` rather than inventing a
second, parallel type enum for the IR — one type system for the whole
compiler is simpler to keep consistent than two that have to agree.

**Operands carry no source location**, unlike `Instr`. Every `Operand` is
always reached by walking an `Instr` that already carries the relevant
location (e.g. a `JumpIfFalse`'s `cond` tree is only ever inspected in the
context of that one `JumpIfFalse`), and this DSL has no need for
sub-expression-level runtime error precision — there's no scenario where a
backend needs to say "the *left* half of this condition, specifically,
failed" as opposed to "this `if` failed."

**Why `BoolOp.operands` is a list, not a fixed `left`/`right` pair.** One
node shape needs to cover both the binary `and`/`or` case (exactly 2
operands) and the unary `not` case (exactly 1 operand). A list does that
without a separate `NotOp` type. This is a data-model economy decision,
**not** an invitation to flatten associative chains — see the design
decision below for why lowering deliberately does not do that.

## 3. Lowering rules

`Lowerer` (`automac/ir/lowering.py`) walks a type-checked `Program` and
produces an `IRProgram`, one `IRTask` per AST `Task`.

### Actions

| AST node | Lowers to |
|---|---|
| `CopyStmt(src, dest)` | `Copy(src=lower(src), dest=lower(dest))` |
| `MoveStmt(src, dest)` | `Move(src=lower(src), dest=lower(dest))` |
| `OpenStmt(target)` | `Open(target=lower(target))` |
| `NotifyStmt(message)` | `Notify(message=lower(message))` |

Each keeps the statement's own `line`/`column` on the resulting `Instr`.

### Expressions

| AST node | Lowers to |
|---|---|
| `Literal(value, kind="string"\|"number")` | `Const(value, Type.STRING\|NUMBER)` — value unchanged |
| `Literal(value, kind="size")` | `Const(int(round(value)), Type.SIZE)` — see §4 |
| `Identifier(name)` | `BuiltinVar(name)` |
| `CallExpr(name, args)` | `BuiltinCall(name, [lower(a) for a in args])` |
| `UnaryExpr(op="not", operand)` | `BoolOp(op="not", operands=[lower(operand)])` |
| `BinaryExpr(op in {"and","or"}, left, right)` | `BoolOp(op, [lower(left), lower(right)])` |
| `BinaryExpr(op in {"==",">","<"}, left, right)` | `Compare(op, lower(left), lower(right))` |

Expressions carry no location in the IR (see §2), so nothing from
`expr.line`/`expr.column` survives lowering.

### `if`/`else` linearization

An `IfStmt` lowers to a flat run of `Label`/`JumpIfFalse`/`Jump`
instructions — no nested `Instr` type exists; nesting in the source becomes
sequencing in the IR. Each `if` is assigned a number `n` (per task,
starting at 0, incrementing per `if` encountered) used to build three label
names: `.L{n}_test`, `.L{n}_else` (only if there's an `else`), `.L{n}_end`.

Given `if <cond>: <then_body> else: <else_body>`:

```
.L{n}_test:
    JUMP_IF_FALSE <cond> -> .L{n}_else
    <then_body, lowered>
    JUMP -> .L{n}_end
.L{n}_else:
    <else_body, lowered>
.L{n}_end:
```

Given `if <cond>: <then_body>` (no `else`) — note there is **no** `.L{n}_else`
label and **no** trailing `Jump` at all, since there's nothing to jump over:

```
.L{n}_test:
    JUMP_IF_FALSE <cond> -> .L{n}_end
    <then_body, lowered>
.L{n}_end:
```

**Numbering is pre-order.** An `if`'s number `n` is allocated *before*
recursing into its `then_body`/`else_body`, so a nested `if` inside
`then_body` consumes the next number(s) before the outer `if`'s `else_body`
is even visited, and a nested `if` inside `else_body` consumes numbers
after every nested `if` in `then_body` (since `then_body` is always lowered
first). The label counter also **resets to 0 at the start of every task** —
labels are only ever referenced by `Jump`/`JumpIfFalse` instructions within
the same task's instruction list, so there is no need for numbers to be
globally unique across the whole program.

**Worked example.** Source:

```
task "t":
    if exists("~/a"):
        if exists("~/b"):
            notify "inner-then"
        else:
            notify "inner-else"
    else:
        notify "outer-else"
    if exists("~/c"):
        notify "second-if"
```

The first top-level `if` is `if#0`. Its nested `if` (inside its
`then_body`) is `if#1`, allocated before the second top-level `if` because
`then_body` is lowered before the outer `if`'s trailing `Jump`/else/end are
emitted. The second top-level `if` (no `else`) is `if#2` — `.L2_test`/
`.L2_end` only, no `.L2_else`. Full instruction sequence, in order (flat —
indentation here is only for readability):

```
Label(".L0_test")
JumpIfFalse(exists("~/a"), ".L0_else")
  Label(".L1_test")
  JumpIfFalse(exists("~/b"), ".L1_else")
    Notify("inner-then")
  Jump(".L1_end")
  Label(".L1_else")
  Notify("inner-else")
  Label(".L1_end")
Jump(".L0_end")
Label(".L0_else")
Notify("outer-else")
Label(".L0_end")
Label(".L2_test")
JumpIfFalse(exists("~/c"), ".L2_end")
Notify("second-if")
Label(".L2_end")
```

17 instructions total. This exact sequence is pinned down by
`tests/test_ir.py::test_nested_if_label_numbering_is_preorder`.

## 4. Size normalization: bytes are the canonical unit

The lexer (`automac/lexer/lexer.py`) already converts a `SIZE` literal like
`5GB` into a byte count using `KB=1024, MB=1024**2, GB=1024**3,
TB=1024**4` — but it stores that byte count as a Python `float` (e.g.
`5368709120.0`), since that's simplest for the lexer to compute inline.

Lowering is where the IR **commits** to the canonical representation: every
`Const` of type `SIZE` holds a plain, non-negative `int` number of bytes —
`int(round(lit.value))`. The `round()` exists only to discard a
theoretical sub-byte fraction (meaningless for a disk size; it should never
actually be non-integral given the multipliers involved, but rounding
before truncating is cheap insurance against float imprecision). After
this milestone, lowering — not the lexer — is the authoritative place a
future backend can rely on "every `SIZE` `Const.value` is always a plain
`int` number of bytes," without knowing anything about `GB`/`MB`/`KB`/`TB`
spellings or the float-vs-int distinction the lexer happens to use
internally.

**`NUMBER` literals are explicitly not touched.** `_normalize_literal`
passes a `Literal(kind="number")`'s value through completely unchanged
(whatever `int`/`float` the AST already held). Only `SIZE` values are
normalized, because only `SIZE` values are actually units-with-multipliers
in the first place — a `NUMBER` is just a number.

## 5. Design decisions and rejected alternatives

### (a) Structured `Operand` trees instead of three-address form

A "three-address code" IR would introduce named temporaries for every
sub-expression, e.g. for `exists("~/Pictures") and free_space > 5GB`:

```
t0 = free_space > 5368709120
t1 = exists("~/Pictures")
t2 = t1 and t0
JUMP_IF_FALSE t2 -> .L0_else
```

This was **rejected for now**. AutoMac is a small DSL, and every target
language currently planned (PowerShell, AppleScript) can express a compound
boolean condition directly inline in its own `if` statement — there is
nothing a backend gains today by being handed `t2` instead of the
`BoolOp`/`Compare` tree it represents; it would just have to immediately
re-flatten it back into an inline expression to emit idiomatic target code.
Three-address form starts to earn its cost the moment a backend needs
**common-subexpression elimination** (reusing `t0` if the same
sub-expression appears twice) or targets a language that genuinely *cannot*
express a compound condition inline and needs every intermediate step
named. Neither is true yet, so structured operand trees — which are
simpler to build, simpler to pretty-print, and simpler for a backend to
read directly into an inline target expression — are the right choice for
this milestone. If a future backend needs three-address form, that's a
lowering-time (or a later IR-to-IR) transformation to add then, not a
reason to complicate this pass now.

### (b) `BoolOp.operands` is a list, but chains are never flattened

As noted in §2, `BoolOp` uses a list of operands so one node type covers
both `and`/`or` (2 operands) and `not` (1 operand). This does **not** mean
lowering flattens chains of the same operator: `a and b and c` in the AST
is a `BinaryExpr(op="and", left=BinaryExpr(op="and", left=a, right=b),
right=c)` (see `docs/GRAMMAR.md`'s left-associative `and_expr` rule), and
it lowers to a `BoolOp` whose `operands[0]` is itself a `BoolOp` — never a
single `BoolOp(op="and", operands=[a, b, c])`. Flattening same-operator
chains into one n-ary node is a legitimate *future* IR-level
canonicalization/optimization (it would make some backend code simpler and
enable easier reasoning about chains), but it is explicitly **out of
scope** here: this milestone's job is a faithful, mechanical, 1:1 AST->IR
lowering, not IR-level rewriting. A future contributor should not assume
`BoolOp` chains are ever flattened by this pass.

## 6. The lowering contract

`Lowerer`/`lower_program` assume their input `Program` has **already**
passed semantic analysis (`automac.semantic.analyze_program`) and is
well-typed and fully name-resolved. Lowering does not re-check types (it
never calls `accepts()`) and does not re-resolve names against a symbol
table (it never imports `Scope`, `build_global_scope`, or the `BUILTIN_*`
registries) — it simply trusts that every `Identifier` names a real
built-in, every `CallExpr` has the right arity/argument types, every `if`
condition is `BOOL`, and so on, because a `SemanticAnalyzer` pass already
verified all of that upstream.

If handed an AST that would actually have failed semantic analysis (e.g.
built by hand, bypassing the front end, the way a couple of
`tests/test_semantic.py` cases do to reach otherwise-unreachable branches),
behavior is **unspecified** — most likely an `AssertionError` from an
unhandled `match`/`case` branch, or IR that doesn't mean anything, not a
graceful diagnostic. This is a deliberate, accepted contract for an
internal compiler pass consuming its own pipeline's guaranteed-valid
output: it is exactly analogous to how the parser (`automac/parser/`)
trusts lexer invariants — e.g. that every `INDENT` has a matching
`DEDENT` — without re-verifying them itself. Each phase trusts the phase
immediately before it to have already enforced its own contract; that's
what makes the pipeline linear instead of every phase re-validating
everything from scratch.
