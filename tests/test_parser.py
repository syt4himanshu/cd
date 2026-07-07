"""Tests for the AutoMac parser (automac.parser.parser)."""

import pathlib

import pytest

from automac.ast import (
    BinaryExpr,
    CallExpr,
    CopyStmt,
    Identifier,
    IfStmt,
    Literal,
    MoveStmt,
    NotifyStmt,
    OpenStmt,
    Program,
    Task,
    UnaryExpr,
)
from automac.errors import LexerError, ParseError
from automac.parser import parse_source

EXAMPLES_DIR = pathlib.Path(__file__).resolve().parent.parent / "examples"


def test_full_task_with_nested_if_else():
    source = (
        'task "backup photos":\n'
        '    if exists("~/Pictures") and free_space > 5GB:\n'
        '        copy "~/Pictures" to "~/Backup"\n'
        '        notify "Backup complete"\n'
        '    else:\n'
        '        notify "Not enough space"\n'
    )
    program = parse_source(source)

    assert isinstance(program, Program)
    assert len(program.tasks) == 1

    task = program.tasks[0]
    assert isinstance(task, Task)
    assert task.name == "backup photos"
    assert len(task.body) == 1

    if_stmt = task.body[0]
    assert isinstance(if_stmt, IfStmt)
    assert isinstance(if_stmt.condition, BinaryExpr)
    assert if_stmt.condition.op == "and"

    assert len(if_stmt.then_body) == 2
    assert isinstance(if_stmt.then_body[0], CopyStmt)
    assert isinstance(if_stmt.then_body[1], NotifyStmt)

    assert if_stmt.else_body is not None
    assert len(if_stmt.else_body) == 1
    assert isinstance(if_stmt.else_body[0], NotifyStmt)
    assert if_stmt.else_body[0].message.value == "Not enough space"


def test_copy_statement():
    program = parse_source('task "t":\n    copy "a" to "b"\n')
    stmt = program.tasks[0].body[0]
    assert isinstance(stmt, CopyStmt)
    assert stmt.src.value == "a"
    assert stmt.dest.value == "b"


def test_move_statement():
    program = parse_source('task "t":\n    move "a" to "b"\n')
    stmt = program.tasks[0].body[0]
    assert isinstance(stmt, MoveStmt)
    assert stmt.src.value == "a"
    assert stmt.dest.value == "b"


def test_open_statement():
    program = parse_source('task "t":\n    open "a"\n')
    stmt = program.tasks[0].body[0]
    assert isinstance(stmt, OpenStmt)
    assert stmt.target.value == "a"


def test_notify_statement():
    program = parse_source('task "t":\n    notify "hi"\n')
    stmt = program.tasks[0].body[0]
    assert isinstance(stmt, NotifyStmt)
    assert stmt.message.value == "hi"


def test_call_expression_exists():
    program = parse_source('task "t":\n    notify exists("~/x")\n')
    call = program.tasks[0].body[0].message
    assert isinstance(call, CallExpr)
    assert call.name == "exists"
    assert len(call.args) == 1
    assert isinstance(call.args[0], Literal)
    assert call.args[0].value == "~/x"


def test_precedence_and_binds_tighter_than_or():
    # a and b or c  =>  (a and b) or c
    program = parse_source('task "t":\n    if a and b or c:\n        notify "x"\n')
    condition = program.tasks[0].body[0].condition

    assert isinstance(condition, BinaryExpr)
    assert condition.op == "or"
    assert isinstance(condition.left, BinaryExpr)
    assert condition.left.op == "and"
    assert isinstance(condition.left.left, Identifier)
    assert condition.left.left.name == "a"
    assert isinstance(condition.left.right, Identifier)
    assert condition.left.right.name == "b"
    assert isinstance(condition.right, Identifier)
    assert condition.right.name == "c"


def test_precedence_not_binds_tighter_than_and():
    # not a and b  =>  (not a) and b
    program = parse_source('task "t":\n    if not a and b:\n        notify "x"\n')
    condition = program.tasks[0].body[0].condition

    assert isinstance(condition, BinaryExpr)
    assert condition.op == "and"
    assert isinstance(condition.left, UnaryExpr)
    assert condition.left.op == "not"
    assert isinstance(condition.left.operand, Identifier)
    assert condition.left.operand.name == "a"
    assert isinstance(condition.right, Identifier)
    assert condition.right.name == "b"


def test_comparison_binds_tighter_than_boolean_ops():
    # free_space > 5GB and exists("x")  =>  (free_space > 5GB) and exists("x")
    program = parse_source(
        'task "t":\n    if free_space > 5GB and exists("x"):\n        notify "y"\n'
    )
    condition = program.tasks[0].body[0].condition
    assert isinstance(condition, BinaryExpr)
    assert condition.op == "and"
    assert isinstance(condition.left, BinaryExpr)
    assert condition.left.op == ">"
    assert isinstance(condition.right, CallExpr)


def test_missing_colon_after_task_name_raises_parse_error():
    with pytest.raises(ParseError) as exc_info:
        parse_source('task "t"\n    notify "hi"\n')
    assert exc_info.value.line == 1
    assert exc_info.value.column > 0
    assert "expected" in exc_info.value.message


def test_unexpected_token_in_condition_raises_parse_error():
    with pytest.raises(ParseError) as exc_info:
        parse_source('task "t":\n    if :\n        notify "hi"\n')
    assert exc_info.value.line == 2
    assert exc_info.value.column > 0


def test_examples_01_and_02_parse_successfully():
    for name in ("01_backup.amac", "02_conditionals.amac"):
        source = (EXAMPLES_DIR / name).read_text(encoding="utf-8")
        program = parse_source(source)
        assert isinstance(program, Program)
        assert len(program.tasks) >= 1


def test_example_03_bad_syntax_still_fails_in_the_lexer():
    source = (EXAMPLES_DIR / "03_bad_syntax.amac").read_text(encoding="utf-8")
    with pytest.raises(LexerError):
        parse_source(source)
