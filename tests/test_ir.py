"""Tests for the AutoMac IR and lowering pass (automac.ir)."""

import pathlib

from automac.ir import (
    BoolOp,
    BuiltinCall,
    BuiltinVar,
    Compare,
    Const,
    Copy,
    Jump,
    JumpIfFalse,
    Label,
    Notify,
    lower_program,
    pretty_print,
)
from automac.lexer import tokenize
from automac.parser import parse_source, parse_tokens
from automac.semantic.types import Type

EXAMPLES_DIR = pathlib.Path(__file__).resolve().parent.parent / "examples"


def _lower_file(name: str):
    source = (EXAMPLES_DIR / name).read_text(encoding="utf-8")
    program = parse_tokens(tokenize(source))
    return lower_program(program)


# -- example 1: backup photos (if/else) --------------------------------------------


def test_backup_example_lowers_to_expected_instruction_sequence():
    ir = _lower_file("01_backup.amac")

    assert len(ir.tasks) == 1
    task = ir.tasks[0]
    assert task.name == "backup photos"

    instrs = task.instructions
    assert len(instrs) == 8

    kinds = [type(i).__name__ for i in instrs]
    assert kinds == [
        "Label",
        "JumpIfFalse",
        "Copy",
        "Notify",
        "Jump",
        "Label",
        "Notify",
        "Label",
    ]

    label_test, jif, copy, notify_then, jump, label_else, notify_else, label_end = instrs

    assert label_test.name == ".L0_test"
    assert jif.target == ".L0_else"
    assert jump.target == ".L0_end"
    assert label_else.name == ".L0_else"
    assert label_end.name == ".L0_end"

    cond = jif.cond
    assert isinstance(cond, BoolOp)
    assert cond.op == "and"
    assert len(cond.operands) == 2

    left, right = cond.operands
    assert isinstance(left, BuiltinCall)
    assert left.name == "exists"

    assert isinstance(right, Compare)
    assert right.op == ">"
    assert right.left == BuiltinVar(name="free_space")
    assert right.right.value == 5 * 1024**3 == 5368709120
    assert isinstance(right.right.value, int)
    assert right.right.type == Type.SIZE

    assert copy.src == Const(value="~/Pictures", type=Type.STRING)
    assert copy.dest == Const(value="~/Backup", type=Type.STRING)

    assert notify_then.message == Const(value="Backup complete", type=Type.STRING)
    assert notify_else.message == Const(value="Not enough space", type=Type.STRING)


# -- example 2: two tasks, second if has no else -----------------------------------


def test_conditionals_example_has_two_tasks_and_resets_label_counter():
    ir = _lower_file("02_conditionals.amac")

    assert len(ir.tasks) == 2
    assert [t.name for t in ir.tasks] == ["clean downloads", "check space"]

    second = ir.tasks[1]
    instrs = second.instructions
    assert len(instrs) == 4

    label_test, jif, notify, label_end = instrs
    assert isinstance(label_test, Label)
    assert label_test.name == ".L0_test"
    assert isinstance(jif, JumpIfFalse)
    assert jif.target == ".L0_end"
    assert isinstance(notify, Notify)
    assert isinstance(label_end, Label)
    assert label_end.name == ".L0_end"

    assert jif.cond == Compare(
        op="<", left=BuiltinVar(name="free_space"), right=Const(value=200 * 1024**2, type=Type.SIZE)
    )

    assert not any(isinstance(i, Label) and i.name == ".L0_else" for i in instrs)
    assert not any(isinstance(i, Jump) for i in instrs)


# -- nested-if label numbering (pre-order) -----------------------------------------


def test_nested_if_label_numbering_is_preorder():
    source = (
        'task "t":\n'
        '    if exists("~/a"):\n'
        '        if exists("~/b"):\n'
        '            notify "inner-then"\n'
        "        else:\n"
        '            notify "inner-else"\n'
        "    else:\n"
        '        notify "outer-else"\n'
        '    if exists("~/c"):\n'
        '        notify "second-if"\n'
    )
    program = parse_source(source)
    ir = lower_program(program)

    assert len(ir.tasks) == 1
    instrs = ir.tasks[0].instructions
    assert len(instrs) == 17

    def descr(instr):
        if isinstance(instr, Label):
            return ("Label", instr.name)
        if isinstance(instr, JumpIfFalse):
            return ("JumpIfFalse", instr.target)
        if isinstance(instr, Jump):
            return ("Jump", instr.target)
        return (type(instr).__name__, None)

    actual = [descr(i) for i in instrs]
    expected = [
        ("Label", ".L0_test"),
        ("JumpIfFalse", ".L0_else"),
        ("Label", ".L1_test"),
        ("JumpIfFalse", ".L1_else"),
        ("Notify", None),
        ("Jump", ".L1_end"),
        ("Label", ".L1_else"),
        ("Notify", None),
        ("Label", ".L1_end"),
        ("Jump", ".L0_end"),
        ("Label", ".L0_else"),
        ("Notify", None),
        ("Label", ".L0_end"),
        ("Label", ".L2_test"),
        ("JumpIfFalse", ".L2_end"),
        ("Notify", None),
        ("Label", ".L2_end"),
    ]
    assert actual == expected


# -- size normalization -------------------------------------------------------------


def test_size_literal_normalizes_to_plain_int_bytes():
    source = 'task "t":\n    if free_space > 5GB:\n        notify "x"\n'
    ir = lower_program(parse_source(source))
    jif = ir.tasks[0].instructions[1]
    assert isinstance(jif, JumpIfFalse)
    size_const = jif.cond.right
    assert size_const.value == 5368709120
    assert isinstance(size_const.value, int)
    assert size_const.type == Type.SIZE


# -- pretty-printer golden test -----------------------------------------------------


def test_pretty_print_backup_example_matches_golden_output():
    ir = _lower_file("01_backup.amac")
    output = pretty_print(ir)

    expected = (
        'task "backup photos":\n'
        "  .L0_test:\n"
        '    JUMP_IF_FALSE (exists("~/Pictures") and free_space > 5368709120) -> .L0_else\n'
        '    COPY "~/Pictures" -> "~/Backup"\n'
        '    NOTIFY "Backup complete"\n'
        "    JUMP -> .L0_end\n"
        "  .L0_else:\n"
        '    NOTIFY "Not enough space"\n'
        "  .L0_end:"
    )
    assert output == expected
