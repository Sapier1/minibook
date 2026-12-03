# MiniBook errors

Lines and columns start at 1. A column counts one Unicode character, including a tab. Diagnostics normally occupy one line.

```text
filename:line:column: error[CODE]: message
```

## Input and output

| Code | Trigger | Reported position |
| --- | --- | --- |
| `IO001` | The source file or standard input cannot be opened or read | Input name, row 1, column 1 |

`IO001` prints the path as supplied by the input handler. If the filename contains a line break, that diagnostic spans multiple lines.

## Lexical errors

Each example is the entire input to `--phase lex`.

| Code | Trigger | Reported position | Example input → position |
| --- | --- | --- | --- |
| `LEX001` | An unrecognized character outside a string, or a character below U+0020 inside a string. CR and LF end the source line and are handled by `LEX002` when a string is open. | The offending character. | `@` → `1:1` |
| `LEX002` | A string reaches a line ending or the end of the file before its closing double quote. | The opening double quote. | `"book` → `1:1` |
| `LEX003` | A string contains a backslash. | The backslash. | `"A\B"` → `1:3` |
| `LEX004` | A token starts with a digit and its spelling fails the `YYYY-MM-DD` date format. | The first digit of the token. | `2024-2-29` → `1:1` |
| `LEX005` | The input contains no tokens after the lexer skips an optional initial BOM, spaces, tabs and line endings. | `1:1` | Empty file → `1:1` |
| `LEX006` | The input contains an invalid UTF-8 byte sequence. The command detects this while reading the source. | The start of the first invalid sequence, counting the decoded characters before it. | A file containing the single byte `FF` (hex) → `1:1` |

Inside a quoted string, an actual tab gives `LEX001` at the tab. Typing the two characters `\t` gives `LEX003` at the backslash. A line ending before the closing quote gives `LEX002` at the opening quote.

## Syntax errors

Each example is the entire input to `--phase parse`.

| Code | Trigger | Reported position | Example input → position |
| --- | --- | --- | --- |
| `PAR001` | The next token differs from the expected terminal, has no entry in the LL(1) table for the current nonterminal, or follows a complete program. | The start of the unexpected token. | `category {}` → `1:10` |
| `PAR002` | The parser runs out of tokens while a production still needs input. | Immediately after the last token. The lexer skips trailing whitespace, so trailing blank lines do not move this position. | `category CS {` → `1:14` |

For a file named `bad.src` containing `category {}`, the parser prints

```text
bad.src:1:10: error[PAR001]: expected 'ID', got '{' ('{')
```

The following examples show how the parser reports a missing terminal, an unexpected property, and extra input after a complete program.

| Entire input to `--phase parse` | Code and position | Message |
| --- | --- | --- |
| `category CS { book B1 { title: "x" } }` | `PAR001` at `1:36` | `expected ';', got '}' ('}')` |
| `category CS { book B1 { title: "x"` | `PAR002` at `1:35` | `expected ';', got end of input` |
| `category CS { book B1 { price: "x"; } }` | `PAR001` at `1:25` | `expected 'author' or 'published' or 'title' or '}', got 'ID' ('price')` |
| `category CS {} category AI {}` | `PAR001` at `1:16` | `expected end of input, got 'category' ('category')` |

## Semantic errors

Each example is the entire input to `--phase sema`.

| Code | Trigger | Reported position | Example input → position |
| --- | --- | --- | --- |
| `SEM001` | A `category` or `book` declaration uses an identifier already registered in the symbol table. | The duplicate `ID` token. | `category CS { book CS { title: "a"; } }` → `1:20` |
| `SEM002` | A `book` declaration finishes without a `title` property. | The `book` keyword token. | `category CS { book B1 {} }` → `1:15` |
| `SEM003` | A `book` declaration specifies `title` or `published` more than once. | The duplicate property keyword token. | `category CS { book B1 { title: "a"; title: "b"; } }` → `1:37` |
| `SEM004` | A `published` property contains a `YYYY-MM-DD` date that does not exist on the Gregorian calendar. | The `DATE` literal token. | `category CS { book B1 { title: "a"; published: 2025-02-29; } }` → `1:48` |

`author` may appear zero or more times in a book and is not stored in the symbol table. Within a book, property checks (`SEM003` and `SEM004`) run in source order as each property is visited, and the missing-`title` check (`SEM002`) runs after all properties in that book have been scanned.

For a file named `bad.src` containing `category CS { book B1 { title: "a"; published: 2025-02-29; } }`, the semantic analyzer prints

```text
bad.src:1:48: error[SEM004]: invalid calendar date '2025-02-29' in book 'B1'

