""" LL(1) parser
Program      → CategoryDecl
CategoryDecl → category ID { Books }
Books        → BookDecl Books | ε
BookDecl     → book ID { Props }
Props        → Prop Props | ε
Prop         → title : STRING ; | author : STRING ; | published : DATE ;
"""

from minibook_errors import MiniBookError
from minibook_lexer import Token, lex

class ParseError(MiniBookError):
    pass

START = "Program"
EOF = "$"
EPSILON = "ε"

GRAMMAR = {
    "Program": [("CategoryDecl",)],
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

def parse_tokens(tokens: list[Token], filename: str = "<input>") -> dict:
    if tokens:
        last = tokens[-1]
        eof = Token(EOF, "", last.line, last.column + len(last.text))
    else:
        eof = Token(EOF, "", 1, 1)
        
    stream = iter(tokens)
    lookahead = next(stream, eof)

    root = {"symbol": START}
    stack = [{"symbol": EOF}, root]
    
    while stack[-1]["symbol"] != EOF:
        node = stack.pop()
        symbol = node["symbol"]

        if symbol not in GRAMMAR:
            if symbol != lookahead.kind:
                raise _unexpected(lookahead, [symbol], filename)
            
            node.update(text=lookahead.text, line=lookahead.line, column=lookahead.column)
            lookahead = next(stream, eof)
            continue

        row = PARSE_TABLE[symbol]
        rhs = row.get(lookahead.kind)
        
        if rhs is None:
            raise _unexpected(lookahead, row, filename)
        
        children = [{"symbol": child} for child in rhs]
        node["rule"] = f"{symbol} -> {' '.join(rhs) or EPSILON}"
        node["children"] = children or [{"symbol": EPSILON}]
        # If you push from the right, the leftmost child is processed first. ε does not push.
        stack.extend(reversed(children))

    if lookahead is not eof:
        raise _unexpected(lookahead, [EOF], filename)
    return root

def parse(source: str, filename: str = "<input>") -> dict:
    return parse_tokens(lex(source, filename), filename)