from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from minibook_parser import parse

class SemanticError(ValueError):
    """Semantic error raised when context-sensitive rules are violated."""

    def __init__(self, filename: str, line: int, column: int, code: str, message: str):
        super().__init__(f"{filename}:{line}:{column}: error[{code}]: {message}")

# 1. Symbol Table

@dataclass(frozen=True)
class Symbol:
    kind: str  # "catalog" | "category" | "book"
    line: int
    column: int
    parent: str | None = None


class SymbolTable:
    """Symbol table storing declared identifiers and supporting define/lookup."""

    def __init__(self) -> None:
        self.symbols: dict[str, Symbol] = {}

    def define(self, name: str, kind: str, line: int, column: int, parent: str | None = None) -> None:
        self.symbols[name] = Symbol(kind, line, column, parent)

    def lookup(self, name: str) -> Symbol | None:
        return self.symbols.get(name)

# 2. Syntax-Directed Translation (SDT): Parse Tree -> Symbol Table & Checks

def _flatten(node: dict) -> list[dict]:
    """Flatten left-recursive DeclList or PropList parse tree nodes into a list."""
    children = node["children"]
    if len(children) == 2:
        return [*_flatten(children[0]), children[1]]
    return [children[0]]


def _eval_category(node: dict, symtab: SymbolTable) -> None:
    """Register a CategoryDecl in the symbol table."""
    children = node["children"]
    kw_tok, id_tok = children[0], children[1]
    parent = children[3]["text"] if len(children) == 5 else None
    symtab.define(id_tok["text"], "category", kw_tok["line"], kw_tok["column"], parent=parent)


def _eval_book(node: dict, symtab: SymbolTable, filename: str) -> None:
    """Validate book properties (SEM003, SEM004) and register the book in SymbolTable."""
    children = node["children"]
    kw_tok, id_tok = children[0], children[1]
    category = children[3]["text"] if children[2]["symbol"] == "under" else None
    has_title = False

    prop_list = next((c for c in children if c["symbol"] == "PropList"), None)
    for prop in _flatten(prop_list) if prop_list else []:
        prop_kw, _, val_tok, _ = prop["children"]
        kind = prop_kw["symbol"]
        if kind == "title":
            has_title = True
        elif kind == "published":
            try:
                date.fromisoformat(val_tok["text"])
            except ValueError:
                raise SemanticError(filename, val_tok["line"], val_tok["column"], "SEM004",
                                    f"invalid calendar date {val_tok['text']!r} in book {id_tok['text']!r}")
        elif kind in ("category", "under"):
            category = val_tok["text"]

    if not has_title:
        raise SemanticError(filename, kw_tok["line"], kw_tok["column"], "SEM003",
                            f"book {id_tok['text']!r} is missing required 'title' property")

    symtab.define(id_tok["text"], "book", kw_tok["line"], kw_tok["column"], parent=category)


def analyze_parse_tree(parse_tree: dict, filename: str = "<input>") -> tuple[dict, SymbolTable]:
    """Populate SymbolTable via SDT and verify references and hierarchy cycles."""
    symtab = SymbolTable()
    children = parse_tree["children"]
    kw_tok = children[0]
    name_tok = children[1] if children[1]["symbol"] == "ID" else None

    if name_tok is not None:
        symtab.define(name_tok["text"], "catalog", kw_tok["line"], kw_tok["column"])

    decl_list = next((c for c in children if c["symbol"] == "DeclList"), None)
    for decl in _flatten(decl_list) if decl_list else []:
        target = decl["children"][0]
        if target["symbol"] == "CategoryDecl":
            _eval_category(target, symtab)
        else:
            _eval_book(target, symtab, filename)

    # SEM001: Verify referenced parent categories exist in the symbol table
    for sym in symtab.symbols.values():
        if sym.parent is not None and symtab.lookup(sym.parent) is None:
            raise SemanticError(filename, sym.line, sym.column, "SEM001", f"undeclared category {sym.parent!r}")

    # SEM002: Detect cycles in category inheritance chains
    for name, sym in symtab.symbols.items():
        if sym.kind != "category":
            continue
        visited = {name}
        curr = sym.parent
        while curr is not None:
            if curr in visited:
                raise SemanticError(filename, sym.line, sym.column, "SEM002",
                                    f"cyclic category hierarchy involving {name!r}")
            visited.add(curr)
            parent_sym = symtab.lookup(curr)
            curr = parent_sym.parent if parent_sym and parent_sym.kind == "category" else None

    return parse_tree, symtab


def analyze(source: str, filename: str = "<input>") -> tuple[dict, SymbolTable]:
    """Lex, parse, and semantically analyze MiniBook source text."""
    return analyze_parse_tree(parse(source, filename), filename)
