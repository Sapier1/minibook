""" LL(1) parser
Program      → CategoryDecl Categories
Categories   → CategoryDecl Categories | ε
CategoryDecl → category ID { Books }
Books        → BookDecl Books | ε
BookDecl     → book ID { Props }
Props        → Prop Props | ε
Prop         → title : STRING ; | author : STRING ; | published : DATE ;
"""

from minibook_errors import MiniBookError
from minibook_lexer import KEYWORDS, PUNCTUATION, Token, lex

class ParseError(MiniBookError):
    """The location and code refer to the first syntax error."""

    additional_errors: tuple["ParseError", ...] = ()

    def __str__(self):
        lines = [super().__str__()]
        lines.extend(str(error) for error in self.additional_errors)
        return "\n".join(lines)

START = "Program"
EOF = "$"
EPSILON = "ε"

GRAMMAR = {
    "Program": [("CategoryDecl", "Categories")],
    "Categories": [("CategoryDecl", "Categories"), ()],
    "CategoryDecl": [("category", "ID", "{", "Books", "}")],
    "Books": [("BookDecl", "Books"), ()],
    "BookDecl": [("book", "ID", "{", "Props", "}")],
    "Props": [("Prop", "Props"), ()],
    "Prop": [
        ("title", ":", "STRING", ";"),
        ("author", ":", "STRING", ";"),
        ("published", ":", "DATE", ";"),
    ],
}

def first_of(sequence, first):
    result = set()
    
    for symbol in sequence:
        starts = first.get(symbol, {symbol})
        result.update(starts - {EPSILON})
        
        if EPSILON not in starts:
            return result
        
    result.add(EPSILON)
    
    return result

def compute_first(grammar):
    first = {symbol: set() for symbol in grammar}
    changed = True
    
    while changed:
        changed = False
        for lhs, alternatives in grammar.items():
            for rhs in alternatives:
                new = first_of(rhs, first) - first[lhs]
                
                if new:
                    first[lhs].update(new)
                    changed = True
                    
    return first

def compute_follow(grammar, first, start):
    follow = {symbol: set() for symbol in grammar}
    follow[start].add(EOF)
    changed = True
    
    while changed:
        changed = False
        
        for lhs, alternatives in grammar.items():
            for rhs in alternatives:
                for i, symbol in enumerate(rhs):
                    if symbol not in grammar:
                        continue
                    
                    suffix_first = first_of(rhs[i + 1:], first)
                    candidates = suffix_first - {EPSILON}
                    
                    if EPSILON in suffix_first:
                        candidates.update(follow[lhs])
                        
                    new = candidates - follow[symbol]
                    
                    if new:
                        follow[symbol].update(new)
                        changed = True
    return follow


def build_table(grammar, first, follow):
    table = {symbol: {} for symbol in grammar}
    for lhs, alternatives in grammar.items():
        for rhs in alternatives:
            starts = first_of(rhs, first)
            lookaheads = starts - {EPSILON}
            
            if EPSILON in starts:
                lookaheads.update(follow[lhs])
                
            for kind in lookaheads:
                if kind in table[lhs] and table[lhs][kind] != rhs:
                    raise ValueError(f"LL(1) conflict in M[{lhs}, {kind}]")
                
                table[lhs][kind] = rhs
                
    return table

FIRST = compute_first(GRAMMAR)
FOLLOW = compute_follow(GRAMMAR, FIRST, START)
PARSE_TABLE = build_table(GRAMMAR, FIRST, FOLLOW)

def _unexpected(token, expected, filename):
    wanted = " or ".join("end of input" if k == EOF else repr(k) for k in sorted(expected))
    
    if token.kind == EOF:
        return ParseError(filename, token.line, token.column, "PAR002", f"expected {wanted}, got end of input")
    
    return ParseError(filename, token.line, token.column, "PAR001", f"expected {wanted}, got {token.kind!r} ({token.text!r})")


"""Panic mode Recovery"""
def _recover(stack, tokens, index):
    while index < len(tokens):
        kind = tokens[index].kind

        if kind in KEYWORDS or kind in PUNCTUATION:
            for level in range(len(stack) - 1, -1, -1):
                symbol = stack[level]["symbol"]

                # Return to the grammar position that can handle this token.
                expected = PARSE_TABLE.get(symbol, (symbol,))
                if kind in expected:
                    del stack[level + 1:]
                    return index

                # It even consumes asemicolon to end a malformed phrase.
                if kind == ";" and symbol in ("Props", "Books"):
                    del stack[level + 1:]
                    return index + 1

        index += 1

    return index

def parse_tokens(tokens: list[Token], filename: str = "<input>") -> dict:
    if tokens:
        last = tokens[-1]
        eof = Token(EOF, "", last.line, last.column + len(last.text))
    else:
        eof = Token(EOF, "", 1, 1)
        
    index = 0
    errors = []
    root = {"symbol": START}
    stack = [{"symbol": EOF}, root]

    while stack:
        lookahead = tokens[index] if index < len(tokens) else eof
        node = stack[-1]
        symbol = node["symbol"]

        if symbol not in GRAMMAR:
            if symbol == lookahead.kind and (symbol != EOF or lookahead is eof):
                stack.pop()
                node.update(text=lookahead.text, line=lookahead.line, column=lookahead.column)
                index += 1
                continue
            expected = (symbol,)
        else:
            row = PARSE_TABLE[symbol]
            rhs = row.get(lookahead.kind)

            if rhs is not None:
                stack.pop()
                children = [{"symbol": child} for child in rhs]
                node["rule"] = f"{symbol} -> {' '.join(rhs) or EPSILON}"
                node["children"] = children or [{"symbol": EPSILON}]
                stack.extend(reversed(children))
                continue
            expected = row

        errors.append(_unexpected(lookahead, expected, filename))
        if lookahead is eof:
            break
        index = _recover(stack, tokens, index)

    if errors:
        first = errors[0]
        first.additional_errors = tuple(errors[1:])
        raise first
    return root

def parse(source: str, filename: str = "<input>") -> dict:
    return parse_tokens(lex(source, filename), filename)