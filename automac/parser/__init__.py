"""Syntax analysis phase of the AutoMac compiler.

Exposes ``Parser`` (the recursive-descent parser) and convenience functions
that turn a token list or raw source string directly into a ``Program`` AST,
for consumption by the (future) semantic analysis phase.
"""

from automac.parser.parser import Parser, parse_source, parse_tokens

__all__ = ["Parser", "parse_tokens", "parse_source"]
