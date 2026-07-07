"""The static type system used by semantic analysis (Phase 5).

Every AutoMac expression is assigned exactly one of these types by the
analyzer before any of the language's type rules (comparison compatibility,
boolean-operand requirements, action-argument types, ...) can be checked.

Design decision — PATH is not a type any expression is ever *inferred* as.
The lexer already decided (see ``docs/GRAMMAR.md``) that a "path" has no
distinct token: it's always written as a plain ``STRING`` literal, and
whether a given string's *contents* looks like a real filesystem path is
left as a runtime/lint concern, not a static one. Semantic analysis carries
that decision forward: ``Type.PATH`` exists only as a *requirement* that
action arguments (``copy``/``move``/``open`` targets, ``exists(...)``'s
argument) declare — "this position needs something path-like" — and it is
satisfied by any expression of type ``STRING``. See ``docs/SEMANTICS.md``
for the full rationale and the alternative that was rejected (a distinct
PATH type with its own literal syntax).
"""

from __future__ import annotations

from enum import Enum, auto


class Type(Enum):
    STRING = auto()
    NUMBER = auto()
    SIZE = auto()
    BOOL = auto()
    PATH = auto()

    #: Internal sentinel only — never a real expression's inferred type.
    #: Returned in place of a type when a sub-expression already produced a
    #: SemanticError, so callers can propagate "something's wrong here"
    #: upward without re-reporting it at every enclosing node. See
    #: `accepts()` and docs/SEMANTICS.md's "error accumulation" section.
    ERROR = auto()


#: Types that support ordering (`<`, `>`). STRING deliberately excluded —
#: AutoMac doesn't define a string ordering, so `"a" < "b"` is a semantic
#: error even though `"a" == "b"` is fine.
ORDERABLE_TYPES = (Type.NUMBER, Type.SIZE)


def accepts(required: Type, actual: Type) -> bool:
    """Whether a value of type `actual` may be used where `required` is expected.

    `Type.ERROR` always satisfies any requirement (and any requirement is
    satisfied by it) — once something has already been reported as wrong,
    we don't want a second, redundant diagnostic every place its result
    flows into.
    """
    if actual is Type.ERROR or required is Type.ERROR:
        return True
    if required is Type.PATH:
        return actual is Type.STRING
    return required == actual
