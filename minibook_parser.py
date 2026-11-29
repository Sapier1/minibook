from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from minibook_lexer import LexError, NEWLINE, Token, lex

class ParseError(ValueError):
    """Syntax error raised when the input tokens do not match the grammar."""

    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")

# 1. Augmented Context-Free Grammar: (LHS, RHS_tuple)

GRAMMAR: list[tuple[str, tuple[str, ...]]] = [
    ("S'", ("Program",)),                                              # R0: Augmented start
    ("Program", ("catalog", "{", "DeclList", "}")),                    # R1
    ("Program", ("catalog", "{", "}")),                                # R2
    ("Program", ("catalog", "ID", "{", "DeclList", "}")),              # R3
    ("Program", ("catalog", "ID", "{", "}")),                          # R4
    ("DeclList", ("DeclList", "Decl")),                                # R5: Left-recursive
    ("DeclList", ("Decl",)),                                           # R6
    ("Decl", ("CategoryDecl",)),                                       # R7
    ("Decl", ("BookDecl",)),                                           # R8
    ("CategoryDecl", ("category", "ID", ";")),                         # R9
    ("CategoryDecl", ("category", "ID", "under", "ID", ";")),           # R10
    ("BookDecl", ("book", "ID", "{", "PropList", "}")),                # R11
    ("BookDecl", ("book", "ID", "{", "}")),                            # R12
    ("BookDecl", ("book", "ID", "under", "ID", "{", "PropList", "}")), # R13
    ("BookDecl", ("book", "ID", "under", "ID", "{", "}")),             # R14
    ("PropList", ("PropList", "Prop")),                                # R15: Left-recursive
    ("PropList", ("Prop",)),                                           # R16
    ("Prop", ("title", ":", "STRING", ";")),                           # R17
    ("Prop", ("author", ":", "STRING", ";")),                          # R18
    ("Prop", ("published", ":", "DATE", ";")),                         # R19
    ("Prop", ("category", ":", "ID", ";")),                            # R20
    ("Prop", ("under", ":", "ID", ";")),                               # R21
]

NONTERMINALS: set[str] = {lhs for lhs, _ in GRAMMAR}

# 2. LR(0) Item Set & SLR(1) Parsing Table Construction

def closure(items: set[tuple[int, int]]) -> frozenset[tuple[int, int]]:
    """Expand LR(0) items by adding A -> .gamma whenever B -> alpha .A beta is present."""
    result = set(items)
    added = True
    while added:
        added = False
        for prod_idx, dot in list(result):
            _, rhs = GRAMMAR[prod_idx]
            if dot < len(rhs) and rhs[dot] in NONTERMINALS:
                target = rhs[dot]
                for idx, (lhs, _) in enumerate(GRAMMAR):
                    if lhs == target and (idx, 0) not in result:
                        result.add((idx, 0))
                        added = True
    return frozenset(result)


def goto(state: frozenset[tuple[int, int]], symbol: str) -> frozenset[tuple[int, int]]:
    """Advance the dot over `symbol` for matching items and return their closure."""
    moved: set[tuple[int, int]] = set()
    for prod_idx, dot in state:
        _, rhs = GRAMMAR[prod_idx]
        if dot < len(rhs) and rhs[dot] == symbol:
            moved.add((prod_idx, dot + 1))
    return closure(moved)

def compute_first() -> dict[str, set[str]]:
    """Compute FIRST(X) sets for all nonterminals (grammar has no epsilon rules)."""
    first: dict[str, set[str]] = {nt: set() for nt in NONTERMINALS}
    changed = True
    while changed:
        changed = False
        for lhs, rhs in GRAMMAR:
            sym = rhs[0]
            terms = first[sym] if sym in NONTERMINALS else {sym}
            for t in terms:
                if t not in first[lhs]:
                    first[lhs].add(t)
                    changed = True
    return first

def compute_follow(first: dict[str, set[str]]) -> dict[str, set[str]]:
    """Compute FOLLOW(A) sets for all nonterminals to place SLR(1) reduce actions."""
    follow: dict[str, set[str]] = {nt: set() for nt in NONTERMINALS}
    follow["S'"].add("$")
    changed = True
    while changed:
        changed = False
        for lhs, rhs in GRAMMAR:
            for i, sym in enumerate(rhs):
                if sym not in NONTERMINALS:
                    continue
                if i + 1 < len(rhs):
                    nxt = rhs[i + 1]
                    terms = first[nxt] if nxt in NONTERMINALS else {nxt}
                else:
                    terms = follow[lhs]
                for t in terms:
                    if t not in follow[sym]:
                        follow[sym].add(t)
                        changed = True
    return follow

def build_slr_table() -> tuple[dict[tuple[int, str], tuple[str, int]], dict[tuple[int, str], int]]:
    """Build the LR(0) DFA states and fill the SLR(1) ACTION and GOTO tables."""
    start = closure({(0, 0)})
    states: list[frozenset[tuple[int, int]]] = [start]
    state_ids: dict[frozenset[tuple[int, int]], int] = {start: 0}
    action: dict[tuple[int, str], tuple[str, int]] = {}
    goto_table: dict[tuple[int, str], int] = {}

    idx = 0
    while idx < len(states):
        curr = states[idx]
        next_symbols: set[str] = set()
        for prod_idx, dot in curr:
            _, rhs = GRAMMAR[prod_idx]
            if dot < len(rhs):
                next_symbols.add(rhs[dot])

        for sym in sorted(next_symbols):
            nxt_state = goto(curr, sym)
            if nxt_state not in state_ids:
                state_ids[nxt_state] = len(states)
                states.append(nxt_state)
            dst = state_ids[nxt_state]
            if sym in NONTERMINALS:
                goto_table[(idx, sym)] = dst
            else:
                action[(idx, sym)] = ("shift", dst)
        idx += 1

    follow = compute_follow(compute_first())
    for s_id, state in enumerate(states):
        for prod_idx, dot in state:
            lhs, rhs = GRAMMAR[prod_idx]
            if dot == len(rhs):
                if prod_idx == 0:
                    action[(s_id, "$")] = ("accept", 0)
                else:
                    for term in follow[lhs]:
                        action[(s_id, term)] = ("reduce", prod_idx)

    return action, goto_table

ACTION_TABLE, GOTO_TABLE = build_slr_table()

# 3. Shift-Reduce LR Parser

def parse_tokens(tokens: list[Token], filename: str = "<input>") -> dict:
    """Run the SLR(1) shift-reduce algorithm and return the Parse Tree as a dict."""
    last = tokens[-1]
    stream = [*tokens, Token("$", "$", last.line, last.column + len(last.text))]

    state_stack: list[int] = [0]
    tree_stack: list[dict] = []
    pos = 0

    while True:
        state = state_stack[-1]
        tok = stream[pos]
        move = ACTION_TABLE.get((state, tok.kind))

        if move is None:
            expected = ", ".join(repr(sym) for (st, sym) in sorted(ACTION_TABLE) if st == state)
            if tok.kind == "$":
                raise ParseError(filename, tok.line, tok.column, "PAR002",
                                 f"expected {expected}, got end of input")
            raise ParseError(filename, tok.line, tok.column, "PAR001",
                             f"expected {expected}, got {tok.kind!r} ({tok.text!r})")

        kind, value = move
        if kind == "shift":
            state_stack.append(value)
            tree_stack.append({"symbol": tok.kind, "text": tok.text, "line": tok.line, "column": tok.column})
            pos += 1
        elif kind == "reduce":
            lhs, rhs = GRAMMAR[value]
            n = len(rhs)
            del state_stack[-n:]
            children = tree_stack[-n:]
            del tree_stack[-n:]

            state_stack.append(GOTO_TABLE[(state_stack[-1], lhs)])
            tree_stack.append({"symbol": lhs, "rule": f"{lhs} -> {' '.join(rhs)}", "children": children})
        elif kind == "accept":
            return tree_stack[-1]

def parse(source: str, filename: str = "<input>") -> dict:
    """Lex and parse MiniBook source text into a Parse Tree."""
    return parse_tokens(lex(source, filename), filename)

# 4. CLI Entrypoint

def main() -> int:
    """Read input file, run the requested phase, and print JSON output."""
    cli = argparse.ArgumentParser(description="MiniBook Lexer and SLR(1) Parser.")
    cli.add_argument("--phase", choices=["lex", "parse"], default="parse")
    cli.add_argument("source", type=Path)
    args = cli.parse_args()
    path: Path = args.source

    try:
        raw = sys.stdin.buffer.read() if str(path) == "-" else path.read_bytes()
        source = raw.decode("utf-8")
        if args.phase == "lex":
            for tok in lex(source, str(path)):
                print(json.dumps(tok._asdict(), ensure_ascii=False))
            return 0
        parse_tree = parse(source, str(path))
    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].decode("utf-8-sig")
        lines = NEWLINE.split(prefix)
        print(LexError(path, len(lines), len(lines[-1]) + 1, "LEX006", "invalid UTF-8"), file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{path}:1:1: error[IO001]: {error.strerror}", file=sys.stderr)
        return 2
    except (LexError, ParseError) as error:
        print(error, file=sys.stderr)
        return 2

    print(json.dumps(parse_tree, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
