"""The AutoMac semantic analyzer — Phase 5 of the compiler pipeline.

Walks a parsed ``Program`` AST and enforces every rule that "parses fine
but doesn't mean anything": comparing incompatible types, using a non-BOOL
value where a condition is required, passing a NUMBER where an action needs
a path, referencing a name that was never defined, and so on. See
``docs/SEMANTICS.md`` for the full rule list and rationale.

Type assignment: the analyzer infers a `Type` (see `automac/semantic/types.py`)
for every `Expr` node bottom-up as it walks the tree, via `_infer_type`. That
type is *not* stored back onto the node — it's a transient result threaded
through the recursive walk, not a permanent annotation. Nothing downstream
of this milestone needs to re-ask "what type is this expression" outside of
a fresh analysis pass, so there is no side-table or mutation of the AST to
maintain; if a later phase (IR generation) needs types again, re-running
inference is cheap and keeps the AST itself immutable.

Error accumulation: `analyze()` never raises. It collects every
`SemanticError` it finds into a list and returns it once the whole tree has
been walked, so one invocation surfaces every problem in a script instead
of a fix-one-rerun loop. This is a deliberate contrast with the lexer and
parser, which fail fast (raise on the first problem) — a syntax error
leaves no valid tree to keep walking, so there is nothing to gain from
continuing, whereas a type error in one statement has no bearing on whether
the next statement is well-typed. To avoid cascades (one real mistake
producing a wall of derived errors), a sub-expression that already failed
propagates `Type.ERROR` upward instead of its "would-be" type, and every
check treats `Type.ERROR` as automatically satisfying any requirement.
"""

from __future__ import annotations

from automac.ast.nodes import (
    BinaryExpr,
    CallExpr,
    CopyStmt,
    Expr,
    Identifier,
    IfStmt,
    Literal,
    MoveStmt,
    Node,
    NotifyStmt,
    OpenStmt,
    Program,
    Stmt,
    UnaryExpr,
)
from automac.errors import SemanticError
from automac.semantic.symbols import FunctionSymbol, Scope, build_global_scope
from automac.semantic.types import ORDERABLE_TYPES, Type, accepts

_LITERAL_KIND_TYPES = {
    "string": Type.STRING,
    "number": Type.NUMBER,
    "size": Type.SIZE,
}

_BOOLEAN_OPS = ("and", "or")
_COMPARISON_OPS = ("==", ">", "<")


class SemanticAnalyzer:
    """Type-checks and name-resolves a `Program` AST, accumulating errors."""

    def __init__(self, scope: Scope | None = None) -> None:
        self._scope = scope if scope is not None else build_global_scope()
        self._errors: list[SemanticError] = []

    def analyze(self, program: Program) -> list[SemanticError]:
        for task in program.tasks:
            self._visit_stmts(task.body)
        return self._errors

    # -- statements -------------------------------------------------------------

    def _visit_stmts(self, stmts: list[Stmt]) -> None:
        for stmt in stmts:
            self._visit_stmt(stmt)

    def _visit_stmt(self, stmt: Stmt) -> None:
        match stmt:
            case IfStmt():
                self._visit_if(stmt)
            case CopyStmt() | MoveStmt():
                self._visit_copy_or_move(stmt)
            case OpenStmt():
                self._visit_open(stmt)
            case NotifyStmt():
                self._visit_notify(stmt)
            case _:
                raise AssertionError(f"unhandled statement node: {type(stmt).__name__}")

    def _visit_if(self, stmt: IfStmt) -> None:
        condition_type = self._infer_type(stmt.condition)
        if not accepts(Type.BOOL, condition_type):
            self._error(
                stmt.condition,
                f"if condition must be a boolean expression, got {condition_type.name}",
            )
        self._visit_stmts(stmt.then_body)
        if stmt.else_body is not None:
            self._visit_stmts(stmt.else_body)

    def _visit_copy_or_move(self, stmt: CopyStmt | MoveStmt) -> None:
        verb = "copy" if isinstance(stmt, CopyStmt) else "move"
        src_type = self._infer_type(stmt.src)
        if not accepts(Type.PATH, src_type):
            self._error(
                stmt.src, f"{verb}'s source must be a path (a string), got {src_type.name}"
            )
        dest_type = self._infer_type(stmt.dest)
        if not accepts(Type.PATH, dest_type):
            self._error(
                stmt.dest,
                f"{verb}'s destination must be a path (a string), got {dest_type.name}",
            )

    def _visit_open(self, stmt: OpenStmt) -> None:
        target_type = self._infer_type(stmt.target)
        if not accepts(Type.PATH, target_type):
            self._error(
                stmt.target, f"open's target must be a path (a string), got {target_type.name}"
            )

    def _visit_notify(self, stmt: NotifyStmt) -> None:
        message_type = self._infer_type(stmt.message)
        if not accepts(Type.STRING, message_type):
            self._error(
                stmt.message, f"notify's message must be a string, got {message_type.name}"
            )

    # -- expressions --------------------------------------------------------------

    def _infer_type(self, expr: Expr) -> Type:
        match expr:
            case Literal():
                return _LITERAL_KIND_TYPES[expr.kind]
            case Identifier():
                return self._infer_identifier(expr)
            case CallExpr():
                return self._infer_call(expr)
            case UnaryExpr():
                return self._infer_unary(expr)
            case BinaryExpr():
                return self._infer_binary(expr)
        raise AssertionError(f"unhandled expression node: {type(expr).__name__}")

    def _infer_identifier(self, node: Identifier) -> Type:
        symbol = self._scope.resolve(node.name)
        if symbol is None:
            self._error(node, f"undefined name {node.name!r}")
            return Type.ERROR
        if isinstance(symbol, FunctionSymbol):
            self._error(
                node, f"{node.name!r} is a function and must be called, e.g. {node.name}(...)"
            )
            return Type.ERROR
        return symbol.type

    def _infer_call(self, node: CallExpr) -> Type:
        symbol = self._scope.resolve(node.name)

        if symbol is None:
            self._error(node, f"call to undefined function {node.name!r}")
            for arg in node.args:
                self._infer_type(arg)  # still walk args to surface independent errors
            return Type.ERROR

        if not isinstance(symbol, FunctionSymbol):
            self._error(node, f"{node.name!r} is not a function")
            for arg in node.args:
                self._infer_type(arg)
            return Type.ERROR

        if len(node.args) != len(symbol.param_types):
            self._error(
                node,
                f"{node.name}() expects {len(symbol.param_types)} argument(s), "
                f"got {len(node.args)}",
            )
            for arg in node.args:
                self._infer_type(arg)  # still walk args to surface independent errors
            # Wrong arity means the call itself is unreliable -- return
            # ERROR (not symbol.return_type) so this doesn't also trigger a
            # second, derived error everywhere the call's result is used.
            return Type.ERROR

        for arg, expected in zip(node.args, symbol.param_types):
            actual = self._infer_type(arg)
            if not accepts(expected, actual):
                self._error(
                    arg, f"{node.name}() expects {expected.name} for this argument, got {actual.name}"
                )
        return symbol.return_type

    def _infer_unary(self, node: UnaryExpr) -> Type:
        operand_type = self._infer_type(node.operand)
        if not accepts(Type.BOOL, operand_type):
            self._error(
                node.operand, f"'not' requires a boolean operand, got {operand_type.name}"
            )
        return Type.BOOL

    def _infer_binary(self, node: BinaryExpr) -> Type:
        left_type = self._infer_type(node.left)
        right_type = self._infer_type(node.right)

        if node.op in _BOOLEAN_OPS:
            if not accepts(Type.BOOL, left_type):
                self._error(
                    node.left, f"'{node.op}' requires a boolean operand, got {left_type.name}"
                )
            if not accepts(Type.BOOL, right_type):
                self._error(
                    node.right, f"'{node.op}' requires a boolean operand, got {right_type.name}"
                )
            return Type.BOOL

        assert node.op in _COMPARISON_OPS
        if left_type is Type.ERROR or right_type is Type.ERROR:
            return Type.BOOL  # already reported at the source of the ERROR; don't cascade

        if left_type != right_type:
            self._error(
                node, f"cannot compare {left_type.name} and {right_type.name} with '{node.op}'"
            )
        elif node.op in (">", "<") and left_type not in ORDERABLE_TYPES:
            self._error(
                node,
                f"'{node.op}' requires numeric operands (NUMBER or SIZE), got {left_type.name}",
            )
        return Type.BOOL

    # -- error collection -----------------------------------------------------------

    def _error(self, node: Node, message: str) -> None:
        self._errors.append(SemanticError(message, node.line, node.column))


def analyze_program(program: Program, scope: Scope | None = None) -> list[SemanticError]:
    """Convenience wrapper: run a fresh `SemanticAnalyzer` over an AST in one call."""
    return SemanticAnalyzer(scope).analyze(program)


def check_source(source: str) -> list[SemanticError]:
    """Convenience wrapper: lex, parse, and semantically analyze a source string.

    Lexer/parser errors still raise immediately (there's no tree to analyze
    without a successful parse) — only semantic errors are accumulated and
    returned.
    """
    from automac.parser import parse_source

    return analyze_program(parse_source(source))
