from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from minibook_lexer import LexError, NEWLINE, lex
from minibook_parser import ParseError, parse_tokens


def print_parse_tree(root: dict) -> None:
    """Print the tree as JSON. Iterate over the list of long books and props using a stack."""
    stack = [(root, 0, "")]
    while stack:
        node, depth, comma = stack.pop()
        indent = "  " * min(depth, 24)  # In the long list, only the output spaces are restricted.
        if node is None:
            print(indent + "]}" + comma)
        elif "children" not in node:
            print(indent + json.dumps(node, ensure_ascii=False) + comma)
        else:
            fields = {key: value for key, value in node.items() if key != "children"}
            header = json.dumps(fields, ensure_ascii=False)
            print(indent + header[:-1] + ', "children": [')
            stack.append((None, depth, comma))  # Print all the children and then close the parentheses.
            children = node["children"]
            for i in reversed(range(len(children))):
                separator = "," if i + 1 < len(children) else ""
                stack.append((children[i], depth + 1, separator))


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

    if args.phase == "parse":
        print_parse_tree(parse_tree)
        return 0

    # Only load the subsequent module when that step is selected.
    try:
        from minibook_semantic import SemanticError, analyze_parse_tree
        if args.phase == "ir":
            from minibook_ir import build_ast
    except ImportError as error:
        print(f"cannot run --phase {args.phase}: {error}", file=sys.stderr)
        return 1

    try:
        analyzed_tree, symtab = analyze_parse_tree(parse_tree, filename)
        
        if args.phase == "ir":
            output = build_ast(analyzed_tree, symtab)
        else:
            output = {
                "symbol_table": {
                    name: asdict(symbol) for name, symbol in symtab.symbols.items()
                }
            }
    except SemanticError as error:
        print(error, file=sys.stderr)
        return 2

    output_dir = (path.parent / ".." / ".." / "JSON_outputs").resolve()
    output_dir.mkdir(parents=True, exist_ok=True) # if there is no "JSON_outputs" folder.

    output_path = output_dir / path.with_suffix(".json").name

    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
