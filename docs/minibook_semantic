from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from minibook_lexer import LexError, NEWLINE, lex
from minibook_parser import ParseError, parse

class SemanticError(ValueError):
    """Semantic error raised when context-sensitive rules are violated."""

    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")

# 1. Abstract Syntax Tree (AST) & Symbol Table

@dataclass(frozen=True)
class CategoryNode:
    name: str
    parent: str | None
    line: int
    column: int

@dataclass(frozen=True)
class BookNode:
    name: str
    category: str | None
    title: str
    authors: list[str]
    published: str | None
    line: int
    column: int

@dataclass(frozen=True)
class CatalogNode:
    name: str | None
    categories: list[CategoryNode] = field(default_factory=list)
    books: list[BookNode] = field(default_factory=list)
    line: int = 1
    column: int = 1

@dataclass(frozen=True)
class Symbol:
    kind: str  # "catalog" | "category" | "book"
    node: CatalogNode | CategoryNode | BookNode

class SymbolTable:
    """Symbol table storing declared identifiers and supporting define/lookup."""

    def __init__(self) -> None:
        self.symbols: dict[str, Symbol] = {}

    def define(self, name: str, kind: str, node: CatalogNode | CategoryNode | BookNode) -> None:
        self.symbols[name] = Symbol(kind, node)

    def lookup(self, name: str) -> Symbol | None:
        return self.symbols.get(name)

# 2. Syntax-Directed Translation (SDT): Parse Tree -> AST + Symbol Table

def _flatten(node: dict) -> list[dict]:
    """Flatten left-recursive DeclList or PropList parse tree nodes into a list."""
    children = node["children"]
    if len(children) == 2:
        return [*_flatten(children[0]), children[1]]
    return [children[0]]

def _build_category(node: dict, symtab: SymbolTable) -> CategoryNode:
    """Synthesize a CategoryNode from CategoryDecl and record it in SymbolTable."""
    children = node["children"]
    kw_tok, id_tok = children[0], children[1]
    parent = children[3]["text"] if len(children) == 5 else None

    cat = CategoryNode(id_tok["text"], parent, kw_tok["line"], kw_tok["column"])
    symtab.define(cat.name, "category", cat)
    return cat


def _build_book(node: dict, symtab: SymbolTable, filename: str) -> BookNode:
    """Synthesize a BookNode from BookDecl, validate properties, and record in SymbolTable."""
    children = node["children"]
    kw_tok, id_tok = children[0], children[1]
    category = children[3]["text"] if children[2]["symbol"] == "under" else None

    title: str | None = None
    authors: list[str] = []
    published: str | None = None

    prop_list = next((c for c in children if c["symbol"] == "PropList"), None)
    for prop in _flatten(prop_list) if prop_list else []:
        prop_kw, _, val_tok, _ = prop["children"]
        kind = prop_kw["symbol"]
        if kind == "title":
            title = val_tok["text"][1:-1]
        elif kind == "author":
            authors.append(val_tok["text"][1:-1])
        elif kind == "published":
            try:
                date.fromisoformat(val_tok["text"])
            except ValueError:
                raise SemanticError(filename, val_tok["line"], val_tok["column"], "SEM004",
                                    f"invalid calendar date {val_tok['text']!r} in book {id_tok['text']!r}")
            published = val_tok["text"]
        elif kind in ("category", "under"):
            category = val_tok["text"]

    if title is None:
        raise SemanticError(filename, kw_tok["line"], kw_tok["column"], "SEM003",
                            f"book {id_tok['text']!r} is missing required 'title' property")

    book = BookNode(id_tok["text"], category, title, authors, published, kw_tok["line"], kw_tok["column"])
    symtab.define(book.name, "book", book)
    return book

def analyze_parse_tree(parse_tree: dict, filename: str = "<input>") -> tuple[CatalogNode, SymbolTable]:
    """Build AST and SymbolTable via SDT, then verify references and hierarchy cycles."""
    symtab = SymbolTable()
    children = parse_tree["children"]
    kw_tok = children[0]
    name_tok = children[1] if children[1]["symbol"] == "ID" else None

    catalog = CatalogNode(
        name=name_tok["text"] if name_tok else None,
        line=kw_tok["line"],
        column=kw_tok["column"],
    )
    if name_tok is not None:
        symtab.define(name_tok["text"], "catalog", catalog)

    decl_list = next((c for c in children if c["symbol"] == "DeclList"), None)
    for decl in _flatten(decl_list) if decl_list else []:
        target = decl["children"][0]
        if target["symbol"] == "CategoryDecl":
            catalog.categories.append(_build_category(target, symtab))
        else:
            catalog.books.append(_build_book(target, symtab, filename))

    # SEM001: Verify referenced parent categories exist in the symbol table
    for cat in catalog.categories:
        if cat.parent is not None and symtab.lookup(cat.parent) is None:
            raise SemanticError(filename, cat.line, cat.column, "SEM001", f"undeclared category {cat.parent!r}")
    for book in catalog.books:
        if book.category is not None and symtab.lookup(book.category) is None:
            raise SemanticError(filename, book.line, book.column, "SEM001", f"undeclared category {book.category!r}")

    # SEM002: Detect cycles in category inheritance chains
    for cat in catalog.categories:
        visited = {cat.name}
        curr = cat.parent
        while curr is not None:
            if curr in visited:
                raise SemanticError(filename, cat.line, cat.column, "SEM002",
                                    f"cyclic category hierarchy involving {cat.name!r}")
            visited.add(curr)
            sym = symtab.lookup(curr)
            curr = sym.node.parent if sym and isinstance(sym.node, CategoryNode) else None

    return catalog, symtab


def analyze(source: str, filename: str = "<input>") -> tuple[CatalogNode, SymbolTable]:
    """Lex, parse, and semantically analyze MiniBook source text."""
    return analyze_parse_tree(parse(source, filename), filename)

# 3. CLI Entrypoint

def main() -> int:
    """Run the MiniBook compiler pipeline up to the requested phase."""
    cli = argparse.ArgumentParser(description="MiniBook Lexer, SLR(1) Parser, and Semantic Analyzer.")
    cli.add_argument("--phase", choices=["lex", "parse", "sema"], default="sema")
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
        if args.phase == "parse":
            print(json.dumps(parse(source, str(path)), indent=2, ensure_ascii=False))
            return 0

        ast, symtab = analyze(source, str(path))
    except UnicodeDecodeError as error:
        prefix = error.object[:error.start].decode("utf-8-sig")
        lines = NEWLINE.split(prefix)
        print(LexError(path, len(lines), len(lines[-1]) + 1, "LEX006", "invalid UTF-8"), file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{path}:1:1: error[IO001]: {error.strerror}", file=sys.stderr)
        return 2
    except (LexError, ParseError, SemanticError) as error:
        print(error, file=sys.stderr)
        return 2

    output = {
        "ast": asdict(ast),
        "symbol_table": {
            name: {"kind": sym.kind, "line": sym.node.line, "column": sym.node.column}
            for name, sym in symtab.symbols.items()
        }
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
