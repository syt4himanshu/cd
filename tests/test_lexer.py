"""Tests for the AutoMac lexer (automac.lexer.lexer)."""

import pytest

from automac.errors import LexerError
from automac.lexer import TokenType, tokenize


def types(tokens):
    return [t.type for t in tokens]


def test_keywords_vs_identifiers():
    tokens = tokenize("task if else and or not to copy move open notify exists free_space")
    assert types(tokens) == [
        TokenType.TASK,
        TokenType.IF,
        TokenType.ELSE,
        TokenType.AND,
        TokenType.OR,
        TokenType.NOT,
        TokenType.TO,
        TokenType.COPY,
        TokenType.MOVE,
        TokenType.OPEN,
        TokenType.NOTIFY,
        TokenType.EXISTS,
        TokenType.FREE_SPACE,
        TokenType.NEWLINE,
        TokenType.EOF,
    ]


def test_plain_identifier_is_not_a_keyword():
    tokens = tokenize("backup_folder")
    assert tokens[0].type == TokenType.IDENTIFIER
    assert tokens[0].lexeme == "backup_folder"


def test_string_literal_with_escapes():
    tokens = tokenize(r'"line1\nline2 \"quoted\" end"')
    string_tok = tokens[0]
    assert string_tok.type == TokenType.STRING
    assert string_tok.literal == 'line1\nline2 "quoted" end'


def test_unterminated_string_raises_lexer_error():
    with pytest.raises(LexerError) as exc_info:
        tokenize('"unterminated')
    assert exc_info.value.line == 1
    assert exc_info.value.column == 1


def test_number_literal_integer_and_decimal():
    tokens = tokenize("5 3.14")
    assert tokens[0].type == TokenType.NUMBER
    assert tokens[0].literal == 5
    assert tokens[1].type == TokenType.NUMBER
    assert tokens[1].literal == pytest.approx(3.14)


def test_size_literals_gb_and_mb():
    tokens = tokenize("5GB 200MB")
    gb, mb = tokens[0], tokens[1]
    assert gb.type == TokenType.SIZE
    assert gb.literal == 5 * 1024**3
    assert mb.type == TokenType.SIZE
    assert mb.literal == 200 * 1024**2


def test_invalid_size_unit_raises_lexer_error():
    with pytest.raises(LexerError) as exc_info:
        tokenize("5XB")
    assert "invalid size unit" in exc_info.value.message
    assert exc_info.value.line == 1


def test_operators_and_punctuation():
    tokens = tokenize("== > < = : ( )")
    assert types(tokens) == [
        TokenType.EQEQ,
        TokenType.GT,
        TokenType.LT,
        TokenType.ASSIGN,
        TokenType.COLON,
        TokenType.LPAREN,
        TokenType.RPAREN,
        TokenType.NEWLINE,
        TokenType.EOF,
    ]


def test_comment_only_and_trailing_comment_lines_are_ignored():
    source = "# a full-line comment\n" 'notify "hi"  # trailing comment\n'
    tokens = tokenize(source)
    assert types(tokens) == [
        TokenType.NOTIFY,
        TokenType.STRING,
        TokenType.NEWLINE,
        TokenType.EOF,
    ]


def test_indentation_produces_indent_and_dedent():
    source = (
        'task "demo":\n'
        '    notify "hi"\n'
        'task "second":\n'
        '    notify "bye"\n'
    )
    tokens = tokenize(source)
    assert types(tokens) == [
        TokenType.TASK,
        TokenType.STRING,
        TokenType.COLON,
        TokenType.NEWLINE,
        TokenType.INDENT,
        TokenType.NOTIFY,
        TokenType.STRING,
        TokenType.NEWLINE,
        TokenType.DEDENT,
        TokenType.TASK,
        TokenType.STRING,
        TokenType.COLON,
        TokenType.NEWLINE,
        TokenType.INDENT,
        TokenType.NOTIFY,
        TokenType.STRING,
        TokenType.NEWLINE,
        TokenType.DEDENT,
        TokenType.EOF,
    ]


def test_nested_indentation_if_else():
    source = (
        'task "backup photos":\n'
        '    if exists("~/Pictures") and free_space > 5GB:\n'
        '        copy "~/Pictures" to "~/Backup"\n'
        '        notify "Backup complete"\n'
        '    else:\n'
        '        notify "Not enough space"\n'
    )
    tokens = tokenize(source)
    indents = sum(1 for t in tokens if t.type == TokenType.INDENT)
    dedents = sum(1 for t in tokens if t.type == TokenType.DEDENT)
    # Into the task body, into the if-body, then back into the else-body
    # after "else:" dedents out of the if-body.
    assert indents == 3
    assert dedents == 3
    assert tokens[-1].type == TokenType.EOF


def test_tab_indentation_raises_lexer_error():
    with pytest.raises(LexerError) as exc_info:
        tokenize('task "demo":\n\t\tnotify "hi"\n')
    assert exc_info.value.line == 2
    assert exc_info.value.column == 1


def test_blank_lines_do_not_affect_indentation():
    source = (
        'task "demo":\n'
        '    notify "one"\n'
        '\n'
        '    notify "two"\n'
    )
    tokens = tokenize(source)
    # No spurious INDENT/DEDENT introduced by the blank line.
    assert sum(1 for t in tokens if t.type == TokenType.INDENT) == 1
    assert sum(1 for t in tokens if t.type == TokenType.DEDENT) == 1


def test_line_and_column_tracking():
    source = 'task "demo":\n    notify "hi"\n'
    tokens = tokenize(source)
    notify_tok = next(t for t in tokens if t.type == TokenType.NOTIFY)
    assert notify_tok.line == 2
    assert notify_tok.column == 5  # 4 spaces of indentation, 1-indexed


def test_unexpected_character_raises_lexer_error():
    with pytest.raises(LexerError) as exc_info:
        tokenize("notify @oops")
    assert exc_info.value.column == 8
    assert exc_info.value.line == 1


def test_examples_01_and_02_lex_without_error():
    import pathlib

    examples_dir = pathlib.Path(__file__).resolve().parent.parent / "examples"
    for name in ("01_backup.amac", "02_conditionals.amac"):
        source = (examples_dir / name).read_text(encoding="utf-8")
        tokens = tokenize(source)
        assert tokens[-1].type == TokenType.EOF


def test_example_03_bad_syntax_raises_lexer_error():
    import pathlib

    examples_dir = pathlib.Path(__file__).resolve().parent.parent / "examples"
    source = (examples_dir / "03_bad_syntax.amac").read_text(encoding="utf-8")
    with pytest.raises(LexerError):
        tokenize(source)
