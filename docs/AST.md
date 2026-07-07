# AutoMac Abstract Syntax Tree

This document describes the AST node types produced by the parser
(`automac/parser/parser.py`) from the token stream (`docs/GRAMMAR.md`), and
shows a worked example. The node classes live in `automac/ast/nodes.py`.

## 1. Node Hierarchy

Every node is a dataclass that carries its source `line`/`column` (the
position of the token that started it), inherited from a common `Node`
base class. There are two roots below it:

```
Node
├── Program(tasks: list[Task])
├── Task(name: str, body: list[Stmt])
├── Stmt
│   ├── IfStmt(condition: Expr, then_body: list[Stmt], else_body: list[Stmt] | None)
│   ├── CopyStmt(src: Expr, dest: Expr)
│   ├── MoveStmt(src: Expr, dest: Expr)
│   ├── OpenStmt(target: Expr)
│   └── NotifyStmt(message: Expr)
└── Expr
    ├── BinaryExpr(op: str, left: Expr, right: Expr)   # "and" | "or" | ">" | "<" | "=="
    ├── UnaryExpr(op: str, operand: Expr)                # "not"
    ├── CallExpr(name: str, args: list[Expr])             # exists("path")
    ├── Identifier(name: str)                              # free_space, or any bare name
    └── Literal(value: object, kind: str)                   # kind: "string" | "number" | "size"
```

`Program` and `Task` are plain `Node` subclasses (not `Stmt`) since they
never appear inside a statement list — `Program` is only ever the root, and
`Task` only ever appears directly under `Program`.

## 2. Design Notes

- **Actions are distinct node types, not one generic `ActionStmt`.** Each of
  `copy`/`move`/`open`/`notify` has its own dataclass (`CopyStmt`,
  `MoveStmt`, `OpenStmt`, `NotifyStmt`) with exactly the fields that action
  needs (`copy`/`move` need `src`+`dest`; `open`/`notify` need one operand).
  This makes each action's shape self-documenting and lets later phases
  (codegen) pattern-match on concrete types instead of inspecting a generic
  node's `kind` field and a loosely-typed argument list.
- **`free_space` is an `Identifier`, not a zero-argument `CallExpr`.**
  Syntactically it's a bare name (no parentheses), so it parses through the
  same `identifier` grammar rule as any other bare name — the parser does
  not special-case it beyond mapping the `FREE_SPACE` keyword token to
  `Identifier(name="free_space")`.
- **`exists(...)` is a `CallExpr`, not a special "ExistsExpr" node.** The
  grammar only has one built-in call today, but modeling it as a general
  `CallExpr(name, args)` means adding a second built-in call later is a
  parser change only — no new AST node type required.
- **Comparisons don't chain.** `BinaryExpr` for `==`/`>`/`<` always has
  exactly one operator between two `primary` operands (see `comparison` in
  `docs/GRAMMAR.md`), so `a == b == c` is a syntax error, not a tree with
  three operands.
- **Parenthesized expressions leave no trace in the tree.** `(expr)` parses
  to whatever `expr` parses to — there is no `GroupExpr` wrapper node, since
  grouping only affects *parsing* (which operator picks up which operand),
  not the resulting tree shape.

## 3. Pretty-Printing

`automac.ast.pretty_print(node)` renders any node as an indented tree, used
by `automac run <script> --ast`. Each line shows the node type and source
location; scalar fields (strings, enums, `op` names) are inlined in
parentheses, and child nodes/statement lists are rendered as nested
sub-trees.

## 4. Worked Example

Source (`examples/01_backup.amac`):

```
task "backup photos":
    if exists("~/Pictures") and free_space > 5GB:
        copy "~/Pictures" to "~/Backup"
        notify "Backup complete"
    else:
        notify "Not enough space"
```

`automac run examples/01_backup.amac --ast` prints:

```
Program @2:1
  tasks:
    Task @2:1 (name='backup photos')
      body:
        IfStmt @3:5
          condition:
            BinaryExpr @3:29 (op='and')
              left:
                CallExpr @3:8 (name='exists')
                  args:
                    Literal @3:15 (value='~/Pictures', kind='string')
              right:
                BinaryExpr @3:44 (op='>')
                  left:
                    Identifier @3:33 (name='free_space')
                  right:
                    Literal @3:46 (value=5368709120.0, kind='size')
          then_body:
            CopyStmt @4:9
              src:
                Literal @4:14 (value='~/Pictures', kind='string')
              dest:
                Literal @4:30 (value='~/Backup', kind='string')
            NotifyStmt @5:9
              message:
                Literal @5:16 (value='Backup complete', kind='string')
          else_body:
            NotifyStmt @7:9
              message:
                Literal @7:16 (value='Not enough space', kind='string')
```

(Line numbers are offset by the leading `#` comment line at the top of the
file; `5GB` lexes to a `SIZE` literal whose value is already normalized to
bytes — `5 * 1024**3 = 5368709120.0` — by the lexer, per `docs/GRAMMAR.md`.
This is the actual output of `automac run examples/01_backup.amac --ast`.)
