"""Build the MiniBook AST from a validated parse tree and its symbol table."""

from __future__ import annotations

from collections.abc import Iterator

from minibook_semantic import SymbolTable


def _find_nodes(root: dict, symbols: set[str]) -> Iterator[dict]:
    """Yield matching parse-tree nodes in source order, skipping their subtrees."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node["symbol"] in symbols:
            yield node
        else:
            stack.extend(reversed(node.get("children", ())))


def _build_book(declaration: dict, book_id: str, category: dict | None) -> dict:
    fields = {}
    authors = []
    for prop in _find_nodes(declaration, {"Prop"}):
        keyword, _, value, _ = prop["children"]
        field = keyword["symbol"]
        text = value["text"]
        # The lexer keeps both quotes and forbids escapes in string literals.
        if field == "title":
            fields["title"] = text[1:-1]
        elif field == "author":
            authors.append(text[1:-1])
        elif field == "published":
            fields["published"] = text

    return {
        "kind": "Book",
        "id": book_id,
        "title": fields["title"],
        "authors": authors,
        "published": fields.get("published"),
        "category": category,
    }


def build_ast(parse_tree: dict, symtab: SymbolTable) -> dict:
    """Build a Catalog AST. Category references index the root's declaration list."""
    declarations = list(_find_nodes(parse_tree, {"CategoryDecl", "BookDecl"}))
    # Assign positions first so a reference can point to a later declaration.
    category_indices = {
        node["children"][1]["text"]: index
        for index, node in enumerate(declarations)
        if node["symbol"] == "CategoryDecl"
    }

    ast_declarations = []
    for node in declarations:
        name = node["children"][1]["text"]
        parent = symtab.symbols[name].parent
        reference = None
        if parent is not None:
            reference = {
                "kind": "CategoryRef",
                "id": parent,
                "declaration_index": category_indices[parent],
            }

        if node["symbol"] == "CategoryDecl":
            ast_declarations.append({"kind": "Category", "id": name, "parent": reference})
        else:
            ast_declarations.append(_build_book(node, name, reference))

    name_token = parse_tree["children"][1]
    return {
        "kind": "Catalog",
        "id": name_token["text"] if name_token["symbol"] == "ID" else None,
        "declarations": ast_declarations,
    }
