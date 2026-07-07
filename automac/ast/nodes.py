"""Abstract Syntax Tree node definitions — the parser's output type.

Every node carries its source ``line``/``column`` (the position of the
token that started it) so later phases (semantic analysis, codegen) can
report errors against the original source, not just the token stream.

The hierarchy has three roots:

- ``Node``  — base class; only carries source location.
- ``Stmt``  — statements: things a task body is a *list* of.
- ``Expr``  — expressions: things that produce a value (booleans, strings,
  numbers, sizes, calls).

See ``docs/AST.md`` for a worked example tree.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field


@dataclass
class Node:
    """Base class for every AST node: just a source location."""

    line: int = field(kw_only=True)
    column: int = field(kw_only=True)


@dataclass
class Expr(Node):
    """Base class for nodes that evaluate to a value."""


@dataclass
class Stmt(Node):
    """Base class for nodes that appear in a statement list (a task/if body)."""


@dataclass
class Program(Node):
    """The root node: an AutoMac source file is a sequence of tasks."""

    tasks: list["Task"]


@dataclass
class Task(Node):
    """``task "<name>": <body>``"""

    name: str
    body: list[Stmt]


@dataclass
class IfStmt(Stmt):
    """``if <condition>: <then_body> [else: <else_body>]``"""

    condition: Expr
    then_body: list[Stmt]
    else_body: list[Stmt] | None


@dataclass
class CopyStmt(Stmt):
    """``copy <src> to <dest>``"""

    src: Expr
    dest: Expr


@dataclass
class MoveStmt(Stmt):
    """``move <src> to <dest>``"""

    src: Expr
    dest: Expr


@dataclass
class OpenStmt(Stmt):
    """``open <target>``"""

    target: Expr


@dataclass
class NotifyStmt(Stmt):
    """``notify <message>``"""

    message: Expr


@dataclass
class BinaryExpr(Expr):
    """A two-operand operator: ``and`` / ``or`` / ``>`` / ``<`` / ``==``."""

    op: str
    left: Expr
    right: Expr


@dataclass
class UnaryExpr(Expr):
    """A one-operand operator: ``not <operand>``."""

    op: str
    operand: Expr


@dataclass
class CallExpr(Expr):
    """A built-in query call, e.g. ``exists("~/Pictures")``."""

    name: str
    args: list[Expr]


@dataclass
class Identifier(Expr):
    """A bare name reference, e.g. the built-in ``free_space``."""

    name: str


@dataclass
class Literal(Expr):
    """A literal value. ``kind`` is one of ``"string"``, ``"number"``, ``"size"``."""

    value: object
    kind: str


# -- pretty printing ----------------------------------------------------------


def pretty_print(node: Node) -> str:
    """Render an AST as an indented, human-readable tree (for --ast/--verbose)."""
    lines: list[str] = []
    _render(node, 0, lines)
    return "\n".join(lines)


def _render(value: object, depth: int, lines: list[str]) -> None:
    indent = "  " * depth

    if isinstance(value, list):
        if not value:
            lines.append(f"{indent}[]")
            return
        for item in value:
            _render(item, depth, lines)
        return

    if not isinstance(value, Node):
        lines.append(f"{indent}{value!r}")
        return

    scalar_parts: list[str] = []
    child_fields: list[tuple[str, object]] = []
    for f in dataclasses.fields(value):
        if f.name in ("line", "column"):
            continue
        field_value = getattr(value, f.name)
        if isinstance(field_value, Node) or (
            isinstance(field_value, list)
            and any(isinstance(item, Node) for item in field_value)
        ):
            child_fields.append((f.name, field_value))
        else:
            scalar_parts.append(f"{f.name}={field_value!r}")

    header = f"{indent}{type(value).__name__} @{value.line}:{value.column}"
    if scalar_parts:
        header += " (" + ", ".join(scalar_parts) + ")"
    lines.append(header)

    for name, field_value in child_fields:
        lines.append(f"{indent}  {name}:")
        _render(field_value, depth + 2, lines)
