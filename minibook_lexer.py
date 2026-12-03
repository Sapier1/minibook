from __future__ import annotations

import re
from typing import NamedTuple

from minibook_errors import MiniBookError

KEYWORDS = {"category", "book", "title", "author", "published"}
PUNCTUATION = "{}:;"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DATE_CANDIDATE = re.compile(r"[0-9][A-Za-z0-9_-]*")
DATE_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")  # YYYY-MM-DD 2026-02-18 (o) 2026-2-18 (x)
NEWLINE = re.compile(r"\r\n|\r|\n")
# r : Raw strings preserve backslashes for the regex engine.

class Token(NamedTuple):
    kind: str
    text: str
    line: int
    column: int

class LexError(MiniBookError):
    pass

def lex(source: str, filename: str) -> list[Token]:
    tokens = []
    
    for row, line in enumerate(NEWLINE.split(source.removeprefix("\ufeff")), 1):
        pos = 0
        
        while pos < len(line):
            start = pos
            char = line[pos]
            
            if char in " \t":
                pos += 1
                continue
            
            if char == '"':
                kind = "STRING"
                pos = _string_end(line, start, filename, row)
            elif char in PUNCTUATION:
                kind = char
                pos += 1
            elif (word := IDENTIFIER.match(line, pos)) is not None:
                text = word.group()
                kind = text if text in KEYWORDS else "ID"
                pos = word.end()
            elif (number := DATE_CANDIDATE.match(line, pos)) is not None:
                if not DATE_FORMAT.fullmatch(number.group()):
                    raise LexError(filename, row, start + 1, "LEX004", "expected date in YYYY-MM-DD form")
                kind = "DATE"
                pos = number.end()
            else:
                raise LexError(filename, row, pos + 1, "LEX001", f"unexpected character {char!r}")
            
            tokens.append(Token(kind, line[start:pos], row, start + 1))

    if not tokens:
        raise LexError(filename, 1, 1, "LEX005", "empty input")

    return tokens

def _string_end(line: str, start: int, filename: str, row: int) -> int:
    """Return the position after the closing quote on this line."""
    for pos in range(start + 1, len(line)):
        char = line[pos]
        
        if char == '"':
            return pos + 1
        if char == "\\":
            raise LexError(filename, row, pos + 1, "LEX003", "backslash is not allowed in string literals")
        if ord(char) < 32:
            raise LexError(filename, row, pos + 1, "LEX001", f"unexpected character {char!r}")
        
    raise LexError(filename, row, start + 1, "LEX002", "unterminated string literal")