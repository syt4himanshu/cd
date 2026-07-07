"""Intermediate representation (IR) node definitions and pretty-printer.

This is Phase 7's data model: a flat, target-neutral representation that
sits between the type-checked AST (``automac/ast/nodes.py``) and any future
backend (PowerShell, AppleScript, ...). See ``docs/IR.md`` for the full
rationale; this module only holds the dataclasses and the pretty-printer,
mirroring how ``automac/ast/nodes.py`` holds both the AST dataclasses *and*
``pretty_print`` — the transformation logic that builds these nodes from an
AST lives separately in ``automac/ir/lowering.py``, mirroring how
``automac/parser/parser.py`` holds only transformation logic with no
printing.

Naming — ``IRProgram``/``IRTask``, not ``Program``/``Task``. A literal
reading of "flat IR with a program and its tasks" would suggest reusing
those names, but ``automac/ir/lowering.py`` deals with *both* the AST's
``Program``/``Task`` (its input) and these IR containers (its output) in
the same module. ``lowering.py`` sidesteps the clash today by importing the
AST module qualified (``import automac.ast.nodes as ast_nodes``, so AST
nodes are always spelled ``ast_nodes.Program``/``ast_nodes.Task``), but
prefixing the IR containers with ``IR`` means that workaround isn't
load-bearing — a future contributor is free to `from automac.ast.nodes
import Program, Task` unqualified in ``lowering.py`` (or anywhere else that
imports both modules) without a name clash, since the two families are
already textually distinct.

Two node families:

- ``Instr`` — one flat list per task, in the order a backend should emit/
  execute them. Carries source ``line``/``column`` (mirroring
  ``automac.ast.nodes.Node`` exactly, including the ``kw_only`` field
  pattern) because, unlike everything below, an ``Instr`` is a unit a
  future backend's *generated code* can point back to when reporting a
  runtime error (e.g. "line 4: copy failed, source does not exist").
- ``Operand`` — the values instructions read. Operands carry no source
  location at all: every ``Operand`` is only ever reachable by walking an
  ``Instr`` that already carries the relevant location, and AutoMac has no
  need for sub-expression-level runtime error precision (there's nothing a
  backend could point at inside a condition that the enclosing
  instruction's location doesn't already identify well enough). Operand
  variants are frozen dataclasses — mirroring
  ``automac/semantic/symbols.py``'s ``VariableSymbol``/``FunctionSymbol`` —
  since an operand tree is a value, built once by lowering and never
  mutated afterward.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from automac.semantic.types import Type

# -- containers ---------------------------------------------------------------


@dataclass
class IRProgram:
    """The whole lowered program: a flat list of lowered tasks."""

    tasks: list["IRTask"]


@dataclass
class IRTask:
    """One lowered task: a name plus a flat instruction list (no nesting)."""

    name: str
    instructions: list["Instr"]


# -- instructions ---------------------------------------------------------------


@dataclass
class Instr:
    """Base class for every IR instruction: carries source location only."""

    line: int = field(kw_only=True)
    column: int = field(kw_only=True)


@dataclass
class Label(Instr):
    """A jump target, e.g. ``.L0_test``. Emits no runtime effect on its own."""

    name: str


@dataclass
class JumpIfFalse(Instr):
    """Jump to ``target`` (a ``Label.name`` in the same task) if ``cond`` is falsy."""

    cond: "Operand"
    target: str


@dataclass
class Jump(Instr):
    """Unconditional jump to ``target`` (a ``Label.name`` in the same task)."""

    target: str


@dataclass
class Copy(Instr):
    """``copy <src> to <dest>``, lowered."""

    src: "Operand"
    dest: "Operand"


@dataclass
class Move(Instr):
    """``move <src> to <dest>``, lowered."""

    src: "Operand"
    dest: "Operand"


@dataclass
class Open(Instr):
    """``open <target>``, lowered."""

    target: "Operand"


@dataclass
class Notify(Instr):
    """``notify <message>``, lowered."""

    message: "Operand"


# -- operands ---------------------------------------------------------------


class Operand:
    """Marker base class for values an ``Instr`` reads.

    Deliberately not a dataclass and has no fields of its own — it exists
    only so ``isinstance(x, Operand)`` and type hints have something to
    name. Every real operand is one of the frozen dataclasses below.
    """


@dataclass(frozen=True)
class Const(Operand):
    """A literal value. ``value`` is a ``str`` for STRING, ``int``/``float``
    for NUMBER, or an ``int`` (bytes) for SIZE — see ``docs/IR.md``'s
    size-normalization section for why SIZE is always a plain int.
    """

    value: object
    type: Type


@dataclass(frozen=True)
class BuiltinVar(Operand):
    """A reference to a built-in bare name, e.g. ``free_space``."""

    name: str


@dataclass(frozen=True)
class BuiltinCall(Operand):
    """A call to a built-in function, e.g. ``exists("~/Pictures")``."""

    name: str
    args: list[Operand]


@dataclass(frozen=True)
class Compare(Operand):
    """A comparison: ``op`` is one of ``"=="``, ``">"``, ``"<"``."""

    op: str
    left: Operand
    right: Operand


@dataclass(frozen=True)
class BoolOp(Operand):
    """A boolean combinator: ``op`` is ``"and"``, ``"or"``, or ``"not"``.

    ``operands`` is a *list*, not a fixed ``left``/``right`` pair, purely so
    one node shape covers both the binary ``and``/``or`` case (exactly 2
    operands) and the unary ``not`` case (exactly 1 operand) without a
    separate ``NotOp`` type. This is NOT an invitation to flatten
    associative chains: lowering mirrors the AST's binary nesting exactly,
    so ``a and b and c`` lowers to a ``BoolOp`` whose *first* operand is
    itself a ``BoolOp`` (matching the parser's left-associative ``and``/``or``
    chaining) — never a single 3-operand node. See ``docs/IR.md`` for the
    rejected "flatten associative chains" alternative.
    """

    op: str
    operands: list[Operand]


# -- pretty printing ----------------------------------------------------------

#: Const of these types render as a quoted string; everything else renders
#: as a bare `str(value)`.
_QUOTED_TYPES = (Type.STRING, Type.PATH)

#: Reverse of the lexer's escape vocabulary (`automac/lexer/lexer.py`'s
#: `_SIMPLE_ESCAPES`). This pretty-printer is for human debugging only — its
#: output is never re-parsed — so escaping just needs to be readable, not
#: perfectly round-trippable for every possible byte.
_ESCAPES = (
    ("\\", "\\\\"),
    ('"', '\\"'),
    ("\n", "\\n"),
    ("\t", "\\t"),
)


def _quote_string(value: str) -> str:
    escaped = value
    for raw, replacement in _ESCAPES:
        escaped = escaped.replace(raw, replacement)
    return f'"{escaped}"'


def _render_operand(operand: Operand) -> str:
    if isinstance(operand, Const):
        if operand.type in _QUOTED_TYPES:
            return _quote_string(operand.value)
        return str(operand.value)
    if isinstance(operand, BuiltinVar):
        return operand.name
    if isinstance(operand, BuiltinCall):
        args = ", ".join(_render_operand(a) for a in operand.args)
        return f"{operand.name}({args})"
    if isinstance(operand, Compare):
        return f"{_render_operand(operand.left)} {operand.op} {_render_operand(operand.right)}"
    if isinstance(operand, BoolOp):
        if operand.op == "not":
            (sole,) = operand.operands
            return f"not {_render_operand(sole)}"
        joiner = f" {operand.op} "
        return joiner.join(_render_operand(o) for o in operand.operands)
    raise AssertionError(f"unhandled operand node: {type(operand).__name__}")


def _render_instr(instr: Instr) -> str:
    if isinstance(instr, Label):
        return f"  {instr.name}:"
    if isinstance(instr, JumpIfFalse):
        return f"    JUMP_IF_FALSE ({_render_operand(instr.cond)}) -> {instr.target}"
    if isinstance(instr, Jump):
        return f"    JUMP -> {instr.target}"
    if isinstance(instr, Copy):
        return f"    COPY {_render_operand(instr.src)} -> {_render_operand(instr.dest)}"
    if isinstance(instr, Move):
        return f"    MOVE {_render_operand(instr.src)} -> {_render_operand(instr.dest)}"
    if isinstance(instr, Open):
        return f"    OPEN {_render_operand(instr.target)}"
    if isinstance(instr, Notify):
        return f"    NOTIFY {_render_operand(instr.message)}"
    raise AssertionError(f"unhandled instruction node: {type(instr).__name__}")


def _render_task(task: IRTask) -> str:
    lines = [f'task "{task.name}":']
    lines.extend(_render_instr(instr) for instr in task.instructions)
    return "\n".join(lines)


def pretty_print(program: IRProgram) -> str:
    """Render an ``IRProgram`` as human-readable, label-and-instruction text.

    Used by ``automac run <script> --ir``. This output is for debugging
    only — it is never re-parsed — so e.g. ``JUMP_IF_FALSE``'s single pair
    of parens wraps the *whole* condition while nested ``Compare``/``BoolOp``
    operands render without their own parens; the result can be ambiguous
    for a sufficiently complex condition, and that's an accepted tradeoff
    for readability, not a bug.
    """
    return "\n\n".join(_render_task(task) for task in program.tasks)
