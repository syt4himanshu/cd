"""Shared error types for the AutoMac compiler pipeline.

Every compiler phase (lexer, parser, semantic analysis, codegen) raises a
phase-specific exception derived from ``AutoMacError`` so the CLI can report
a clean, located error message instead of a raw Python traceback.
"""

from __future__ import annotations


class AutoMacError(Exception):
    """Base class for all compiler-phase errors.

    Carries the source location (1-indexed line/column) where the problem
    was detected, so every phase reports errors in a consistent format:
    ``"<file>:<line>:<column>: <message>"``.
    """

    def __init__(self, message: str, line: int, column: int) -> None:
        self.message = message
        self.line = line
        self.column = column
        super().__init__(self.format())

    def format(self, filename: str = "<source>") -> str:
        return f"{filename}:{self.line}:{self.column}: {self.message}"


class LexerError(AutoMacError):
    """Raised by the lexer when it encounters text it cannot tokenize.

    Examples: an unterminated string literal, a tab character used for
    indentation, an unrecognized character, or a malformed size literal
    (e.g. ``5XB``).
    """


class ParseError(AutoMacError):
    """Raised by the parser when the token stream doesn't match the grammar.

    Examples: a missing ``:`` after a task/if header, a statement where an
    expression was expected, or running out of tokens mid-construct. The
    message follows an "expected X, found Y" shape and points at the
    offending token's location.
    """


class SemanticError(AutoMacError):
    """Raised during semantic analysis on a type or name error.

    Examples: an ``if`` condition that isn't BOOL, comparing two
    incompatible types (``SIZE`` vs ``STRING``), referencing an undefined
    identifier, or passing the wrong type to an action (``notify 42``).
    Unlike the lexer/parser, semantic analysis does not raise these as soon
    as one is found — see ``automac/semantic/analyzer.py`` for why it
    accumulates every error from a pass instead of failing fast.
    """


class CodegenError(AutoMacError):
    """Raised by the code generator when an AST cannot be lowered (future milestone)."""
