"""The AutoMac lexer (tokenizer) — Phase 1 of the compiler pipeline.

Converts raw AutoMac source text into a flat list of ``Token`` objects,
including synthetic ``INDENT``/``DEDENT``/``NEWLINE`` tokens that make the
Python-style, indentation-based block structure explicit to the parser.

The lexer processes the source one physical line at a time:

1. Blank lines and comment-only lines are skipped entirely — they produce
   no tokens and do not affect indentation tracking.
2. For every other line, leading whitespace is measured and compared
   against an indent stack to decide whether to emit ``INDENT``,
   ``DEDENT``, or nothing.
3. The remainder of the line is scanned left-to-right for literals,
   keywords/identifiers, and operators/punctuation.
4. A ``NEWLINE`` token terminates every non-blank line.

Any character or construct the lexer cannot make sense of raises a
``LexerError`` carrying the exact line and column of the problem.
"""

from __future__ import annotations

from automac.errors import LexerError
from automac.lexer.tokens import KEYWORDS, SIZE_UNITS, Token, TokenType

_SIZE_MULTIPLIERS = {
    "KB": 1024,
    "MB": 1024**2,
    "GB": 1024**3,
    "TB": 1024**4,
}

_SIMPLE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "n": "\n",
    "t": "\t",
}


class Lexer:
    """Tokenizes one AutoMac source file's worth of text."""

    def __init__(self, source: str) -> None:
        self._lines = source.splitlines()
        self._tokens: list[Token] = []
        # Indentation stack; the base level (column 0) is always present.
        self._indent_stack: list[int] = [0]

    def tokenize(self) -> list[Token]:
        """Scan the whole source and return the complete token list, ending in EOF."""
        for line_num, raw_line in enumerate(self._lines, start=1):
            self._tokenize_line(raw_line, line_num)

        # End of file: close out every still-open indentation level.
        while len(self._indent_stack) > 1:
            self._indent_stack.pop()
            self._emit(TokenType.DEDENT, "", None, len(self._lines) + 1, 1)
        self._emit(TokenType.EOF, "", None, len(self._lines) + 1, 1)
        return self._tokens

    # -- line-level handling -------------------------------------------------

    def _tokenize_line(self, raw_line: str, line_num: int) -> None:
        stripped = raw_line.strip()
        if stripped == "" or stripped.startswith("#"):
            return  # blank or comment-only line: no tokens, no indent change

        indent_len = self._measure_indent(raw_line, line_num)
        line_tokens = self._scan_line_content(raw_line, indent_len, line_num)

        self._apply_indentation(indent_len, line_num)
        self._tokens.extend(line_tokens)
        self._emit(TokenType.NEWLINE, "", None, line_num, len(raw_line) + 1)

    def _measure_indent(self, raw_line: str, line_num: int) -> int:
        i = 0
        while i < len(raw_line) and raw_line[i] == " ":
            i += 1
        if i < len(raw_line) and raw_line[i] == "\t":
            raise LexerError(
                "tabs are not allowed for indentation; use spaces", line_num, i + 1
            )
        return i

    def _apply_indentation(self, indent_len: int, line_num: int) -> None:
        top = self._indent_stack[-1]
        if indent_len > top:
            self._indent_stack.append(indent_len)
            self._emit(TokenType.INDENT, "", None, line_num, indent_len + 1)
        elif indent_len < top:
            while self._indent_stack[-1] > indent_len:
                self._indent_stack.pop()
                self._emit(TokenType.DEDENT, "", None, line_num, indent_len + 1)
            if self._indent_stack[-1] != indent_len:
                raise LexerError(
                    "unindent does not match any outer indentation level",
                    line_num,
                    indent_len + 1,
                )

    # -- content scanning -----------------------------------------------------

    def _scan_line_content(
        self, line: str, start: int, line_num: int
    ) -> list[Token]:
        tokens: list[Token] = []
        i = start
        length = len(line)

        while i < length:
            c = line[i]
            col = i + 1

            if c == " ":
                i += 1
                continue
            if c == "\t":
                raise LexerError("tab characters are not allowed", line_num, col)
            if c == "#":
                break  # rest of the line is a comment

            if c == '"':
                i, token = self._scan_string(line, i, line_num)
                tokens.append(token)
                continue

            if c.isdigit():
                i, token = self._scan_number(line, i, line_num)
                tokens.append(token)
                continue

            if c.isalpha() or c == "_":
                i, token = self._scan_identifier(line, i, line_num)
                tokens.append(token)
                continue

            if c == "=" and i + 1 < length and line[i + 1] == "=":
                tokens.append(Token(TokenType.EQEQ, "==", None, line_num, col))
                i += 2
                continue
            if c == "=":
                tokens.append(Token(TokenType.ASSIGN, "=", None, line_num, col))
                i += 1
                continue
            if c == ">":
                tokens.append(Token(TokenType.GT, ">", None, line_num, col))
                i += 1
                continue
            if c == "<":
                tokens.append(Token(TokenType.LT, "<", None, line_num, col))
                i += 1
                continue
            if c == ":":
                tokens.append(Token(TokenType.COLON, ":", None, line_num, col))
                i += 1
                continue
            if c == "(":
                tokens.append(Token(TokenType.LPAREN, "(", None, line_num, col))
                i += 1
                continue
            if c == ")":
                tokens.append(Token(TokenType.RPAREN, ")", None, line_num, col))
                i += 1
                continue

            raise LexerError(f"unexpected character {c!r}", line_num, col)

        return tokens

    def _scan_string(self, line: str, i: int, line_num: int) -> tuple[int, Token]:
        start_col = i + 1
        start = i
        i += 1  # consume opening quote
        chars: list[str] = []

        while True:
            if i >= len(line):
                raise LexerError(
                    "unterminated string literal", line_num, start_col
                )
            c = line[i]
            if c == '"':
                i += 1
                lexeme = line[start:i]
                return i, Token(
                    TokenType.STRING, lexeme, "".join(chars), line_num, start_col
                )
            if c == "\\":
                if i + 1 >= len(line):
                    raise LexerError(
                        "unterminated string literal", line_num, start_col
                    )
                escape = line[i + 1]
                if escape not in _SIMPLE_ESCAPES:
                    raise LexerError(
                        f"unknown escape sequence '\\{escape}'", line_num, i + 1
                    )
                chars.append(_SIMPLE_ESCAPES[escape])
                i += 2
                continue
            chars.append(c)
            i += 1

    def _scan_number(self, line: str, i: int, line_num: int) -> tuple[int, Token]:
        start = i
        start_col = i + 1
        while i < len(line) and line[i].isdigit():
            i += 1
        if i < len(line) and line[i] == "." and i + 1 < len(line) and line[i + 1].isdigit():
            i += 1
            while i < len(line) and line[i].isdigit():
                i += 1

        digits = line[start:i]

        # Look for an immediately-following unit suffix, e.g. "5GB".
        unit_start = i
        j = unit_start
        while j < len(line) and line[j].isalpha():
            j += 1
        unit_candidate = line[unit_start:j]

        if unit_candidate:
            next_is_word_char = j < len(line) and (line[j].isalnum() or line[j] == "_")
            if unit_candidate in SIZE_UNITS and not next_is_word_char:
                value = float(digits) * _SIZE_MULTIPLIERS[unit_candidate]
                lexeme = line[start:j]
                return j, Token(TokenType.SIZE, lexeme, value, line_num, start_col)
            raise LexerError(
                f"invalid size unit {unit_candidate!r}; expected one of "
                f"{', '.join(SIZE_UNITS)}",
                line_num,
                unit_start + 1,
            )

        literal: int | float = float(digits) if "." in digits else int(digits)
        return i, Token(TokenType.NUMBER, digits, literal, line_num, start_col)

    def _scan_identifier(self, line: str, i: int, line_num: int) -> tuple[int, Token]:
        start = i
        start_col = i + 1
        while i < len(line) and (line[i].isalnum() or line[i] == "_"):
            i += 1
        text = line[start:i]
        token_type = KEYWORDS.get(text, TokenType.IDENTIFIER)
        return i, Token(token_type, text, None, line_num, start_col)

    def _emit(
        self, type_: TokenType, lexeme: str, literal: object, line: int, column: int
    ) -> None:
        self._tokens.append(Token(type_, lexeme, literal, line, column))


def tokenize(source: str) -> list[Token]:
    """Convenience wrapper: tokenize a source string in one call."""
    return Lexer(source).tokenize()
