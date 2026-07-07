"""Intermediate representation phase of the AutoMac compiler.

Exposes the IR data model (`IRProgram`, `IRTask`, the `Instr` hierarchy, the
`Operand` hierarchy, and `pretty_print`) and the AST->IR lowering pass
(`Lowerer`, `lower_program`) that together turn a type-checked AST into a
flat, target-neutral instruction list ready for a future backend (see
`docs/IR.md`).
"""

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
    pretty_print,
)
from automac.ir.lowering import Lowerer, lower_program

__all__ = [
    "IRProgram",
    "IRTask",
    "Instr",
    "Label",
    "JumpIfFalse",
    "Jump",
    "Copy",
    "Move",
    "Open",
    "Notify",
    "Operand",
    "Const",
    "BuiltinVar",
    "BuiltinCall",
    "Compare",
    "BoolOp",
    "pretty_print",
    "Lowerer",
    "lower_program",
]
