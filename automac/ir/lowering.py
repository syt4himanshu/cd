"""AST -> IR lowering — Phase 7 of the compiler pipeline.

Walks a type-checked ``Program`` AST (``automac/ast/nodes.py``) and produces
an ``IRProgram`` (``automac/ir/ir_nodes.py``): a flat, target-neutral
instruction list per task with ``if``/``else`` linearized into labels and
jumps. See ``docs/IR.md`` for the full rationale and the worked nested-if
example this module is built to reproduce exactly.

Contract: this module assumes its input AST has *already* passed semantic
analysis and is well-typed and fully name-resolved. It does **not** re-check
types and does **not** re-resolve names against the symbol table — it does
not import ``SemanticAnalyzer``, ``Scope``, or the ``BUILTIN_*`` registries
at all. If handed an AST that would have failed semantic analysis, behavior
is unspecified (most likely an ``AssertionError`` or nonsensical IR, not a
graceful diagnostic). This is a deliberate, accepted contract for an
internal compiler pass consuming its own pipeline's guaranteed-valid
output — exactly analogous to how the parser trusts lexer invariants (e.g.
every ``INDENT`` has a matching ``DEDENT``) without re-verifying them.
"""

from __future__ import annotations

import automac.ast.nodes as ast_nodes
from automac.ir.ir_nodes import (
    BoolOp,
    BuiltinCall,
    BuiltinVar,
    Compare,
    Const,
    Copy,
    IRProgram,
    IRTask,
    Instr,
    Jump,
    JumpIfFalse,
    Label,
    Move,
    Notify,
    Open,
    Operand,
)
from automac.semantic.types import Type

#: Maps `Literal.kind` -> `Type`. A small, intentional duplicate of
#: `automac.semantic.analyzer._LITERAL_KIND_TYPES` — that name is private
#: (underscore-prefixed) to its module, and importing a private name across
#: module boundaries couples this pass to the analyzer's internals for the
#: sake of three dict entries. Re-declaring it here is cheaper and safer.
_LITERAL_KIND_TYPES = {
    "string": Type.STRING,
    "number": Type.NUMBER,
    "size": Type.SIZE,
}

_BOOLEAN_OPS = ("and", "or")
_COMPARISON_OPS = ("==", ">", "<")


class Lowerer:
    """Lowers a type-checked ``Program`` AST into an ``IRProgram``."""

    def lower(self, program: ast_nodes.Program) -> IRProgram:
        return IRProgram(tasks=[self._lower_task(t) for t in program.tasks])

    def _lower_task(self, task: ast_nodes.Task) -> IRTask:
        self._next_label = 0  # reset per task: label numbering is per-task
        return IRTask(name=task.name, instructions=self._lower_stmts(task.body))

    # -- statements -------------------------------------------------------------

    def _lower_stmts(self, stmts: list[ast_nodes.Stmt]) -> list[Instr]:
        result: list[Instr] = []
        for stmt in stmts:
            result.extend(self._lower_stmt(stmt))
        return result

    def _lower_stmt(self, stmt: ast_nodes.Stmt) -> list[Instr]:
        match stmt:
            case ast_nodes.IfStmt():
                return self._lower_if(stmt)
            case ast_nodes.CopyStmt():
                return [
                    Copy(
                        src=self._lower_expr(stmt.src),
                        dest=self._lower_expr(stmt.dest),
                        line=stmt.line,
                        column=stmt.column,
                    )
                ]
            case ast_nodes.MoveStmt():
                return [
                    Move(
                        src=self._lower_expr(stmt.src),
                        dest=self._lower_expr(stmt.dest),
                        line=stmt.line,
                        column=stmt.column,
                    )
                ]
            case ast_nodes.OpenStmt():
                return [
                    Open(
                        target=self._lower_expr(stmt.target),
                        line=stmt.line,
                        column=stmt.column,
                    )
                ]
            case ast_nodes.NotifyStmt():
                return [
                    Notify(
                        message=self._lower_expr(stmt.message),
                        line=stmt.line,
                        column=stmt.column,
                    )
                ]
        raise AssertionError(f"unhandled statement node: {type(stmt).__name__}")

    def _allocate_label(self) -> int:
        n = self._next_label
        self._next_label += 1
        return n

    def _lower_if(self, stmt: ast_nodes.IfStmt) -> list[Instr]:
        # Allocate this if's number *before* recursing into its bodies, so
        # nested ifs inside then_body/else_body consume the next numbers in
        # program order (pre-order). See docs/IR.md for the worked example.
        n = self._allocate_label()
        test_label = f".L{n}_test"
        end_label = f".L{n}_end"

        cond = self._lower_expr(stmt.condition)
        then_instrs = self._lower_stmts(stmt.then_body)

        result: list[Instr] = [Label(test_label, line=stmt.line, column=stmt.column)]

        if stmt.else_body is None:
            result.append(
                JumpIfFalse(cond=cond, target=end_label, line=stmt.line, column=stmt.column)
            )
            result.extend(then_instrs)
            result.append(Label(end_label, line=stmt.line, column=stmt.column))
            return result

        else_label = f".L{n}_else"
        else_instrs = self._lower_stmts(stmt.else_body)

        result.append(
            JumpIfFalse(cond=cond, target=else_label, line=stmt.line, column=stmt.column)
        )
        result.extend(then_instrs)
        result.append(Jump(target=end_label, line=stmt.line, column=stmt.column))
        result.append(Label(else_label, line=stmt.line, column=stmt.column))
        result.extend(else_instrs)
        result.append(Label(end_label, line=stmt.line, column=stmt.column))
        return result

    # -- expressions --------------------------------------------------------------

    def _lower_expr(self, expr: ast_nodes.Expr) -> Operand:
        match expr:
            case ast_nodes.Literal():
                return Const(
                    value=self._normalize_literal(expr),
                    type=_LITERAL_KIND_TYPES[expr.kind],
                )
            case ast_nodes.Identifier():
                return BuiltinVar(name=expr.name)
            case ast_nodes.CallExpr():
                return BuiltinCall(
                    name=expr.name, args=[self._lower_expr(a) for a in expr.args]
                )
            case ast_nodes.UnaryExpr():
                return BoolOp(op=expr.op, operands=[self._lower_expr(expr.operand)])
            case ast_nodes.BinaryExpr() if expr.op in _BOOLEAN_OPS:
                return BoolOp(
                    op=expr.op,
                    operands=[self._lower_expr(expr.left), self._lower_expr(expr.right)],
                )
            case ast_nodes.BinaryExpr() if expr.op in _COMPARISON_OPS:
                return Compare(
                    op=expr.op,
                    left=self._lower_expr(expr.left),
                    right=self._lower_expr(expr.right),
                )
        raise AssertionError(f"unhandled expression node: {type(expr).__name__}")

    def _normalize_literal(self, lit: ast_nodes.Literal) -> object:
        if lit.kind == "size":
            # The lexer already computed a byte count as a float (KB=1024,
            # MB=1024**2, GB=1024**3, TB=1024**4). This is where the IR
            # commits to the canonical representation: a plain int number
            # of bytes, rounding away any theoretical sub-byte fraction
            # (meaningless for a disk size). See docs/IR.md.
            return int(round(lit.value))
        return lit.value  # STRING and NUMBER pass through unchanged


def lower_program(program: ast_nodes.Program) -> IRProgram:
    """Convenience wrapper mirroring `parse_tokens()`/`analyze_program()`."""
    return Lowerer().lower(program)
