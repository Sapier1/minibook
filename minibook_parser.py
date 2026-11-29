from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Union

from minibook_lexer import LexError, NEWLINE, Token, lex


class ParseError(ValueError):
    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        self.filename, self.line, self.column, self.code = filename, line, column, code
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")


@dataclass(frozen=True)
class CategoryNode:
    name: str
    parent: str | None
    title: str | None
    declarations: list[CategoryNode | BookNode]
    line: int
    column: int


@dataclass(frozen=True)
class BookNode:
    name: str
    category: str | None
    title: str | None
    authors: list[str]
    published: str | None
    line: int
    column: int


DeclNode = Union["CatalogNode", CategoryNode, BookNode]


@dataclass(frozen=True)
class CatalogNode:
    name: str | None = None
    declarations: list[CategoryNode | BookNode] = field(default_factory=list)
    line: int = 0
    column: int = 0


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str  # "catalog" | "category" | "book"
    node: DeclNode
    line: int
    column: int
    scope: str | None = None


@dataclass
class SymbolTable:
    symbols: dict[str, Symbol] = field(default_factory=dict)

    def define(self, symbol: Symbol, filename: str) -> None:
        if symbol.name in self.symbols:
            prev = self.symbols[symbol.name]
            raise ParseError(
                filename, symbol.line, symbol.column, "SYM001",
                f"duplicate {symbol.kind} identifier {symbol.name!r} "
                f"(previously declared as {prev.kind} at {prev.line}:{prev.column})",
            )
        self.symbols[symbol.name] = symbol

    def lookup(self, name: str) -> Symbol | None:
        return self.symbols.get(name)


class Parser:
    def __init__(self, tokens: list[Token], filename: str = "<input>"):
        self.tokens = tokens
        self.filename = filename
        self.pos = 0
        self.symtab = SymbolTable()

    def _peek(self, offset: int = 0) -> Token | None:
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else None

    def _match(self, kind: str) -> Token | None:
        tok = self._peek()
        if tok is not None and tok.kind == kind:
            self.pos += 1
            return tok
        return None

    def _expect(self, kind: str, description: str | None = None) -> Token:
        tok = self._peek()
        expected = description or f"{kind!r}"
        if tok is None:
            last = self.tokens[-1] if self.tokens else None
            line, col = (last.line, last.column + len(last.text)) if last else (1, 1)
            raise ParseError(self.filename, line, col, "PAR002", f"expected {expected}, got end of input")
        if tok.kind != kind:
            raise ParseError(self.filename, tok.line, tok.column, "PAR001",
                             f"expected {expected}, got {tok.kind!r} ({tok.text!r})")
        self.pos += 1
        return tok

    def _parse_prop(self, value_kind: str, description: str) -> Token:
        self.pos += 1
        self._expect(":", "':'")
        val = self._expect(value_kind, description)
        self._expect(";", "';'")
        return val

    def _parse_header_under(self, name_tok: Token, current: str | None, label: str) -> str | None:
        if self._match("under") is None:
            return current
        if current is not None:
            raise ParseError(
                self.filename, name_tok.line, name_tok.column, "PAR003",
                f"duplicate 'under' specification for {name_tok.text!r} (already inside {current!r})",
            )
        return self._expect("ID", label).text

    def _register(self, name_tok: Token, kind: str, node: DeclNode, scope: str | None) -> None:
        self.symtab.define(Symbol(name_tok.text, kind, node, name_tok.line, name_tok.column, scope), self.filename)

    def parse(self) -> tuple[CatalogNode, SymbolTable]:
        catalog = self._parse_catalog()
        if (extra := self._peek()) is not None:
            raise ParseError(self.filename, extra.line, extra.column, "PAR001",
                             f"unexpected trailing token {extra.text!r} after catalog block")
        return catalog, self.symtab

    def _parse_catalog(self) -> CatalogNode:
        kw = self._expect("catalog", "'catalog'")
        name_tok = self._match("ID")
        self._expect("{", "'{'")

        catalog_name = name_tok.text if name_tok is not None else None
        node = CatalogNode(name=catalog_name, line=kw.line, column=kw.column)
        if name_tok is not None:
            self._register(name_tok, "catalog", node, scope=None)

        while (tok := self._peek()) is not None and tok.kind != "}":
            if tok.kind == "category":
                node.declarations.append(self._parse_category(scope=catalog_name))
            elif tok.kind == "book":
                node.declarations.append(self._parse_book(scope=catalog_name))
            else:
                raise ParseError(self.filename, tok.line, tok.column, "PAR001",
                                 f"expected 'category' or 'book' inside catalog, got {tok.text!r}")

        self._expect("}", "'}'")
        return node

    def _parse_category(self, scope: str | None, enclosing_category: str | None = None) -> CategoryNode:
        kw = self._expect("category", "'category'")
        name_tok = self._expect("ID", "category identifier")
        parent = self._parse_header_under(name_tok, enclosing_category, "parent category identifier")

        title: str | None = None
        declarations: list[CategoryNode | BookNode] = []

        # 'category CS;' 또는 'category AI under CS;' 처럼 본문 없이 세미콜론으로 끝나는 경우 지원
        if self._match(";") is None:
            self._expect("{", "'{' or ';'")
            while (tok := self._peek()) is not None and tok.kind != "}":
                if tok.kind == "title":
                    if title is not None:
                        raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'title' property")
                    title = self._parse_prop("STRING", "string literal").text[1:-1]
                elif tok.kind == "under":
                    if parent is not None:
                        raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'under' specification")
                    parent = self._parse_prop("ID", "parent category identifier").text
                elif tok.kind == "category":
                    declarations.append(self._parse_category(scope=name_tok.text, enclosing_category=name_tok.text))
                elif tok.kind == "book":
                    declarations.append(self._parse_book(scope=name_tok.text, enclosing_category=name_tok.text))
                else:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR001",
                                     f"unexpected token {tok.text!r} in category {name_tok.text!r}")
            self._expect("}", "'}'")

        node = CategoryNode(name_tok.text, parent, title, declarations, kw.line, kw.column)
        self._register(name_tok, "category", node, scope)
        return node

    def _parse_book(self, scope: str | None, enclosing_category: str | None = None) -> BookNode:
        kw = self._expect("book", "'book'")
        name_tok = self._expect("ID", "book identifier")
        category = self._parse_header_under(name_tok, enclosing_category, "category identifier")
        self._expect("{", "'{'")

        title: str | None = None
        authors: list[str] = []
        published: str | None = None

        while (tok := self._peek()) is not None and tok.kind != "}":
            if tok.kind == "title":
                if title is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'title' property")
                title = self._parse_prop("STRING", "string literal").text[1:-1]
            elif tok.kind == "author":
                authors.append(self._parse_prop("STRING", "string literal").text[1:-1])
            elif tok.kind == "published":
                if published is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'published' property")
                published = self._parse_prop("DATE", "date (YYYY-MM-DD)").text
            elif tok.kind in ("category", "under"):
                if category is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003",
                                     f"duplicate {tok.kind!r} specification")
                category = self._parse_prop("ID", "category identifier").text
            else:
                raise ParseError(self.filename, tok.line, tok.column, "PAR001",
                                 f"unexpected property {tok.text!r} in book {name_tok.text!r}")

        self._expect("}", "'}'")
        node = BookNode(name_tok.text, category, title, authors, published, kw.line, kw.column)
        self._register(name_tok, "book", node, scope)
        return node


def parse(source: str, filename: str = "<input>") -> tuple[CatalogNode, SymbolTable]:
    return Parser(lex(source, filename), filename).parse()


def main() -> int:
    cli = argparse.ArgumentParser(description="Parse a MiniBook file into AST and Symbol Table.")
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
        ast, symtab = parse(source, str(path))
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

    output = {
        "ast": asdict(ast),
        "symbol_table": {
            name: {"kind": sym.kind, "line": sym.line, "column": sym.column, "scope": sym.scope}
            for name, sym in symtab.symbols.items()
        },
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
