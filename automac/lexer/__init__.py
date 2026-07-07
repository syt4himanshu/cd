"""Lexical analysis phase of the AutoMac compiler.

Exposes ``Lexer``/``tokenize`` (the scanner) and the ``Token``/``TokenType``
vocabulary they produce, for consumption by the (future) parser phase.
"""

from automac.lexer.lexer import Lexer, tokenize
from automac.lexer.tokens import KEYWORDS, Token, TokenType

__all__ = ["Lexer", "tokenize", "Token", "TokenType", "KEYWORDS"]
