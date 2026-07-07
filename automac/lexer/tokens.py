"""Token definitions for the AutoMac lexer.

Defines the ``TokenType`` enum (the complete vocabulary of the DSL, see
``docs/GRAMMAR.md``) and the ``Token`` dataclass that the lexer emits one of
per token found in the source text.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Any


class TokenType(Enum):
    # Keywords
    TASK = auto()
    IF = auto()
    ELSE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    TO = auto()
    COPY = auto()
    MOVE = auto()
    OPEN = auto()
    NOTIFY = auto()
    EXISTS = auto()
    FREE_SPACE = auto()

    # Literals
    STRING = auto()
    NUMBER = auto()
    SIZE = auto()
    IDENTIFIER = auto()

    # Operators
    EQEQ = auto()      # ==
    GT = auto()         # >
    LT = auto()         # <
    ASSIGN = auto()      # =

    # Punctuation
    COLON = auto()       # :
    LPAREN = auto()       # (
    RPAREN = auto()        # )

    # Structural
    NEWLINE = auto()
    INDENT = auto()
    DEDENT = auto()
    EOF = auto()


#: Reserved words mapped to their token type. Every other bare word lexes as
#: TokenType.IDENTIFIER.
KEYWORDS: dict[str, TokenType] = {
    "task": TokenType.TASK,
    "if": TokenType.IF,
    "else": TokenType.ELSE,
    "and": TokenType.AND,
    "or": TokenType.OR,
    "not": TokenType.NOT,
    "to": TokenType.TO,
    "copy": TokenType.COPY,
    "move": TokenType.MOVE,
    "open": TokenType.OPEN,
    "notify": TokenType.NOTIFY,
    "exists": TokenType.EXISTS,
    "free_space": TokenType.FREE_SPACE,
}

#: Recognized size-literal units, uppercase only (see docs/GRAMMAR.md).
SIZE_UNITS = ("KB", "MB", "GB", "TB")


@dataclass(frozen=True, slots=True)
class Token:
    """A single lexical token.

    ``literal`` holds the decoded value for literal tokens (the unescaped
    string contents for STRING, a float for NUMBER, a byte count for SIZE)
    and is ``None`` for every other token kind.
    """

    type: TokenType
    lexeme: str
    literal: Any
    line: int
    column: int

    def __repr__(self) -> str:  # pragma: no cover - debugging convenience
        lit = f" {self.literal!r}" if self.literal is not None else ""
        return f"Token({self.type.name}, {self.lexeme!r}{lit}, {self.line}:{self.column})"
