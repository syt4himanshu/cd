# AutoMac

AutoMac is a small, from-scratch compiler for a readable macOS automation DSL:
you write a `.amac` script describing a `task` (conditions, file actions like
`copy`/`move`/`open`, and `notify` calls), and the compiler is intended to run
it through the classic phases — lexer, parser, semantic analysis, IR,
codegen — ultimately emitting AppleScript executed via `osascript`. It's built
incrementally as an educational project: each compiler phase is its own
clearly-named module, and correctness/clarity are prioritized over cleverness.
See [docs/GRAMMAR.md](docs/GRAMMAR.md) for the full language grammar,
[docs/AST.md](docs/AST.md) for the AST produced by the parser,
[docs/SEMANTICS.md](docs/SEMANTICS.md) for the type system and rules
enforced by semantic analysis, and [docs/IR.md](docs/IR.md) for the
flat, target-neutral intermediate representation and the AST->IR lowering
pass.

Currently implemented: the lexer (`automac/lexer/`), the recursive-descent
parser (`automac/parser/`), semantic analysis (`automac/semantic/`), and IR
generation (`automac/ir/`), which together turn `.amac` source into a typed,
name-resolved, type-checked AST and then lower it into a flat instruction
list ready for a future backend. PowerShell and AppleScript codegen are
future milestones.

## Running tests

```
pip install -e .
pip install pytest
pytest
```

## Trying the CLI

```
python -m automac.cli run examples/01_backup.amac --tokens   # print the token stream
python -m automac.cli run examples/01_backup.amac --ast      # print the parsed AST
python -m automac.cli run examples/01_backup.amac --check    # lex + parse + semantic-check
python -m automac.cli run examples/01_backup.amac --ir        # lex + parse + check + lower to IR

python -m automac.cli run examples/06_bad_notify_type.amac --check   # prints a located error
```
