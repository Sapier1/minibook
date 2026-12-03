# MiniBook errors

`./run.sh --phase lex myfile.src` checks the input and scans tokens. `./run.sh --phase parse myfile.src` runs the same checks before parsing. Both commands print the first diagnostic to standard error on one line and exit with status `2`. Lines and columns start at 1. A column counts one Unicode character, including a tab.

```text
filename:line:column: error[CODE]: message
```

## Input and output

| Code | Trigger | Reported position |
| --- | --- | --- |
| IO001 | The source file or standard input cannot be opened or read | Input name, row 1, column 1 |

## Lexical errors

Each example is the entire input to `--phase lex`.

| Code | Trigger | Reported position | Example input → position |
| --- | --- | --- | --- |
| `LEX001` | An unrecognized character outside a string, or a control character such as a tab inside a string. | The offending character. | `@` → `1:1` |
| `LEX002` | A string reaches a line ending or the end of the file before its closing double quote. | The opening double quote. | `"book` → `1:1` |
| `LEX003` | A string contains a backslash. | The backslash. | `"A\B"` → `1:3` |
| `LEX004` | A token starts with a digit and its spelling fails the `YYYY-MM-DD` date format. | The first digit of the token. | `2024-2-29` → `1:1` |
| `LEX005` | The input contains no tokens after the lexer skips an optional initial BOM, spaces, tabs and line endings. | `1:1` | Empty file → `1:1` |
| `LEX006` | The input contains an invalid UTF-8 byte sequence. The command detects this while reading the source. | The start of the first invalid sequence, counting the decoded characters before it. | A file containing the single byte `FF` (hex) → `1:1` |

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

## Semantic errors
