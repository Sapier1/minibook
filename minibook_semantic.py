from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from minibook_errors import MiniBookError
from minibook_parser import parse


class SemanticError(MiniBookError):
    """Semantic error raised when context-sensitive rules are violated."""

# 1. Symbol Table

@dataclass(frozen=True)
class Symbol:
    kind: str  # "category" | "book"
    line: int
    column: int
    parent: str | None = None

class SymbolTable:
    """Symbol table storing declared identifiers and supporting define/lookup."""

    def __init__(self) -> None:
        self.symbols: dict[str, Symbol] = {}

    def lookup(self, name: str) -> Symbol | None:
        return self.symbols.get(name)

    def define(
        self,
        name: str,
        kind: str,
        line: int,
        column: int,
        parent: str | None = None,
        filename: str = "<input>",
    ) -> None:
        prev = self.lookup(name)
        if prev is not None:
            raise SemanticError(
                filename, line, column, "SEM001",
                f"redeclaration of {kind} {name!r} "
                f"(previously declared as {prev.kind} at {prev.line}:{prev.column})",
            )
        self.symbols[name] = Symbol(kind, line, column, parent)

# 2. Syntax-Directed Translation (SDT): LL(1) Parse Tree -> Symbol Table

def _iter_list(node: dict):
    """Yield items from right-recursive LL(1) list nodes (Books or Props)."""
    while node["children"][0]["symbol"] != "ε":
        item, node = node["children"]
        yield item

def _eval_book(book_decl: dict, category_name: str, symtab: SymbolTable, filename: str) -> None:
    """Validate book properties (SEM002~SEM004) and register the book in SymbolTable."""
    book_kw, id_tok, _, props_node, _ = book_decl["children"]
    book_id = id_tok["text"]
    title: str | None = None
    published: str | None = None

    for prop in _iter_list(props_node):
        kw_tok, _, val_tok, _ = prop["children"]
        prop_kind = kw_tok["symbol"]

        if prop_kind == "title":
            if title is not None:
                raise SemanticError(filename, kw_tok["line"], kw_tok["column"], "SEM003",
                                    f"duplicate 'title' property in book {book_id!r}")
            title = val_tok["text"][1:-1]
        elif prop_kind == "published":
            if published is not None:
                raise SemanticError(filename, kw_tok["line"], kw_tok["column"], "SEM003",
                                    f"duplicate 'published' property in book {book_id!r}")
            try:
                date.fromisoformat(val_tok["text"])
            except ValueError:
                raise SemanticError(filename, val_tok["line"], val_tok["column"], "SEM004",
                                    f"invalid calendar date {val_tok['text']!r} in book {book_id!r}")
            published = val_tok["text"]

    if title is None:
        raise SemanticError(filename, book_kw["line"], book_kw["column"], "SEM002",
                            f"book {book_id!r} is missing required 'title' property")

    symtab.define(book_id, "book", id_tok["line"], id_tok["column"], parent=category_name, filename=filename)

def analyze_parse_tree(parse_tree: dict, filename: str = "<input>") -> tuple[dict, SymbolTable]:
    """Populate SymbolTable via SDT and check declaration/property rules."""
    symtab = SymbolTable()
    cat_decl = parse_tree["children"][0]  # Program -> CategoryDecl
    _, cat_id_tok, _, books_node, _ = cat_decl["children"]
    category_name = cat_id_tok["text"]

    symtab.define(category_name, "category", cat_id_tok["line"], cat_id_tok["column"], parent=None, filename=filename)

    for book_decl in _iter_list(books_node):
        _eval_book(book_decl, category_name, symtab, filename)

    return parse_tree, symtab

def analyze(source: str, filename: str = "<input>") -> tuple[dict, SymbolTable]:
    """Lex, parse, and semantically analyze MiniBook source text."""
    return analyze_parse_tree(parse(source, filename), filename)
