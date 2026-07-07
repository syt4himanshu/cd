# AutoMac Language Grammar

This document is the formal specification of the AutoMac DSL: its complete
token vocabulary and its EBNF grammar. It describes the **full target
language** for the project, even though the compiler currently only
implements the lexer (tokenizer). The parser (a later milestone) will consume
this grammar directly.

## 1. Token List

### Keywords

Keywords are reserved words recognized directly by the lexer. They can never
be used as identifiers.

| Keyword       | Purpose                                   |
|---------------|--------------------------------------------|
| `task`        | begins a task block                        |
| `if`          | begins a conditional block                 |
| `else`        | begins the alternative branch of a conditional |
| `and`         | boolean AND operator                       |
| `or`          | boolean OR operator                        |
| `not`         | boolean NOT operator                       |
| `to`          | separates source/destination in `copy`/`move` |
| `copy`        | action: copy a file/folder                 |
| `move`        | action: move a file/folder                 |
| `open`        | action: open a file/folder/app             |
| `notify`      | action: show a system notification         |
| `exists`      | built-in query: does a path exist?         |
| `free_space`  | built-in query: free disk space (as a size)|

> **Design decision:** `copy`, `move`, `open`, `notify`, `exists`, and
> `free_space` are treated as *reserved keywords*, not ordinary identifiers
> resolved later during semantic analysis. AutoMac has no user-defined
> functions in its target feature set, so there is no ambiguity to resolve,
> and making them keywords lets the lexer catch typos (e.g. `noitfy`) as
> "unknown identifier" errors earlier, and lets the parser use simple
> keyword-driven dispatch instead of a symbol table lookup.

### Literals

| Token kind  | Example              | Notes                                             |
|-------------|-----------------------|----------------------------------------------------|
| `STRING`    | `"~/Pictures"`         | double-quoted only; supports `\"`, `\\`, `\n`, `\t` escapes |
| `NUMBER`    | `5`, `3.14`            | integer or decimal, no leading `+`/`-` (unary minus is an operator, handled by the parser) |
| `SIZE`      | `5GB`, `200MB`         | a `NUMBER` immediately followed (no whitespace) by a unit |

> **Design decision:** paths (e.g. `~/Pictures`, `~/Backup`) are **not** a
> distinct lexical token type. In every example in the spec, a path appears
> as the contents of a quoted `STRING`. Lexically a path is indistinguishable
> from any other string; recognizing "this string looks like a filesystem
> path" is a *semantic* concern (checked during semantic analysis, a later
> milestone), not a lexical one. This keeps the lexer's job purely
> syntactic.

> **Design decision:** recognized size units are exactly `KB`, `MB`, `GB`,
> `TB` (case-sensitive, uppercase). The unit must directly abut the digits
> with no space (`5GB`, not `5 GB`), so the lexer can greedily read digits
> and then check for a unit suffix without needing lookahead past
> whitespace. An uppercase-only unit avoids clashing with an identifier that
> happens to start with lowercase letters right after a number is not
> otherwise legal syntax anyway (numbers and identifiers can't run
> together), but uppercase is chosen to keep the accepted unit spelling
> unambiguous and matches the spec's own examples (`5GB`, `200MB`).

### Operators & Punctuation

| Token      | Symbol | Meaning                        |
|------------|--------|---------------------------------|
| `EQEQ`     | `==`   | equality comparison             |
| `GT`       | `>`    | greater-than comparison         |
| `LT`       | `<`    | less-than comparison            |
| `ASSIGN`   | `=`    | reserved for future assignment  |
| `COLON`    | `:`    | starts an indented block        |
| `LPAREN`   | `(`    | opens a call argument list      |
| `RPAREN`   | `)`    | closes a call argument list     |

> **Design decision:** only `==`, `>`, `<` are implemented in this
> milestone, matching the spec exactly. `<=`, `>=`, and `!=` are deliberately
> **not** included yet — they are natural extensions but were not asked for,
> so adding them now would be scope creep. They can be added later as a
> small, additive change to the lexer's operator table.

### Structural Tokens

| Token     | Meaning                                                        |
|-----------|-----------------------------------------------------------------|
| `NEWLINE` | end of a logical (non-blank, non-comment-only) source line     |
| `INDENT`  | indentation increased relative to the previous line             |
| `DEDENT`  | indentation decreased relative to the previous line              |
| `EOF`     | end of the token stream                                         |

### Identifiers & Comments

- `IDENTIFIER`: reserved for future milestones (e.g. variables); any
  lowercase/underscore word that is not a keyword lexes as `IDENTIFIER` so
  the lexer doesn't reject programs that a later milestone will accept.
- Comments start with `#` and run to the end of the line. They produce no
  token and do not affect indentation tracking — a comment-only line is
  treated exactly like a blank line.

> **Design decision:** indentation uses **spaces only**. A literal tab
> character anywhere in leading whitespace raises a `LexerError`. Mixing
> tabs and spaces is a classic source of "invisible" bugs in indentation-
> sensitive languages (Python itself struggled with this for years); banning
> tabs outright at the lexer level is simpler and safer than trying to define
> a tab-to-space equivalence.

## 2. EBNF Grammar

```ebnf
program        ::= { task_decl } ;

task_decl      ::= "task" STRING ":" NEWLINE INDENT stmt_list DEDENT ;

stmt_list      ::= statement { statement } ;

statement      ::= if_stmt
                  | action_stmt ;

if_stmt        ::= "if" expression ":" NEWLINE INDENT stmt_list DEDENT
                    [ "else" ":" NEWLINE INDENT stmt_list DEDENT ] ;

action_stmt    ::= copy_stmt | move_stmt | open_stmt | notify_stmt ;

copy_stmt      ::= "copy" expression "to" expression NEWLINE ;
move_stmt      ::= "move" expression "to" expression NEWLINE ;
open_stmt      ::= "open" expression NEWLINE ;
notify_stmt    ::= "notify" expression NEWLINE ;

expression     ::= or_expr ;
or_expr        ::= and_expr { "or" and_expr } ;
and_expr       ::= not_expr { "and" not_expr } ;
not_expr       ::= "not" not_expr
                  | comparison ;
comparison     ::= primary [ ("==" | ">" | "<") primary ] ;

primary        ::= STRING
                  | NUMBER
                  | SIZE
                  | "free_space"
                  | "exists" "(" expression ")"
                  | "(" expression ")" ;
```

Notes on the grammar:

- `comparison` is intentionally non-chaining (`a == b == c` is not legal) —
  each comparison produces a boolean, and there is no reason yet to support
  chained comparisons. This mirrors most C-family languages.
- `INDENT`/`DEDENT`/`NEWLINE` are *tokens*, not literal characters — they are
  produced by the lexer's indentation tracking (see `lexer.py`), so the
  grammar above operates on the token stream, not raw text.

## 3. Example Programs

### Example 1 — conditional backup (from the project spec)

```
task "backup photos":
    if exists("~/Pictures") and free_space > 5GB:
        copy "~/Pictures" to "~/Backup"
        notify "Backup complete"
    else:
        notify "Not enough space"
```

Demonstrates: a `task` block, an `if`/`else` with a compound boolean
condition (`and` of a call-like builtin and a comparison against a `SIZE`
literal), two actions in sequence, and one action in the `else` branch.

### Example 2 — simple unconditional actions

```
task "open project":
    open "~/Projects/automac"
    notify "Project opened"
```

Demonstrates: a task with no control flow at all — just a straight-line list
of actions. Shows that `if`/`else` is optional, not required, inside a task.

### Example 3 — nested conditions and `not`

```
task "clean downloads":
    if exists("~/Downloads") and not exists("~/Downloads/.lock"):
        move "~/Downloads/old_report.pdf" to "~/Archive"
        notify "Cleaned up downloads"
    else:
        notify "Downloads folder is locked or missing"
```

Demonstrates: `not` combined with `and`, and a `move` action. Also
demonstrates that boolean expressions can freely mix `exists(...)` calls.

### Example 4 — a size-only comparison, no boolean combination

```
task "check space":
    if free_space < 200MB:
        notify "Low disk space"
```

Demonstrates: an `if` with no `else` branch (legal — `else` is optional),
and a bare comparison (no `and`/`or`) between a builtin and a `SIZE`
literal.
