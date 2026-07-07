"""The AutoMac parser — Phase 4 of the compiler pipeline (syntax analysis).

A hand-written recursive-descent parser: one method per grammar rule in
``docs/GRAMMAR.md``, each consuming tokens from the flat list produced by
the lexer and building the typed AST defined in ``automac/ast/nodes.py``.

Recursive descent is the most direct way to demonstrate how a grammar maps
onto code: every non-terminal (``task``, ``if_stmt``, ``or_expr``, ...)
becomes a ``_parse_<rule>`` method, and each method's body mirrors that
rule's right-hand side term for term. Operator precedence (``not`` binds
tighter than ``and``, which binds tighter than ``or``; comparisons bind
tighter than all boolean operators) falls directly out of which method
calls which — ``_parse_or`` calls ``_parse_and`` calls ``_parse_not`` calls
``_parse_comparison`` calls ``_parse_primary`` — the classic technique for
encoding precedence in a recursive-descent parser without a precedence
table.
"""

from __future__ import annotations

from automac.ast.nodes import (
    BinaryExpr,
    CallExpr,
    CopyStmt,
    Expr,
    Identifier,
    IfStmt,
    Literal,
    MoveStmt,
    NotifyStmt,
    OpenStmt,
    Program,
    Stmt,
    Task,
    UnaryExpr,
)
from automac.errors import ParseError
from automac.lexer.tokens import Token, TokenType

_COMPARISON_OPS = {
    TokenType.EQEQ: "==",
    TokenType.GT: ">",
    TokenType.LT: "<",
}


class Parser:
    """Parses a token list (from ``tokenize()``) into a ``Program`` AST."""

    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._pos = 0

    def parse(self) -> Program:
        """program := task*"""
        first = self._peek()
        tasks: list[Task] = []
        while not self._check(TokenType.EOF):
            tasks.append(self._parse_task())
        return Program(tasks=tasks, line=first.line, column=first.column)

    # -- declarations ---------------------------------------------------------

    def _parse_task(self) -> Task:
        """task := TASK STRING COLON block"""
        task_tok = self._expect(TokenType.TASK, "'task'")
        name_tok = self._expect(TokenType.STRING, "a task name (a string) after 'task'")
        self._expect(TokenType.COLON, "':' after task name")
        body = self._parse_block()
        return Task(
            name=name_tok.literal, body=body, line=task_tok.line, column=task_tok.column
        )

    def _parse_block(self) -> list[Stmt]:
        """block := NEWLINE INDENT stmt+ DEDENT"""
        self._expect(TokenType.NEWLINE, "a newline after ':'")
        self._expect(TokenType.INDENT, "an indented block after ':'")
        stmts: list[Stmt] = []
        while not self._check(TokenType.DEDENT):
            stmts.append(self._parse_stmt())
        self._expect(TokenType.DEDENT, "end of indented block")
        return stmts

    # -- statements -------------------------------------------------------------

    def _parse_stmt(self) -> Stmt:
        """stmt := if_stmt | action_stmt"""
        if self._check(TokenType.IF):
            return self._parse_if_stmt()
        return self._parse_action_stmt()

    def _parse_if_stmt(self) -> IfStmt:
        """if_stmt := IF expr COLON block (ELSE COLON block)?"""
        if_tok = self._advance()  # already confirmed to be IF by the caller
        condition = self._parse_expr()
        self._expect(TokenType.COLON, "':' after if condition")
        then_body = self._parse_block()

        else_body: list[Stmt] | None = None
        if self._check(TokenType.ELSE):
            self._advance()
            self._expect(TokenType.COLON, "':' after 'else'")
            else_body = self._parse_block()

        return IfStmt(
            condition=condition,
            then_body=then_body,
            else_body=else_body,
            line=if_tok.line,
            column=if_tok.column,
        )

    def _parse_action_stmt(self) -> Stmt:
        """action_stmt := (COPY|MOVE) expr TO expr NEWLINE
        | OPEN expr NEWLINE
        | NOTIFY expr NEWLINE
        """
        tok = self._peek()

        if tok.type in (TokenType.COPY, TokenType.MOVE):
            verb_tok = self._advance()
            src = self._parse_expr()
            self._expect(TokenType.TO, "'to' after source path")
            dest = self._parse_expr()
            self._expect(TokenType.NEWLINE, "a newline after statement")
            node_cls = CopyStmt if verb_tok.type == TokenType.COPY else MoveStmt
            return node_cls(src=src, dest=dest, line=verb_tok.line, column=verb_tok.column)

        if tok.type == TokenType.OPEN:
            open_tok = self._advance()
            target = self._parse_expr()
            self._expect(TokenType.NEWLINE, "a newline after statement")
            return OpenStmt(target=target, line=open_tok.line, column=open_tok.column)

        if tok.type == TokenType.NOTIFY:
            notify_tok = self._advance()
            message = self._parse_expr()
            self._expect(TokenType.NEWLINE, "a newline after statement")
            return NotifyStmt(message=message, line=notify_tok.line, column=notify_tok.column)

        raise self._error(tok, "a statement ('if', 'copy', 'move', 'open', or 'notify')")

    # -- expressions (lowest to highest precedence) ------------------------------

    def _parse_expr(self) -> Expr:
        """expr := or_expr"""
        return self._parse_or()

    def _parse_or(self) -> Expr:
        """or_expr := and_expr (OR and_expr)*"""
        left = self._parse_and()
        while self._check(TokenType.OR):
            op_tok = self._advance()
            right = self._parse_and()
            left = BinaryExpr(op="or", left=left, right=right, line=op_tok.line, column=op_tok.column)
        return left

    def _parse_and(self) -> Expr:
        """and_expr := not_expr (AND not_expr)*"""
        left = self._parse_not()
        while self._check(TokenType.AND):
            op_tok = self._advance()
            right = self._parse_not()
            left = BinaryExpr(op="and", left=left, right=right, line=op_tok.line, column=op_tok.column)
        return left

    def _parse_not(self) -> Expr:
        """not_expr := NOT not_expr | comparison"""
        if self._check(TokenType.NOT):
            op_tok = self._advance()
            operand = self._parse_not()  # right-associative: "not not a" nests cleanly
            return UnaryExpr(op="not", operand=operand, line=op_tok.line, column=op_tok.column)
        return self._parse_comparison()

    def _parse_comparison(self) -> Expr:
        """comparison := primary ((GT|LT|EQEQ) primary)?"""
        left = self._parse_primary()
        if self._check(TokenType.EQEQ, TokenType.GT, TokenType.LT):
            op_tok = self._advance()
            right = self._parse_primary()
            return BinaryExpr(
                op=_COMPARISON_OPS[op_tok.type],
                left=left,
                right=right,
                line=op_tok.line,
                column=op_tok.column,
            )
        return left

    def _parse_primary(self) -> Expr:
        """primary := call | identifier | literal | LPAREN expr RPAREN"""
        tok = self._peek()

        if tok.type == TokenType.STRING:
            self._advance()
            return Literal(value=tok.literal, kind="string", line=tok.line, column=tok.column)
        if tok.type == TokenType.NUMBER:
            self._advance()
            return Literal(value=tok.literal, kind="number", line=tok.line, column=tok.column)
        if tok.type == TokenType.SIZE:
            self._advance()
            return Literal(value=tok.literal, kind="size", line=tok.line, column=tok.column)

        if tok.type == TokenType.FREE_SPACE:
            self._advance()
            return Identifier(name="free_space", line=tok.line, column=tok.column)
        if tok.type == TokenType.IDENTIFIER:
            self._advance()
            return Identifier(name=tok.lexeme, line=tok.line, column=tok.column)

        if tok.type == TokenType.EXISTS:
            self._advance()
            self._expect(TokenType.LPAREN, "'(' after 'exists'")
            arg = self._parse_expr()
            self._expect(TokenType.RPAREN, "')' to close 'exists(...)'")
            return CallExpr(name="exists", args=[arg], line=tok.line, column=tok.column)

        if tok.type == TokenType.LPAREN:
            self._advance()
            inner = self._parse_expr()
            self._expect(TokenType.RPAREN, "')' to close '('")
            return inner

        raise self._error(
            tok, "an expression (a string, number, size, free_space, exists(...), or '(...)')"
        )

    # -- token-stream primitives --------------------------------------------------

    def _peek(self) -> Token:
        return self._tokens[self._pos]

    def _advance(self) -> Token:
        tok = self._tokens[self._pos]
        self._pos += 1
        return tok

    def _check(self, *types: TokenType) -> bool:
        return self._peek().type in types

    def _expect(self, type_: TokenType, expected_desc: str) -> Token:
        if self._check(type_):
            return self._advance()
        raise self._error(self._peek(), expected_desc)

    def _error(self, tok: Token, expected_desc: str) -> ParseError:
        return ParseError(
            f"expected {expected_desc}, found {self._describe(tok)}", tok.line, tok.column
        )

    @staticmethod
    def _describe(tok: Token) -> str:
        if tok.type == TokenType.EOF:
            return "end of file"
        if tok.type == TokenType.NEWLINE:
            return "end of line"
        if tok.type in (TokenType.INDENT, TokenType.DEDENT):
            return tok.type.name.lower() + " in indentation"
        return f"{tok.type.name} {tok.lexeme!r}"


def parse_tokens(tokens: list[Token]) -> Program:
    """Convenience wrapper: parse an already-tokenized stream in one call."""
    return Parser(tokens).parse()


def parse_source(source: str) -> Program:
    """Convenience wrapper: lex and parse a source string in one call."""
    from automac.lexer import tokenize

    return Parser(tokenize(source)).parse()
