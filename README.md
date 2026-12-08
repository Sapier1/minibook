# MiniBook Compiler

MiniBook validates book records and saves them as a JSON file. In a `.src` file, you group books by category and describe each book using `title`, `author`, and `published`.
Each book requires exactly one title. Authors and publication dates are optional. To list multiple authors, repeat the `author` field once per author.

## JSON Output

The compiler produces a JSON file containing the validated book records and their category references.
In the `mid.json` example below, books `B1` and `B2` belong to `CS`, while `B3` belongs to `Economy`. The two authors of `B3` appear in the `authors` array in the order they were entered.

![Contents of json_output.json showing three books and their category references](./json_output.png)

## Compilation Process

1. **Lexer (`lex`)** — Reads the source text and splits it into tokens such as keywords, identifiers, strings, dates, and punctuation.
2. **Parser (`parse`)** — Checks the token sequence against the LL(1) grammar and builds a parse tree that groups properties under books and books under categories.
3. **Semantic analysis (`sema`)** — Builds a symbol table and checks for errors such as duplicate IDs, missing titles, and invalid calendar dates.
4. **IR generation (`ir`)** — Uses the validated parse tree and symbol table to build an abstract syntax tree (AST) with explicit category references. The compiler saves this tree as a JSON file in `JSON_outputs`.