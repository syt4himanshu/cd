"""AutoMac: a small compiler for a macOS automation DSL.

The compiler is organized as a classic pipeline of independent phases:

    source text -> [lexer] -> tokens -> [parser] -> AST
                 -> [semantic analysis] -> annotated AST
                 -> [IR generation] -> IR
                 -> [codegen] -> AppleScript -> osascript

Each phase lives in its own module (or package) so the boundaries between
lexical analysis, parsing, semantic checking, and code generation stay
explicit and independently testable.
"""

__version__ = "0.1.0"
