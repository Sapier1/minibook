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
    """Build the Program AST. Category references index the root's declaration list."""
    declarations = []

    for category_decl in _find_nodes(parse_tree, {"CategoryDecl"}):
        declarations.append(category_decl)
        declarations.extend(_find_nodes(category_decl, {"BookDecl"}))

    # Each CategoryRef stores its category's index in the root's declarations list.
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

    return {
        "kind": "Program",
        "declarations": ast_declarations,
    }
