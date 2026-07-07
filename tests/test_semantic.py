"""Tests for the AutoMac semantic analyzer (automac.semantic.analyzer)."""

import pathlib

import pytest

from automac.ast.nodes import CallExpr, Literal, NotifyStmt, Program, Task
from automac.errors import SemanticError
from automac.semantic import analyze_program, check_source

EXAMPLES_DIR = pathlib.Path(__file__).resolve().parent.parent / "examples"


def _messages(errors: list[SemanticError]) -> list[str]:
    return [e.message for e in errors]


# -- passing programs ---------------------------------------------------------------


def test_examples_01_and_02_analyze_clean():
    for name in ("01_backup.amac", "02_conditionals.amac"):
        source = (EXAMPLES_DIR / name).read_text(encoding="utf-8")
        errors = check_source(source)
        assert errors == [], f"{name} should analyze clean, got: {_messages(errors)}"


def test_matching_types_are_accepted():
    source = (
        'task "t":\n'
        '    if free_space > 5GB and exists("~/x") and not exists("~/y"):\n'
        '        copy "~/a" to "~/b"\n'
        '        move "~/a" to "~/b"\n'
        '        open "~/a"\n'
        '        notify "hi"\n'
        '    else:\n'
        '        notify "bye"\n'
    )
    assert check_source(source) == []


# -- comparison type-compatibility -------------------------------------------------


def test_size_vs_string_comparison_is_an_error():
    errors = check_source('task "t":\n    if free_space > "photos":\n        notify "x"\n')
    assert len(errors) == 1
    assert "cannot compare SIZE and STRING" in errors[0].message
    assert errors[0].line == 2


def test_number_vs_size_comparison_is_an_error():
    errors = check_source('task "t":\n    if 5 == 5GB:\n        notify "x"\n')
    assert len(errors) == 1
    assert "cannot compare NUMBER and SIZE" in errors[0].message


def test_string_ordering_comparison_is_an_error():
    # STRING vs STRING is fine for == but not for < / >: AutoMac defines no
    # string ordering.
    errors = check_source('task "t":\n    if "a" > "b":\n        notify "x"\n')
    assert len(errors) == 1
    assert "requires numeric operands" in errors[0].message


def test_string_equality_comparison_is_allowed():
    errors = check_source('task "t":\n    if "a" == "b":\n        notify "x"\n')
    assert errors == []


# -- boolean operator operand types -------------------------------------------------


def test_and_with_non_bool_operand_is_an_error():
    errors = check_source(
        'task "t":\n    if 5GB and free_space > 1MB:\n        notify "x"\n'
    )
    assert len(errors) == 1
    assert "'and' requires a boolean operand, got SIZE" in errors[0].message


def test_not_with_non_bool_operand_is_an_error():
    errors = check_source('task "t":\n    if not 5GB:\n        notify "x"\n')
    assert len(errors) == 1
    assert "'not' requires a boolean operand, got SIZE" in errors[0].message


# -- if condition must be BOOL -----------------------------------------------------


def test_nonbool_if_condition_is_an_error():
    source = (EXAMPLES_DIR / "05_bad_nonbool_condition.amac").read_text(encoding="utf-8")
    errors = check_source(source)
    assert len(errors) == 1
    assert "if condition must be a boolean expression, got SIZE" in errors[0].message
    assert errors[0].line == 4


# -- action argument types ---------------------------------------------------------


def test_notify_with_non_string_message_is_an_error():
    source = (EXAMPLES_DIR / "06_bad_notify_type.amac").read_text(encoding="utf-8")
    errors = check_source(source)
    assert len(errors) == 1
    assert "notify's message must be a string, got NUMBER" in errors[0].message
    assert errors[0].line == 3


def test_copy_source_must_be_path_like():
    source = (EXAMPLES_DIR / "07_bad_path_type.amac").read_text(encoding="utf-8")
    errors = check_source(source)
    assert len(errors) == 1
    assert "copy's source must be a path (a string), got SIZE" in errors[0].message


def test_move_destination_must_be_path_like():
    errors = check_source('task "t":\n    move "~/a" to 5GB\n')
    assert len(errors) == 1
    assert "move's destination must be a path (a string), got SIZE" in errors[0].message


def test_open_target_must_be_path_like():
    errors = check_source('task "t":\n    open 5GB\n')
    assert len(errors) == 1
    assert "open's target must be a path (a string), got SIZE" in errors[0].message


# -- name resolution ----------------------------------------------------------------


def test_undefined_identifier_is_an_error():
    source = (EXAMPLES_DIR / "08_bad_undefined_identifier.amac").read_text(encoding="utf-8")
    errors = check_source(source)
    assert len(errors) == 1
    assert "undefined name 'unknown_var'" in errors[0].message
    assert errors[0].line == 4


def test_undefined_identifier_does_not_cascade_into_comparison_error():
    # Only the undefined-name error should surface; the analyzer must not
    # also complain about comparing ERROR to SIZE.
    errors = check_source('task "t":\n    if unknown_var > 5GB:\n        notify "x"\n')
    assert len(errors) == 1
    assert "undefined name" in errors[0].message


# -- exists(...) argument checking --------------------------------------------------


def test_exists_with_non_path_like_argument_is_an_error():
    errors = check_source('task "t":\n    if exists(42):\n        notify "x"\n')
    assert len(errors) == 1
    assert "exists() expects PATH for this argument, got NUMBER" in errors[0].message


def test_exists_with_string_argument_is_allowed():
    errors = check_source('task "t":\n    if exists("~/x"):\n        notify "x"\n')
    assert errors == []


# -- rules only reachable by constructing AST nodes directly ------------------------
#
# The current grammar only ever produces a CallExpr for the `exists` keyword,
# which always resolves to a real, fixed-arity FunctionSymbol. So "call to an
# undefined function" and "wrong arity" can never actually occur from valid
# AutoMac source today -- but the analyzer is written generically against the
# symbol table (not hardcoded to `exists`), per the milestone spec, so these
# branches are exercised here by building the AST by hand instead of parsing it.


def _wrap_in_notify(expr) -> Program:
    stmt = NotifyStmt(message=expr, line=expr.line, column=expr.column)
    task = Task(name="t", body=[stmt], line=1, column=1)
    return Program(tasks=[task], line=1, column=1)


def test_call_to_undefined_function_is_an_error():
    call = CallExpr(
        name="bogus",
        args=[Literal(value="x", kind="string", line=1, column=1)],
        line=1,
        column=1,
    )
    errors = analyze_program(_wrap_in_notify(call))
    assert len(errors) == 1
    assert "call to undefined function 'bogus'" in errors[0].message


def test_call_with_wrong_arity_is_an_error():
    call = CallExpr(name="exists", args=[], line=1, column=1)
    errors = analyze_program(_wrap_in_notify(call))
    assert len(errors) == 1
    assert "exists() expects 1 argument(s), got 0" in errors[0].message


# -- accumulation: every error in a pass is reported, not just the first -----------


def test_errors_accumulate_across_independent_statements():
    source = 'task "t":\n    if 5GB:\n        notify 42\n'
    errors = check_source(source)
    assert len(errors) == 2
    messages = _messages(errors)
    assert any("if condition must be a boolean expression" in m for m in messages)
    assert any("notify's message must be a string" in m for m in messages)


def test_all_bad_examples_fail_semantic_analysis_with_located_errors():
    bad_examples = [
        "04_bad_size_vs_string.amac",
        "05_bad_nonbool_condition.amac",
        "06_bad_notify_type.amac",
        "07_bad_path_type.amac",
        "08_bad_undefined_identifier.amac",
    ]
    for name in bad_examples:
        source = (EXAMPLES_DIR / name).read_text(encoding="utf-8")
        errors = check_source(source)
        assert errors, f"{name} should have failed semantic analysis"
        for error in errors:
            assert error.line > 0
            assert error.column > 0
