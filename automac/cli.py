"""AutoMac command-line entry point.

Currently a stub: it can lex a ``.amac`` file and print its tokens via
``--tokens``, lex+parse it and print the resulting AST via ``--ast``,
lex+parse+semantically-analyze it via ``--check``, or lex+parse+check+lower
it to IR and print that via ``--ir``. Codegen is a later milestone and will
plug into the ``run`` subcommand once it's built.
"""

from __future__ import annotations

import argparse
import sys

from automac.ast import pretty_print
from automac.errors import AutoMacError
from automac.ir import lower_program, pretty_print as pretty_print_ir
from automac.lexer import tokenize
from automac.parser import parse_tokens
from automac.semantic import analyze_program


def _read_source(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="automac")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run an AutoMac script")
    run_parser.add_argument("script", help="Path to a .amac source file")
    run_parser.add_argument(
        "--tokens", action="store_true", help="Print the token stream and exit"
    )
    run_parser.add_argument(
        "--ast", action="store_true", help="Print the parsed AST and exit"
    )
    run_parser.add_argument(
        "--check",
        action="store_true",
        help="Run semantic analysis and print OK or the located errors, then exit",
    )
    run_parser.add_argument(
        "--ir", action="store_true", help="Lower to IR, print it, and exit"
    )
    run_parser.add_argument(
        "--verbose", action="store_true", help="Print extra diagnostic output"
    )

    args = parser.parse_args(argv)

    if args.command == "run":
        try:
            source = _read_source(args.script)
            tokens = tokenize(source)
        except AutoMacError as e:
            print(e.format(filename=args.script), file=sys.stderr)
            return 1
        except OSError as e:
            print(f"error: could not read {args.script}: {e}", file=sys.stderr)
            return 1

        if args.tokens:
            for token in tokens:
                print(token)
            return 0

        try:
            program = parse_tokens(tokens)
        except AutoMacError as e:
            print(e.format(filename=args.script), file=sys.stderr)
            return 1

        if args.ast:
            print(pretty_print(program))
            return 0

        if args.check or args.ir:
            errors = analyze_program(program)
            if errors:
                for error in errors:
                    print(error.format(filename=args.script), file=sys.stderr)
                return 1
            if args.check:
                print("OK")
                return 0
            if args.ir:
                ir_program = lower_program(program)
                print(pretty_print_ir(ir_program))
                return 0

        print(
            "automac: codegen is not implemented yet (this milestone covers "
            "the lexer, parser, semantic analysis, and IR generation). Use "
            "--tokens, --ast, --check, or --ir to inspect the compiler's "
            "intermediate output.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
