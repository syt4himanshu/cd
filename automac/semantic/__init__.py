"""Semantic analysis phase of the AutoMac compiler.

Exposes the type system (`Type`, `accepts`), the symbol table (`Scope`,
`build_global_scope`, `VariableSymbol`, `FunctionSymbol`), and the analyzer
(`SemanticAnalyzer`, `analyze_program`, `check_source`) that together reject
AST's that parse fine but are meaningless (see `docs/SEMANTICS.md`).
"""

from automac.semantic.analyzer import SemanticAnalyzer, analyze_program, check_source
from automac.semantic.symbols import (
    BUILTIN_FUNCTIONS,
    BUILTIN_VARIABLES,
    FunctionSymbol,
    Scope,
    VariableSymbol,
    build_global_scope,
)
from automac.semantic.types import Type, accepts

__all__ = [
    "Type",
    "accepts",
    "Scope",
    "VariableSymbol",
    "FunctionSymbol",
    "BUILTIN_VARIABLES",
    "BUILTIN_FUNCTIONS",
    "build_global_scope",
    "SemanticAnalyzer",
    "analyze_program",
    "check_source",
]
