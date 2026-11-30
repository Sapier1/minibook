from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from minibook_lexer import LexError, NEWLINE, lex
from minibook_parser import ParseError, parse_tokens
from minibook_semantic import SemanticError, analyze_parse_tree


def main() -> int:
    """Read source, run the selected phase, and print JSON output."""
    cli = argparse.ArgumentParser(description="MiniBook compiler", allow_abbrev=False)
    cli.add_argument("--phase", choices=("lex", "parse", "sema", "ir"), required=True)
    cli.add_argument("source", type=Path, help="source file path, or - for stdin")
    args = cli.parse_args()
    path = args.source
    filename = str(path)

    try:
        raw = sys.stdin.buffer.read() if filename == "-" else path.read_bytes()
        source = raw.decode("utf-8")
        tokens = lex(source, filename)

        if args.phase == "lex":
            for token in tokens:
                print(json.dumps(token._asdict(), ensure_ascii=False))
            return 0

        parse_tree = parse_tokens(tokens, filename)
        if args.phase == "parse":
            print(json.dumps(parse_tree, indent=2, ensure_ascii=False))
            return 0

        ast, symtab = analyze_parse_tree(parse_tree, filename)
        if args.phase == "ir":
            print("IR phase is not implemented yet.", file=sys.stderr)
            return 1

        output = {
            "ast": asdict(ast),
            "symbol_table": {
                name: {"kind": sym.kind, "line": sym.node.line, "column": sym.node.column}
                for name, sym in symtab.symbols.items()
            }
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))

    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].decode("utf-8-sig")
        lines = NEWLINE.split(prefix)
        print(LexError(path, len(lines), len(lines[-1]) + 1,
                       "LEX006", "invalid UTF-8"), file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{path}:1:1: error[IO001]: {error.strerror}", file=sys.stderr)
        return 2
    except (LexError, ParseError, SemanticError) as error:
        print(error, file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
