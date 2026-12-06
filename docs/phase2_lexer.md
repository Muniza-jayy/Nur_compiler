# Phase 2 — Lexical Analysis (Nur)

**Code:** [src/lexer.py](../src/lexer.py), [src/tokens.py](../src/tokens.py), [src/errors.py](../src/errors.py)
**Tests:** [tests/test_lexer.py](../tests/test_lexer.py) (25 tests)

```bash
python3 src/main.py tests/programs/hello.nur --tokens      # show token stream
python3 src/main.py tests/programs/lex_errors.nur          # show lexical errors
python3 -m unittest discover -s tests -v                   # run tests
```

---

## 1. Role of the lexer

The lexer (scanner) is the first phase. It reads the source **character by
character** and groups the characters into **tokens**.

```
 source text  ──▶  [ Input buffer ] ──chars──▶ [ Scanner (DFAs) ] ──tokens──▶ Parser
                                                    │
                                    keyword table ◀─┤─▶ identifier table
                                                    └─▶ error reporter
```

Jobs:
1. Remove whitespace and comments.
2. Recognize keywords, identifiers, literals, operators, delimiters.
3. Record each token's **line and column**.
4. Build the **identifier table** (each unique identifier, first position, count).
5. Detect and report **lexical errors**, then recover and continue.

### Token, lexeme, pattern

| Term | Meaning | Example |
|---|---|---|
| **Token** | the category, which the parser sees | `IDENTIFIER`, `IDHA`, `GE` |
| **Lexeme** | the actual text in the source | `umr`, `idha`, `>=` |
| **Pattern** | the rule describing the lexemes | `[a-zA-Z_][a-zA-Z0-9_]*` |

Example: `adad umr = 20;` gives

| Lexeme | Token | Value |
|---|---|---|
| `adad` | `ADAD` (keyword) | |
| `umr` | `IDENTIFIER` | |
| `=` | `ASSIGN` | |
| `20` | `INT_LIT` | `20` |
| `;` | `SEMI` | |

---

## 2. Regular expressions for tokens

| Token | Regular expression |
|---|---|
| `IDENTIFIER` | `[a-zA-Z_][a-zA-Z0-9_]*` (≤ 31 chars, not reserved) |
| keywords (25) | `bidaya \| nihaya \| adad \| ... \| laysa` |
| `BOOL_LIT` | `sahih \| khata` |
| `INT_LIT` | `[0-9]+` |
| `FLOAT_LIT` | `[0-9]+\.[0-9]+` |
| `CHAR_LIT` | `'([^'\\\n] \| \\[ntr0'"\\])'` |
| `STRING_LIT` | `"([^"\\\n] \| \\[ntr0'"\\])*"` |
| line comment | `##[^\n]*` |
| block comment | `#\*(.\|\n)*?\*#` (shortest match) |
| whitespace | `[ \t\r\n]+` |
| operators | `== \| != \| <= \| >= \| += \| -= \| *= \| /= \| %= \| = \| < \| > \| + \| - \| * \| / \| %` |
| delimiters | `; \| , \| ( \| ) \| { \| } \| [ \| ] \| :` |

### Conflict resolution rules
1. **Longest match (maximal munch).** `>=` is one token, not `>` `=`. `adadx` is one identifier, not `adad` + `x`. `idha_1` is an identifier.
2. **Keyword priority.** Keywords also match the identifier pattern. The scanner reads the whole identifier-shaped lexeme, then looks it up in the **keyword table** (a hash map in `tokens.py`). If found, it becomes a keyword token. This is why `DISPLAY`-style keywords are never treated as identifiers.

```python
# lexer.py — keyword priority
lexeme = self._consume_while(ID_CHARS)
if lexeme in KEYWORDS:        # e.g. "idha"  -> TokenType.IDHA
    return Token(KEYWORDS[lexeme], ...)
if lexeme in BOOL_WORDS:      # "sahih" / "khata"
    return Token(TokenType.BOOL_LIT, ...)
return Token(TokenType.IDENTIFIER, ...)
```

---

## 3. Finite automata (DFAs) for token recognition

Notation: `(( ))` marks an accepting state. "other" means any character
not shown. On "other" from an accepting state, the DFA **stops and accepts**
without consuming that character.

### 3.1 Identifiers and keywords

```
            letter | _              letter | digit | _
   ──▶ (q0) ───────────────▶ ((q1)) ◀───────┐
                                  └──────────┘
                                  │ other
                                  ▼
                       accept → keyword-table lookup
```

| State | letter / `_` | digit | other |
|---|---|---|---|
| q0 (start) | q1 | — | — |
| **q1** (accept) | q1 | q1 | accept |

### 3.2 Integer and float numbers

```
            digit          '.'          digit
   ──▶ (q0) ─────▶ ((q1)) ─────▶ (q2) ─────▶ ((q3))
                    ↺ digit                    ↺ digit
                 accept INT_LIT       (q2 not accepting:     accept FLOAT_LIT
                                       "12." is an error)
```

| State | digit | `.` | letter / `_` | other |
|---|---|---|---|---|
| q0 | q1 | — | — | — |
| **q1** INT | q1 | q2 | error (12abc) | accept INT |
| q2 | q3 | error | error | **error** "digit expected after '.'" |
| **q3** FLOAT | q3 | error (1.2.3) | error | accept FLOAT |

In the code, `_number()` uses an explicit `state` variable with exactly
these states (1, 2, 3).

### 3.3 Character literals

```
          '            char (not ' \ newline)          '
  ──▶ (q0) ──▶ (q1) ──────────────────────────▶ (q2) ──▶ ((q4))
                 │                                ▲
                 │ \          n t r 0 ' " \       │
                 └──▶ (q3) ───────────────────────┘
```
Errors: `''` (q1 sees `'`), `'ab'` (q2 sees a char, not `'`), newline/EOF before closing.

### 3.4 String literals

```
          "                                   "
  ──▶ (q0) ──▶ (q1) ──────────────────────────────▶ ((q3))
               ↺ char (not " \ newline)
               │ \                 ▲
               └──▶ (q2) ──────────┘  escape char: n t r 0 ' " \
```
Error: newline or EOF in q1 gives "unterminated string".

### 3.5 Comments

```
 Line comment:   (q0) --#--> (q1) --#--> ((q2)) ↺ any char except newline
                                            newline/EOF → done (discard)

 Block comment:  (q0) --#--> (q1) --*--> (q2) --*--> (q3) --#--> ((q4)) discard
                                         ↺ any       ↺ *
                                                     (q3) --other--> (q2)
                 EOF in q2/q3 → error "unterminated block comment"
```

### 3.6 Relational and assignment operators (two-character symbols)

```
           '<'          '='
  ──▶ (q0) ───▶ ((q1)) ───▶ ((q2))      q1 accepts LT,  q2 accepts LE
           '>'          '='
       (q0) ───▶ ((q3)) ───▶ ((q4))      q3 accepts GT,  q4 accepts GE
           '='          '='
       (q0) ───▶ ((q5)) ───▶ ((q6))      q5 accepts ASSIGN, q6 accepts EQ
           '!'          '='
       (q0) ───▶  (q7)  ───▶ ((q8))      q7 NOT accepting ('!' alone is an error), q8 = NEQ
       + - * / %  followed by '=' → PLUS_ASSIGN ... PERCENT_ASSIGN, else PLUS ... PERCENT
```
These DFAs need **one character of lookahead**, which `InputBuffer.peek()` provides.

### 3.7 Combined scanner (start-state dispatch)

All the DFAs share one start state. The **first character** decides which
DFA runs (`Lexer.next_token()`):

| First character | Goes to |
|---|---|
| space, tab, newline | skip |
| `#` followed by `#` or `*` | comment DFA (skip) |
| letter or `_` | identifier/keyword DFA (3.1) |
| digit | number DFA (3.2) |
| `'` | char DFA (3.3) |
| `"` | string DFA (3.4) |
| operator or delimiter character | symbol DFA (3.6) |
| end of input | `EOF` token |
| anything else | lexical error, skip the character |

---

## 4. Input buffering

Reading one character at a time directly from a file is slow, and the
scanner sometimes needs to **look ahead** (`>` vs `>=`, `#` vs `##`). Nur
uses the **buffer pair with sentinels** scheme (`InputBuffer` class).

```
  index: 0 ............... N-1  N   N+1 ............. 2N  2N+1
         [   first half (N)   ][#] [   second half (N)  ][#]
                     ▲
                  forward
```

- The buffer has **two halves** of N characters (default N = 4096). Each half ends with a **sentinel** character (`'\0'`).
- `forward` scans ahead. When it hits the sentinel **at the end of a half**, the *other* half is reloaded with the next N characters, and `forward` moves to its start.
- A sentinel **in the middle** of a half means the real **end of input**.
- **Why sentinels?** Without them, each step needs two tests ("end of buffer?" and "end of file?"). With a sentinel, the common case needs only **one test** ("is this char the sentinel?").
- `peek()` gives one character of lookahead. If the lookahead is in the other half, `peek()` loads that half early, and a flag stops it from being loaded twice.

```python
def advance(self):
    self._switch_if_at_half_end()     # on an end-of-half sentinel → reload other half
    if self._buf[self.forward] != SENTINEL:
        self.forward += 1
```

**Verification.** The tests run the scanner with half sizes 1, 2, 5 and 16
on the full demo program. The buffer then reloads hundreds of times, and
the token stream is **identical** to the one from a 4096-char buffer. You
can try it yourself:
```bash
python3 src/main.py tests/programs/demo.nur --buffer-size 8
```
The last line shows the number of buffer reloads.

---

## 5. Lexical errors and recovery

| Error | Example | Message |
|---|---|---|
| Invalid character | `@`, `$`, `&` | `invalid character '&' (use 'wa' for logical AND)` |
| Missing digit after `.` | `12.` | `malformed number '12.': expected a digit after '.'` |
| Missing digit before `.` | `.5` | `... a float needs a digit before '.' (write 0.5)` |
| Malformed number | `12abc`, `1.2.3` | `malformed number '12abc'` |
| Integer too large | `99999999999` | `integer literal ... is too large` |
| Empty char | `''` | `empty character literal ''` |
| Multi-char char | `'ab'` | `character literal 'ab' has more than one character` |
| Unterminated char/string | `"abc` | `unterminated string literal` |
| Invalid escape | `"\q"` | `invalid escape sequence '\q'` |
| Unterminated comment | `#* ...` | `unterminated block comment (missing '*#')` |
| Identifier too long | 44-char name | `identifier '...' is 44 characters long (maximum is 31)` |

**Recovery strategy (panic mode at the character level):**
- **Invalid character:** report it, delete it (skip), continue scanning.
- **Malformed literal:** report it, consume the whole bad lexeme, and still return a literal token, so the parser does not produce a flood of extra errors.
- **Unterminated string:** stop at the end of the line, so the next line is scanned normally.

Every error records the **line and column** where the token started.
Output from `tests/programs/lex_errors.nur`:

```
Phase 2 (lexical analysis): 68 tokens, 14 error(s), buffer reloads: 1
[Lexical Error] line 3, col 16: invalid character '@' (this character is not part of Nur)
[Lexical Error] line 4, col 15: malformed number '12.': expected a digit after '.'
[Lexical Error] line 5, col 15: malformed number '.5': a float needs a digit before '.' (write 0.5)
[Lexical Error] line 6, col 14: malformed number '12abc'
[Lexical Error] line 7, col 15: malformed number '1.2.3'
[Lexical Error] line 8, col 14: empty character literal ''
[Lexical Error] line 9, col 14: character literal 'ab' has more than one character (use a nass "..." for text)
[Lexical Error] line 10, col 14: unterminated string literal (missing closing '"')
[Lexical Error] line 11, col 19: invalid escape sequence '\q'
[Lexical Error] line 12, col 14: integer literal 99999999999 is too large (maximum is 2147483647)
[Lexical Error] line 13, col 25: invalid character '&' (use 'wa' for logical AND)
[Lexical Error] line 13, col 26: invalid character '&' (use 'wa' for logical AND)
[Lexical Error] line 14, col 10: identifier 'this_identifier_name...' is 44 characters long (maximum is 31)
[Lexical Error] line 16, col 1: unterminated block comment (missing '*#')
```

---

## 6. Sample output (token stream)

`python3 src/main.py tests/programs/hello.nur --tokens`

```
   #  LINE:COL  CATEGORY    TOKEN           LEXEME                 VALUE
--------------------------------------------------------------------------------
   1  2:1       KEYWORD     BIDAYA          'bidaya'
   2  2:8       IDENTIFIER  IDENTIFIER      'Salam'
   3  2:14      DELIMITER   LBRACE          '{'
   4  3:5       KEYWORD     ADAD            'adad'
   5  3:10      IDENTIFIER  IDENTIFIER      'umr'
   6  3:14      OPERATOR    ASSIGN          '='
   7  3:16      LITERAL     INT_LIT         '20'                   20
   8  3:18      DELIMITER   SEMI            ';'
   9  4:5       KEYWORD     IDHA            'idha'
  10  4:10      DELIMITER   LPAREN          '('
  11  4:11      IDENTIFIER  IDENTIFIER      'umr'
  12  4:15      OPERATOR    GE              '>='
  13  4:18      LITERAL     INT_LIT         '18'                   18
  ...
  31  9:3       KEYWORD     NIHAYA          'nihaya'
  32  10:1      EOF         EOF             ''

Identifier table (built by the lexer):
  NAME                 FIRST SEEN   COUNT
  Salam                2:8          1
  umr                  3:10         2
```

---

## 7. Design decision: hand-written scanner vs. LEX/Flex

The project allows either. We wrote the scanner by hand because:
- Every DFA in this document maps **directly** to a function in `lexer.py`, so the code is easy to explain.
- We control error messages and recovery (e.g. the hint "use 'wa' for logical AND").
- Python has no standard Flex. The equivalent Flex rule would be `[a-zA-Z_][a-zA-Z0-9_]* { return lookup_keyword(yytext); }`, which is exactly what `_identifier_or_keyword()` does.
