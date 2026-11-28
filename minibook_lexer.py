from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

KEYWORDS = {"catalog", "category", "under", "book", "title", "author", "published"}
PUNCTUATION = "{}:;"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DATE_CANDIDATE = re.compile(r"[0-9][A-Za-z0-9_-]*")
DATE_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")  # YYYY-MM-DD 2026-02-18 (o) but 2026-2-18 (x)
NEWLINE = re.compile(r"\r\n|\r|\n")
# r : Raw strings preserve backslashes for the regex engine.

class Token(NamedTuple):
    kind: str
    text: str
    line: int
    column: int

class LexError(ValueError):
    def __init__(self, filename, line, column, code, message):
        self.line, self.column, self.code = line, column, code
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")

"Find the position after the closing quote."
def _string_end(line, start, filename, row):
    pos = start + 1 
    
    while pos < len(line): # Scan to the end of the line.
        char = line[pos]
        
        if char == '"': # Check for the closing quote.
            return pos + 1  # Include the closing quote in the token.
        if char == "\\":  # \\ = \
            raise LexError(filename, row, pos + 1, "LEX003", "backslash is not allowed in string literals")
        
        elif ord(char) < 32:  # Check for control characters.
            raise LexError(filename, row, pos + 1, "LEX001", f"unexpected character {char!r}")
    
        pos += 1  # Move to the next character.
    raise LexError(filename, row, start + 1, "LEX002", "unterminated string literal")  # Report the missing closing quote.

"Preserve source text; use 1-based rows and columns, counting Unicode code points."
def lex(source: str, filename: str = "<input>") -> list[Token]:  # Convert source text into tokens.
    if source.startswith("\ufeff"):  # Check for a leading BOM.
        source = source[1:]  # Remove the BOM.
    
    tokens = []  # Collect tokens in source order.
    
    for row, line in enumerate(NEWLINE.split(source), 1):  # Split lines and number them from 1.
        pos = 0  # Start at the first character.
        
        while pos < len(line):  # Scan the remaining characters.
            start = pos
            char = line[pos]
            
            if char in " \t":  # Check for a space or tab.
                pos += 1
                continue  # Continue without creating a token.
            if char == '"':
                kind = "STRING"  # Set the string token kind.
                pos = _string_end(line, start, filename, row)
                
            elif char in PUNCTUATION:
                kind = char
                pos += 1
            elif (word := IDENTIFIER.match(line, pos)) is not None:
                text = word.group()
                kind = text if text in KEYWORDS else "ID"  # Distinguish keywords from identifiers.
                pos = word.end()
            elif (number := DATE_CANDIDATE.match(line, pos)) is not None:
                if not DATE_FORMAT.fullmatch(number.group()):
                    raise LexError(filename, row, start + 1, "LEX004", "expected date in YYYY-MM-DD form")  # Reject malformed dates.
                kind = "DATE"
                pos = number.end()
            else:
                raise LexError(filename, row, start + 1, "LEX001", f"unexpected character {char!r}")
            tokens.append(Token(kind, line[start:pos], row, start + 1))
   
    if not tokens:
        raise LexError(filename, 1, 1, "LEX005", "empty input")
    
    return tokens

"Read a file, print tokens, and return an exit code."
def main():
    cli = argparse.ArgumentParser(description="Print one MiniBook token per line.")  # Create the command-line parser.
    cli.add_argument("--phase", choices=["lex"], default="lex")  # Accept only the lex phase.
    cli.add_argument("source", type=Path)  # Require a source file path.
    path = cli.parse_args().source  # Parse arguments and get the path.
    
    try:  # Handle file, encoding, and lexer errors.
        source = path.read_bytes().decode("utf-8")  # Decode UTF-8 while preserving line endings.
        tokens = lex(source, str(path))  # Tokenize the source.
    except UnicodeDecodeError as error:  # Handle invalid UTF-8.
        prefix = error.object[:error.start].decode("utf-8-sig")  # Decode the valid prefix and strip its BOM.
        lines = NEWLINE.split(prefix)  # Split the prefix to locate the error.
        print(LexError(path, len(lines), len(lines[-1]) + 1, "LEX006", "invalid UTF-8"), file=sys.stderr)  # Report the encoding error.
        return 2  # Return failure.
    except OSError as error:  # Handle file access errors.
        print(f"{path}:1:1: error[IO001]: {error.strerror}", file=sys.stderr)
        return 2
    except LexError as error:
        print(error, file=sys.stderr)
        return 2
    
    for token in tokens:  # Visit tokens in source order.
        print(json.dumps(token._asdict(), ensure_ascii=False))  # Print one JSON object per line; preserve Unicode.
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
