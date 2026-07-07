# CONTEXT
Continue the AutoMac compiler (cloned fresh onto macOS). Phases 1–7 are complete
and tested: lexer → tokens; recursive-descent parser → typed AST; semantic
analysis → type-checked AST (accumulates errors, Type.ERROR sentinel); and a
FLAT, TARGET-NEUTRAL IR (labels + JumpIfFalse/Jump for control flow, sizes
normalized to bytes, Operands = Const/BuiltinVar/BuiltinCall/Compare/BoolOp).
The IR was designed for pluggable backends; this milestone implements the FIRST
and primary backend: AppleScript, which runs natively on this Mac via osascript.

First, confirm the environment: run `python -m pytest -v` and confirm phases 1–7
pass on macOS before writing new code. Report the result.

Work in a reviewable increment: complete ONLY Phase 8 below, then stop and
summarize. Do NOT wire up execution/osascript yet — that is the next milestone.

# THIS MILESTONE — Phase 8: Code Generation (AppleScript backend)

## Files to create
automac/
  codegen/
    __init__.py
    backend.py          # abstract Backend interface (so pluggability is real)
    applescript.py      # AppleScript backend consuming the IR
tests/
  test_codegen.py
docs/
  CODEGEN.md            # documents the backend interface + AppleScript mapping

## Backend interface (backend.py)
Define an abstract base class (ABC) Backend with a clear contract, e.g.:
  - name: str
  - generate(program: IRProgram) -> str      # returns target source as text
This is what makes "pluggable" a demonstrated fact: applescript.py is one
implementation; a future PowerShellBackend would be another. Document the
contract.

## AppleScript backend (applescript.py)
Walk the IR and emit valid AppleScript text. Mapping (document all in CODEGEN.md):
  - Notify(msg)      -> `display notification "<msg>"`
  - Copy(src,dest)   -> shell out via `do shell script "cp -R ..."` (quote/escape
                        paths safely) OR Finder copy — pick one, document why
  - Move(src,dest)   -> `do shell script "mv ..."` (safely quoted)
  - Open(target)     -> `do shell script "open ..."` or `tell application ...`
  - free_space       -> AppleScript/shell to get free bytes on the boot volume
  - exists(path)     -> test path existence (e.g. `do shell script "test -e ..."`)
  - Compare / BoolOp -> AppleScript boolean expressions with correct precedence
  - Label/JumpIfFalse/Jump -> AppleScript has no goto: re-structure the linear IR
    back into if/else blocks for emission. Document this "re-structuring"
    approach clearly — it's the interesting codegen challenge here.

CRITICAL — safety/correctness:
  - Escape ALL user strings/paths before embedding in AppleScript or shell
    commands (quotes, backslashes, spaces). Document the escaping strategy.
    Never build a shell command via naive string concatenation of raw input.
  - Sizes are already normalized to bytes in the IR — compare against those.

## CLI
Add a `--emit` flag to `run`: lex → parse → check → lower → generate AppleScript
and print it to stdout (do NOT execute it yet). Keep --tokens/--ast/--check/--ir.

# QUALITY BAR
- Type hints, docstrings on each module's pipeline role.
- tests/test_codegen.py: generate AppleScript for examples 01 & 02; assert the
  output contains the expected display notification / shell calls; assert
  strings with spaces/quotes are properly escaped (feed a tricky path and check
  it's not naively concatenated); assert an if/else reconstructs to nested
  AppleScript correctly.
- docs/CODEGEN.md: the backend interface, the full IR→AppleScript mapping table,
  the escaping strategy, and the label→if/else re-structuring explanation.
- Update README.

# WHEN DONE
1. Show backend.py and applescript.py
2. Run `automac run examples/01_backup.amac --emit` and show the generated
   AppleScript
3. Run full pytest, show it passes
4. 3-bullet summary + state Prompt 6 covers Phase 9 (execute via osascript with
   --run and a --compile-only safety flag) and Phase 10 (--verbose all-phases
   view, tests, README/demo packaging)
Then STOP and wait for review.

Here are the remaining prompts — **6 and 7** — so you have the full runway. This is the last of the build; after these, the compiler is complete end-to-end and demo-ready.

I split the original "Phase 9 + 10" into two prompts because execution (running generated code on your Mac) and polish/packaging are genuinely different concerns, and execution has a safety dimension that deserves its own focused review.

---

## Prompt 6 of 7 — Phase 9: Execution via osascript

````text
# CONTEXT
Continue the AutoMac compiler on macOS. Phases 1–8 complete and tested:
lexer → parser → semantic analysis → target-neutral IR → AppleScript codegen
(Backend ABC + AppleScriptBackend; `--emit` prints generated AppleScript;
strings/paths are safely escaped; linear IR is re-structured back into nested
if/else for AppleScript).

Work in a reviewable increment: complete ONLY Phase 9 below, then stop and
summarize. Do NOT do final packaging/README polish yet — that is the last
milestone.

# THIS MILESTONE — Phase 9: Execution & Runtime Integration
Make `automac run script.amac` actually execute the generated AppleScript on
this Mac via osascript, safely and with good diagnostics.

## Files to create / update
automac/
  runtime/
    __init__.py
    executor.py         # runs generated AppleScript via osascript
tests/
  test_executor.py
docs/
  RUNTIME.md            # documents execution model + safety design

## Executor (executor.py)
- Take generated AppleScript text and run it via `osascript`, using
  subprocess with a LIST of args (never shell=True, never string-built commands).
- Prefer piping the script via stdin (`osascript -` ) or a temp .scpt file —
  pick one, document why. Clean up any temp file afterward.
- Capture stdout, stderr, and the return code. On failure, surface a clear,
  located AutoMac-style error (which task failed, osascript's stderr) rather
  than a raw traceback.
- Add a timeout so a hung script can't block forever; document the default.

## Safety model (this is important — document all in RUNTIME.md)
- This phase runs REAL side effects on the user's machine (copies/moves files,
  opens apps, posts notifications). Treat that seriously.
- `automac run script.amac` executes.
- Add `--compile-only` (alias for the existing --emit path): produce and print
  the AppleScript but DO NOT run it. This is the safe-inspection default story.
- Add a `--dry-run` flag: print exactly what WOULD be executed (the generated
  AppleScript + a plain-English summary of each action) without running it.
- Consider a confirmation prompt before executing destructive actions
  (copy/move) unless a `--yes` flag is passed — implement and document your
  choice.

## CLI (final shape of `run`)
  automac run script.amac                 # compile + execute
  automac run script.amac --dry-run       # show what would happen, don't run
  automac run script.amac --compile-only  # emit AppleScript only (no run)
  automac run script.amac --yes           # skip confirmation for destructive ops
Keep all inspection flags working: --tokens --ast --check --ir --emit.

# QUALITY BAR
- Type hints, docstrings on pipeline role.
- tests/test_executor.py: these must NOT perform real destructive file ops.
  Test a safe end-to-end (e.g. a notify-only script), and MOCK subprocess for
  the copy/move cases to assert the executor calls osascript with the right
  args (list form, no shell=True) and handles non-zero return codes. Test that
  --dry-run / --compile-only never invoke subprocess at all.
- docs/RUNTIME.md: execution model, temp-file/stdin choice, timeout,
  confirmation flow, and an explicit "this runs real side effects" safety note.
- Update README.

# WHEN DONE
1. Show executor.py and the updated run command in cli.py
2. Demo (safe): create examples/notify_only.amac (just a notify), run it for
   real, and show the macOS notification fired
3. Demo (safe): run example 01 with --dry-run and show the plan output
4. Run full pytest, show it passes (and that tests mock destructive ops)
5. 3-bullet summary + state that Prompt 7 (final) covers Phase 10: a --verbose
   all-phases view, full test/README/demo packaging, and install polish
Then STOP and wait for review.
````

**Architect's note:** the safety model here isn't busywork — it's the difference between a project that looks thoughtfully engineered and one that looks like a student toy. A compiler whose output *runs real file operations* should obviously default to letting you inspect before executing. `--dry-run` and the confirm-before-destructive flow are exactly what a reviewer hopes to see, and they're a strong talking point ("I treated codegen output as untrusted side effects"). The testing constraint matters too: **your test suite must never actually `cp -R` or `mv` real files** — mock `subprocess` for those, or a bad test run could move things on your Mac.

---

## Prompt 7 of 7 — Phase 10: All-Phases View, Testing & Demo Packaging

````text
# CONTEXT
Final milestone for the AutoMac compiler on macOS. Phases 1–9 complete and
tested: full pipeline lexer → parser → semantic → IR → AppleScript codegen →
execution via osascript, with --dry-run/--compile-only/--yes safety flags and
mocked destructive tests.

This is the polish + packaging milestone. Complete everything below, then give
a final project summary.

# THIS MILESTONE — Phase 10: Verbose View, Testing, Docs, Packaging

## 1. `--verbose` all-phases view (the demo centerpiece)
Add a `--verbose` (or `--explain`) flag to `run` that prints EACH compiler phase's
output in sequence for one input program, clearly sectioned:
  === SOURCE ===
  === TOKENS ===        (from lexer)
  === AST ===           (pretty tree)
  === SEMANTIC ===      (types resolved / "OK")
  === IR ===            (pretty pseudo-assembly)
  === APPLESCRIPT ===   (generated target code)
Use light terminal color/section headers for readability (degrade gracefully if
not a TTY / NO_COLOR set). This single command tells the whole compiler story —
it's what you'd screenshot or screen-record for the portfolio.

## 2. Test suite consolidation
- Ensure every phase has tests; add any missing edge cases.
- Add at least 2 END-TO-END tests: source string → final AppleScript (asserting
  on generated output, not executing).
- Add a test that runs EVERY examples/*.amac through the appropriate phase and
  asserts the good ones succeed and the intentionally-bad ones fail at the
  CORRECT phase (03 at lexer, the semantic-bad ones at semantic).
- Report final test count and coverage of phases.

## 3. Documentation
- README.md: rewrite as a proper project front page —
  - one-line pitch + what it demonstrates (all classic compiler phases)
  - the DSL, with a syntax-highlighted example
  - architecture diagram/section: the phase pipeline and WHY the IR exists
    (front-end/back-end decoupling; note the pluggable-backend design with
    AppleScript as the implemented backend)
  - quickstart: install, run an example, the --verbose command
  - the interesting engineering bits: indentation lexing, precedence-correct
    recursive descent, error accumulation + Type.ERROR sentinel, IR
    linearization of control flow, AppleScript re-structuring (no goto), and
    the execution safety model
- Ensure docs/ (GRAMMAR, AST, SEMANTICS, IR, CODEGEN, RUNTIME) are consistent
  with the final code.
- Add docs/ARCHITECTURE.md tying all phases together as one narrative.

## 4. Packaging / install polish
- Finalize pyproject.toml so `pip install -e .` gives a working `automac`
  console-script entry point.
- Ensure `.gitignore` covers __pycache__, .venv, *.egg-info, .DS_Store, temp
  .scpt files.
- Add a short CONTRIBUTING or "how the codebase is organized" note mapping each
  directory to its compiler phase.

## 5. Demo assets
- Add examples/ that collectively exercise every feature.
- Add a `demo.sh` (or Makefile targets) that runs the --verbose view on a
  showcase script and a safe --dry-run, so anyone can see the compiler work in
  one command.
- In README, include a placeholder section for a GIF/screen recording of the
  --verbose output and a live notify demo.

# QUALITY BAR
- Everything runs on a clean clone: clone → pip install -e . → pytest → 
  automac run examples/01_backup.amac --verbose  all work with no manual steps.
- No dead code, no leftover TODOs from earlier phases; docstrings accurate.

# WHEN DONE
1. Run `automac run examples/01_backup.amac --verbose` and show the full
   all-phases output
2. Run the complete pytest suite and report the final count / all-pass
3. Show the final README.md
4. Give a FINAL project summary: what was built, which compiler-design
   fundamentals each phase demonstrates, and the 3–4 strongest talking points
   for a portfolio/interview
Then the project is complete.
````

**Architect's note:** the `--verbose` all-phases view is the single most valuable thing in this final prompt. A compiler's whole story — the same program flowing from raw text through tokens, tree, types, IR, and target code — is abstract until someone *sees* it happen in one screen. That's your screen-recording, your README hero image, your "let me show you how it works" in an interview. Everything else in Phase 10 is important hygiene; that one flag is what makes the project *land*.

---

That's the complete arc — 7 prompts, 10 phases, front-end through execution. A couple of closing thoughts for you as the person driving this:

The strongest interview narrative you now have isn't "I built a compiler" — lots of people do a calculator. It's **"I built a DSL that compiles to real OS automation, with a target-neutral IR that decouples the language from the backend, and I treated the codegen output as untrusted side effects with a dry-run safety model."** That sentence hits language design, the core IR-decoupling principle, and engineering judgment about safety — three different kinds of competence.

Keep the `--verbose` output and a screen-recording of a live `notify` firing on your Mac; those two artifacts sell the project faster than any amount of README prose. Good luck with the build — it's a genuinely well-scoped, well-architected project.