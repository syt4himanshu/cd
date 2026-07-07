"""Symbol table for semantic analysis: what names exist and what they mean.

AutoMac currently has no user-definable names (no variables, no functions) —
every name a script can reference is a built-in. This module is still
structured as a proper scope chain (not a single flat dict baked into the
analyzer) so that a future milestone adding, say, task-local variables only
needs to push a child ``Scope`` — name resolution itself doesn't change.
"""

from __future__ import annotations

from dataclasses import dataclass

from automac.semantic.types import Type


@dataclass(frozen=True)
class VariableSymbol:
    """A bare name that resolves directly to a value of `type` (e.g. `free_space`)."""

    name: str
    type: Type


@dataclass(frozen=True)
class FunctionSymbol:
    """A callable name, e.g. `exists`. `param_types` fixes both arity and argument types."""

    name: str
    param_types: list[Type]
    return_type: Type


Symbol = VariableSymbol | FunctionSymbol


class Scope:
    """A lexical scope: a name->Symbol map with an optional parent for fallback lookup."""

    def __init__(self, parent: "Scope | None" = None) -> None:
        self.parent = parent
        self._symbols: dict[str, Symbol] = {}

    def define(self, symbol: Symbol) -> None:
        self._symbols[symbol.name] = symbol

    def resolve(self, name: str) -> Symbol | None:
        if name in self._symbols:
            return self._symbols[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None


#: Single source of truth for every built-in bare name. To add one, append
#: an entry here — nothing else in the analyzer needs to change.
BUILTIN_VARIABLES: list[VariableSymbol] = [
    VariableSymbol(name="free_space", type=Type.SIZE),
]

#: Single source of truth for every built-in callable. To add one, append an
#: entry here — the analyzer's CallExpr handling is written generically
#: against whatever FunctionSymbol it resolves, not hardcoded to `exists`.
BUILTIN_FUNCTIONS: list[FunctionSymbol] = [
    FunctionSymbol(name="exists", param_types=[Type.PATH], return_type=Type.BOOL),
]


def build_global_scope() -> Scope:
    """Construct the top-level scope, pre-populated with every built-in."""
    scope = Scope()
    for variable in BUILTIN_VARIABLES:
        scope.define(variable)
    for function in BUILTIN_FUNCTIONS:
        scope.define(function)
    return scope
