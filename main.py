from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from minibook_lexer import LexError, NEWLINE, lex
from minibook_parser import ParseError, parse_tokens


def main() -> int:
    """Read source, run the selected phase, and print JSON output."""
    cli = argparse.ArgumentParser(description="MiniBook Lexer and SLR(1) Parser.")
    cli.add_argument("--phase", choices=["lex", "parse"], default="parse")
    cli.add_argument("source", type=Path, help="source file path, or - for stdin")
    args = cli.parse_args()
    path = args.source

    try:
        raw = sys.stdin.buffer.read() if str(path) == "-" else path.read_bytes()
        source = raw.decode("utf-8")
        tokens = lex(source, str(path))

        if args.phase == "lex":
            for token in tokens:
                print(json.dumps(token._asdict(), ensure_ascii=False))
        else:
            parse_tree = parse_tokens(tokens, str(path))
            print(json.dumps(parse_tree, indent=2, ensure_ascii=False))

    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].decode("utf-8-sig")
        lines = NEWLINE.split(prefix)
        print(LexError(path, len(lines), len(lines[-1]) + 1,
                       "LEX006", "invalid UTF-8"), file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{path}:1:1: error[IO001]: {error.strerror}", file=sys.stderr)
        return 2
    except (LexError, ParseError) as error:
        print(error, file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())