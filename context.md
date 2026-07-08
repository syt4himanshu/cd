# AutoMac — Project Context

AutoMac is a from-scratch compiler built as an educational 7th-semester project to learn how real compilers work by building one end-to-end.

**Why it exists:** Studying compiler theory is abstract without implementation — AutoMac makes every phase tangible by targeting a domain that is immediately useful: automating macOS file tasks (backup, move, open, notify) through a clean, human-readable DSL.

**What it compiles:** `.amac` scripts that describe named `task` blocks containing file actions (`copy`, `move`, `open`, `notify`) and boolean conditionals (`if`/`else`) with built-ins like `exists()` and `free_space`.

**How it works:** Source text flows through five classic compiler phases — lexer → parser → semantic analysis → IR lowering → (future) code generation — each living in its own clearly-named Python module so the boundary between phases stays sharp.

**Lexer:** Tokenizes source into keywords, literals (`STRING`, `NUMBER`, `SIZE`), operators, and indentation tokens (`INDENT`/`DEDENT`) that drive the block structure.

**Parser:** A hand-written recursive-descent parser that consumes the token stream and builds a typed AST (dataclasses in `automac/ast/nodes.py`) matching the EBNF grammar in `docs/GRAMMAR.md`.

**Semantic Analysis:** Enforces the type system — checks that conditions are boolean, action arguments are the right types (paths vs. strings vs. sizes), and all identifiers are defined.

**IR Lowering:** Flattens the AST into a target-neutral instruction list (flat `ir_nodes`) that a future AppleScript or PowerShell backend can consume without re-traversing the tree.

**Design philosophy:** Correctness and clarity over cleverness — every decision (spaces-only indentation, keywords not identifiers, non-chaining comparisons) is documented in `docs/` with an explicit rationale so the project is as readable as the language it compiles.
