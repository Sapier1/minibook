from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Union

from minibook_lexer import LexError, NEWLINE, Token, lex


# 1. Error Definition

class ParseError(ValueError):
    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        self.filename = filename
        self.line = line
        self.column = column
        self.code = code
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")


# 2. AST (Abstract Syntax Tree) Nodes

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
    name: str
    declarations: list[CategoryNode | BookNode] = field(default_factory=list)
    line: int = 0
    column: int = 0


# 3. Symbol Table

@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str               # "catalog" | "category" | "book"
    node: DeclNode          # 대응하는 AST 노드 참조
    line: int
    column: int
    scope: str | None = None


@dataclass
class SymbolTable:
    symbols: dict[str, Symbol] = field(default_factory=dict)

    def define(self, symbol: Symbol, filename: str) -> None:
        """심볼을 등록하고, 동일 이름의 중복 선언이 있으면 즉시 에러를 발생시킵니다."""
        if symbol.name in self.symbols:
            prev = self.symbols[symbol.name]
            raise ParseError(
                filename,
                symbol.line,
                symbol.column,
                "SYM001",
                f"duplicate {symbol.kind} identifier {symbol.name!r} "
                f"(previously declared as {prev.kind} at {prev.line}:{prev.column})",
            )
        self.symbols[symbol.name] = symbol

    def lookup(self, name: str) -> Symbol | None:
        """식별자 이름으로 심볼 정보를 조회합니다 (Semantic Analysis 단계에서 활용)."""
        return self.symbols.get(name)


# 4. Recursive Descent Parser

class Parser:
    def __init__(self, tokens: list[Token], filename: str = "<input>"):
        self.tokens = tokens
        self.filename = filename
        self.pos = 0
        self.symtab = SymbolTable()

    # --- Token Navigation Helpers ---

    def _eof_position(self) -> tuple[int, int]:
        if not self.tokens:
            return (1, 1)
        last = self.tokens[-1]
        return (last.line, last.column + len(last.text))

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
            line, col = self._eof_position()
            raise ParseError(self.filename, line, col, "PAR002", f"expected {expected}, got end of input")
        if tok.kind != kind:
            raise ParseError(
                self.filename,
                tok.line,
                tok.column,
                "PAR001",
                f"expected {expected}, got {tok.kind!r} ({tok.text!r})",
            )
        self.pos += 1
        return tok

    @staticmethod
    def _unquote(string_token: Token) -> str:
        return string_token.text[1:-1]

    # --- Grammar Rules ---

    def parse(self) -> tuple[CatalogNode, SymbolTable]:
        """전체 토큰 스트림을 파싱하여 루트 AST와 채워진 SymbolTable을 반환합니다."""
        catalog = self._parse_catalog()

        extra = self._peek()
        if extra is not None:
            raise ParseError(
                self.filename,
                extra.line,
                extra.column,
                "PAR001",
                f"unexpected trailing token {extra.text!r} after catalog block",
            )
        return catalog, self.symtab

    def _parse_catalog(self) -> CatalogNode:
        kw = self._expect("catalog", "'catalog'")
        name_tok = self._expect("ID", "catalog identifier")
        self._expect("{", "'{'")

        node = CatalogNode(
            name=name_tok.text,
            line=kw.line,
            column=kw.column,
        )
        # 내부 선언을 파싱하기 전에 루트 catalog 심볼을 먼저 등록
        self.symtab.define(
            Symbol(
                name=node.name,
                kind="catalog",
                node=node,
                line=name_tok.line,
                column=name_tok.column,
                scope=None,
            ),
            self.filename,
        )

        while (tok := self._peek()) is not None and tok.kind != "}":
            if tok.kind == "category":
                node.declarations.append(self._parse_category(scope=name_tok.text))
            elif tok.kind == "book":
                node.declarations.append(self._parse_book(scope=name_tok.text))
            else:
                raise ParseError(
                    self.filename,
                    tok.line,
                    tok.column,
                    "PAR001",
                    f"expected 'category' or 'book' inside catalog, got {tok.text!r}",
                )

        self._expect("}", "'}'")
        return node

    def _parse_category(self, scope: str, enclosing_category: str | None = None) -> CategoryNode:
        kw = self._expect("category", "'category'")
        name_tok = self._expect("ID", "category identifier")

        parent: str | None = enclosing_category
        if self._match("under") is not None:
            if parent is not None:
                raise ParseError(
                    self.filename,
                    name_tok.line,
                    name_tok.column,
                    "PAR003",
                    f"duplicate 'under' specification for category {name_tok.text!r} (already nested inside {parent!r})",
                )
            parent = self._expect("ID", "parent category identifier").text

        self._expect("{", "'{'")

        title: str | None = None
        declarations: list[CategoryNode | BookNode] = []

        while (tok := self._peek()) is not None and tok.kind != "}":
            if tok.kind == "title":
                if title is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'title' property")
                self.pos += 1
                self._expect(":", "':'")
                title = self._unquote(self._expect("STRING", "string literal"))
                self._expect(";", "';'")
            elif tok.kind == "under":
                if parent is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'under' specification")
                self.pos += 1
                self._expect(":", "':'")
                parent = self._expect("ID", "parent category identifier").text
                self._expect(";", "';'")
            elif tok.kind == "category":
                declarations.append(self._parse_category(scope=name_tok.text, enclosing_category=name_tok.text))
            elif tok.kind == "book":
                declarations.append(self._parse_book(scope=name_tok.text, enclosing_category=name_tok.text))
            else:
                raise ParseError(
                    self.filename,
                    tok.line,
                    tok.column,
                    "PAR001",
                    f"unexpected token {tok.text!r} in category {name_tok.text!r}",
                )

        self._expect("}", "'}'")

        node = CategoryNode(
            name=name_tok.text,
            parent=parent,
            title=title,
            declarations=declarations,
            line=kw.line,
            column=kw.column,
        )
        self.symtab.define(
            Symbol(
                name=node.name,
                kind="category",
                node=node,
                line=name_tok.line,
                column=name_tok.column,
                scope=scope,
            ),
            self.filename,
        )
        return node

    def _parse_book(self, scope: str, enclosing_category: str | None = None) -> BookNode:
        kw = self._expect("book", "'book'")
        name_tok = self._expect("ID", "book identifier")

        category: str | None = enclosing_category
        if self._match("under") is not None:
            if category is not None:
                raise ParseError(
                    self.filename,
                    name_tok.line,
                    name_tok.column,
                    "PAR003",
                    f"duplicate 'under' specification for book {name_tok.text!r} (already nested inside {category!r})",
                )
            category = self._expect("ID", "category identifier").text

        self._expect("{", "'{'")

        title: str | None = None
        authors: list[str] = []
        published: str | None = None

        while (tok := self._peek()) is not None and tok.kind != "}":
            if tok.kind == "title":
                if title is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'title' property")
                self.pos += 1
                self._expect(":", "':'")
                title = self._unquote(self._expect("STRING", "string literal"))
                self._expect(";", "';'")
            elif tok.kind == "author":
                self.pos += 1
                self._expect(":", "':'")
                authors.append(self._unquote(self._expect("STRING", "string literal")))
                self._expect(";", "';'")
            elif tok.kind == "published":
                if published is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'published' property")
                self.pos += 1
                self._expect(":", "':'")
                published = self._expect("DATE", "date (YYYY-MM-DD)").text
                self._expect(";", "';'")
            elif tok.kind == "under":
                if category is not None:
                    raise ParseError(self.filename, tok.line, tok.column, "PAR003", "duplicate 'under' specification")
                self.pos += 1
                self._expect(":", "':'")
                category = self._expect("ID", "category identifier").text
                self._expect(";", "';'")
            else:
                raise ParseError(
                    self.filename,
                    tok.line,
                    tok.column,
                    "PAR001",
                    f"unexpected property {tok.text!r} in book {name_tok.text!r}",
                )

        self._expect("}", "'}'")

        node = BookNode(
            name=name_tok.text,
            category=category,
            title=title,
            authors=authors,
            published=published,
            line=kw.line,
            column=kw.column,
        )
        self.symtab.define(
            Symbol(
                name=node.name,
                kind="book",
                node=node,
                line=name_tok.line,
                column=name_tok.column,
                scope=scope,
            ),
            self.filename,
        )
        return node


def parse(source: str, filename: str = "<input>") -> tuple[CatalogNode, SymbolTable]:
    tokens = lex(source, filename)
    return Parser(tokens, filename).parse()

# 5. CLI Entrypoint

def main() -> int:
    cli = argparse.ArgumentParser(description="Parse a MiniBook file into AST and Symbol Table.")
    cli.add_argument("--phase", choices=["lex", "parse"], default="parse")
    cli.add_argument("source", type=Path)
    args = cli.parse_args()
    path: Path = args.source

    try:
        source = path.read_bytes().decode("utf-8")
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
            name: {
                "kind": sym.kind,
                "line": sym.line,
                "column": sym.column,
                "scope": sym.scope,
            }
            for name, sym in symtab.symbols.items()
        },
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
