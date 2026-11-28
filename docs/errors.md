# MiniBook Lexical Errors

Rows and columns are 1-based. Columns count Unicode code points, with each tab counting as one column. On error, the program writes the first diagnostic to standard error on a single line and exits with code 2.

| Code | Trigger | Reported Position |
| --- | --- | --- |
| LEX001 | An unsupported character outside a string, or a U+0000–U+001F control character inside a string other than CR or LF | The offending character |
| LEX002 | A string is not closed before the end of the line or file | The opening quote |
| LEX003 | Any backslash (`\`) occurs inside a string; escape sequences are not supported | The backslash |
| LEX004 | A value starting with a digit does not match the YYYY-MM-DD format | The first digit |
| LEX005 | The input is empty or contains only spaces, tabs, or line breaks after removing a leading BOM | Row 1, column 1 |
| LEX006 | The input cannot be decoded as UTF-8 | The position immediately after the valid decoded prefix |
| IO001 | The input file cannot be opened or read | Row 1, column 1 |

Strings must stay on one line and be enclosed in double quotes. A double quote closes the string and cannot appear as part of its content. Backslashes are forbidden: sequences such as `\"`, `\\`, and `\n` all cause LEX003 at the first backslash. A backslash at the end of an unclosed string also causes LEX003 immediately.

Dates are checked for format only, so `2025-02-29` is still recognized as a DATE token. Identifiers start with an ASCII letter or underscore, followed by zero or more ASCII letters, digits, or underscores.
