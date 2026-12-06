# Nur (نور) — Language Specification v1.0

> **Nur** means *light* in Arabic. Nur is a small, statically-typed, C-style
> programming language whose keywords are **Romanized Arabic** words.
>
> - Source file extension: `.nur`
> - Paradigm: imperative, procedural
> - Typing: static, strong (explicit casts for narrowing)
> - Scoping: static (lexical) block scoping

---

## 1. Program Structure

Every Nur program has exactly one program block:

```
bidaya <ProgramName> {
    ... global declarations, function definitions, statements ...
} nihaya
```

- `bidaya` (بداية, *beginning*) opens the program, `nihaya` (نهاية, *end*) closes it.
- Function definitions may appear **only at the top level** (no nested functions).
- Top-level statements are the **main program** and execute top-to-bottom.
- Functions may be called before their definition (the compiler collects all
  function signatures first).

---

## 2. Lexical Structure

### 2.1 Character set and case
- Source is ASCII text.
- Nur is **case-sensitive**. All keywords are lowercase: `idha` is a keyword, `Idha` is an identifier.
- Whitespace (space, tab, newline) separates tokens and is otherwise ignored.

### 2.2 Keywords (reserved words)

These 27 words are reserved and cannot be used as identifiers.

| Category | Keyword | Arabic | Meaning | Purpose |
|---|---|---|---|---|
| Program | `bidaya` | بداية | beginning | program start |
| | `nihaya` | نهاية | end | program end |
| Types | `adad` | عدد | number | integer |
| | `ashri` | عشري | decimal | floating point |
| | `harf` | حرف | letter | character |
| | `nass` | نص | text | string |
| | `mantiqi` | منطقي | logical | boolean |
| | `farigh` | فارغ | empty | void (function return only) |
| Literals | `sahih` | صحيح | correct | true |
| | `khata` | خطأ | wrong | false |
| Conditional | `idha` | إذا | if | if |
| | `illa` | وإلا | otherwise | else |
| Selection | `ikhtar` | اختر | choose | switch |
| | `hala` | حالة | case | case |
| | `iftirad` | افتراضي | default | default |
| Loops | `likull` | لكل | for each | for loop |
| | `talama` | طالما | as long as | while loop |
| | `ifal` | افعل | do! | do (do-while) |
| Jumps | `qif` | قف | stop! | break |
| | `istamir` | استمر | continue! | continue |
| Functions | `dalla` | دالة | function | function definition |
| | `arji` | أرجع | return | return |
| I/O | `itba` | اطبع | print! | output |
| | `iqra` | اقرأ | read! | input |
| Logical | `wa` | و | and | logical AND |
| | `aw` | أو | or | logical OR |
| | `laysa` | ليس | is not | logical NOT |

### 2.3 Identifiers

```
identifier  →  [a-zA-Z_][a-zA-Z0-9_]*
```

Rules:
- Must start with a letter or underscore; may contain letters, digits, underscore.
- Maximum length **31** characters (longer is a lexical error).
- Cannot be a keyword.
- Case-sensitive: `umr` and `Umr` are different identifiers.

Naming conventions (recommended, not enforced):
- Variables and functions: `snake_case` — `total_marks`, `jama_karo`
- Program name: `PascalCase` — `bidaya SalamDunya { ... } nihaya`

### 2.4 Literals

| Literal | Regular expression | Examples | Type |
|---|---|---|---|
| Integer | `[0-9]+` | `0`, `42`, `2026` | `adad` |
| Float | `[0-9]+\.[0-9]+` | `3.14`, `0.5`, `10.0` | `ashri` |
| Character | `'([^'\\\n] \| \\[ntr0'"\\])'` | `'a'`, `'7'`, `'\n'` | `harf` |
| String | `"([^"\\\n] \| \\[ntr0'"\\])*"` | `"marhaba"`, `"a\tb"` | `nass` |
| Boolean | `sahih \| khata` | `sahih` | `mantiqi` |

Notes:
- A float needs digits on **both** sides of the dot: `.5` and `5.` are lexical errors.
- Negative numbers are written with unary minus: `-5` is the token `-` followed by `5`.
- Supported escape sequences: `\n` newline, `\t` tab, `\r` carriage return,
  `\0` null, `\'`, `\"`, `\\`.
- Strings cannot span multiple lines.

### 2.5 Comments

| Kind | Syntax | Example |
|---|---|---|
| Single-line | `##` to end of line | `## this is a comment` |
| Multi-line | `#*` ... `*#` | `#* spans many lines *#` |

Multi-line comments do **not** nest. An unterminated `#*` is a lexical error.

### 2.6 Operators

| Category | Operators |
|---|---|
| Arithmetic | `+`  `-`  `*`  `/`  `%` |
| Relational | `>`  `<`  `>=`  `<=`  `==`  `!=` |
| Logical | `wa` (AND)  `aw` (OR)  `laysa` (NOT) |
| Assignment | `=`  `+=`  `-=`  `*=`  `/=`  `%=` |
| Unary | `-` (negation), `laysa` |

### 2.7 Delimiters / punctuation

| Symbol | Use |
|---|---|
| `;` | statement terminator |
| `,` | separator (parameters, arguments, array elements, declarations) |
| `( )` | grouping, conditions, parameters, calls |
| `{ }` | blocks, array initializer lists |
| `[ ]` | array size and indexing |
| `:` | after `hala` / `iftirad` labels |

### 2.8 Token categories (for the lexer)

| Token class | Examples |
|---|---|
| `KEYWORD` (one token type per keyword) | `idha`, `adad`, `itba` |
| `IDENTIFIER` | `umr`, `total_1` |
| `INT_LITERAL` | `25` |
| `FLOAT_LITERAL` | `3.5` |
| `CHAR_LITERAL` | `'x'` |
| `STRING_LITERAL` | `"salam"` |
| `BOOL_LITERAL` | `sahih`, `khata` |
| `OPERATOR` (one type per operator) | `+`, `>=`, `+=` |
| `DELIMITER` (one type per symbol) | `;`, `{` |
| `EOF` | end of input |

The lexer uses **longest match** (`>=` is one token, not `>` then `=`) and
**keyword priority** (an identifier-shaped lexeme is checked against the
keyword table first).

---

## 3. Data Types

| Nur type | Meaning | Size / range | Default value |
|---|---|---|---|
| `adad` | integer | 32-bit signed (−2,147,483,648 to 2,147,483,647) | `0` |
| `ashri` | floating point | 64-bit double precision | `0.0` |
| `harf` | character | one ASCII character (stored as code 0–127) | `'\0'` |
| `nass` | string | sequence of characters | `""` |
| `mantiqi` | boolean | `sahih` / `khata` | `khata` |
| `farigh` | void | no value; **function return type only** | — |

Arrays are one-dimensional, fixed-size arrays of any non-`farigh` type
(see §5).

---

## 4. Variables

### 4.1 Declaration and initialization

```
adad umr;                    ## declaration (gets default value 0)
adad umr = 20;               ## declaration + initialization
ashri x = 1.5, y, z = 2.0;   ## multiple declarators of one type
nass naam = "Ali";
harf h = 'A';
mantiqi theek = sahih;
```

### 4.2 Assignment

Assignment is a **statement** (not an expression), so chaining like `a = b = c;` is not allowed.

```
umr = umr + 1;
umr += 1;        ## same as umr = umr + 1
x *= 2.0;
arr[2] = 9;
```

---

## 5. Arrays

```
adad marks[5];                  ## 5 elements, all 0
adad nums[3] = {10, 20, 30};    ## sized + initialized
harf vowels[] = {'a','e','i'};  ## size inferred from initializer (3)

nums[0] = 99;                   ## indexing (0-based)
itba(nums[1]);
```

Rules:
- Indices start at `0`. An index must be of type `adad` (or `harf`).
- Declared size must be a positive integer **constant**.
- The initializer may not have more elements than the declared size. If it has fewer, the remaining elements get the default value.
- A constant out-of-range index (e.g. `nums[5]` for size 3) is a **compile-time** error. A non-constant index is checked at run time by the target simulator.
- A whole array can be copied with `=` only if both arrays have **equivalent types** (same element type and same size, see §9.1): `adad a[3]; adad b[3]; b = a;` is valid, but `adad c[5]; c = a;` is an error.
- v1 limitations: no multi-dimensional arrays; arrays cannot be passed to functions or returned.

---

## 6. Expressions

### 6.1 Operator precedence and associativity

From **highest** (1) to **lowest** (8):

| Level | Operators | Description | Associativity |
|---|---|---|---|
| 1 | `( )`  `[ ]`  `f( )` | grouping, indexing, call | left-to-right |
| 2 | `-` (unary)  `laysa` | negation, logical NOT | **right-to-left** |
| 3 | `*`  `/`  `%` | multiplicative | left-to-right |
| 4 | `+`  `-` | additive | left-to-right |
| 5 | `<`  `<=`  `>`  `>=` | relational | left-to-right |
| 6 | `==`  `!=` | equality | left-to-right |
| 7 | `wa` | logical AND | left-to-right |
| 8 | `aw` | logical OR | left-to-right |
| — | `=`  `+=`  `-=`  `*=`  `/=`  `%=` | assignment (statement level) | right-to-left |

Examples:
- `a + b * c` means `a + (b * c)`
- `a - b - c` means `(a - b) - c`
- `laysa a wa b` means `(laysa a) wa b`
- `x > 1 wa x < 10 aw y == 0` means `((x > 1) wa (x < 10)) aw (y == 0)`

### 6.2 Short-circuit evaluation
`wa` and `aw` short-circuit: in `a wa b`, `b` is not evaluated if `a` is
`khata`; in `a aw b`, `b` is not evaluated if `a` is `sahih`.

### 6.3 Type casts
A type keyword used like a function performs an explicit conversion:

```
adad n = adad(3.9);      ## 3   (truncates toward zero)
ashri f = ashri(7);      ## 7.0
adad code = adad('A');   ## 65
harf c = harf(66);       ## 'B'
```

Allowed casts: between `adad`, `ashri`, and `harf`. Casting to or from
`nass` or `mantiqi` is not allowed.

---

## 7. Statements

### 7.1 Conditional — `idha` / `illa`

```
idha (umr >= 18) {
    itba("Baligh");             ## adult
}

idha (marks >= 50) {
    itba("Pass");
} illa {
    itba("Fail");
}

## else-if chain + nesting
idha (marks >= 80) {
    itba("A");
} illa idha (marks >= 60) {
    itba("B");
} illa {
    idha (marks >= 50) {         ## nested idha
        itba("C");
    } illa {
        itba("F");
    }
}
```

Rules:
- The condition must have type `mantiqi`.
- **Braces are mandatory** after `idha (...)` and after `illa`. The only exception is `illa idha`, which forms an else-if chain.
- **Dangling-else resolution:** because bodies always need braces, every `illa` belongs unambiguously to the `idha` whose closing `}` it directly follows.

### 7.2 Selection — `ikhtar` / `hala` / `iftirad`

```
ikhtar (din) {
    hala 1:
        itba("Itnayn");          ## Monday
        qif;
    hala 2:
        itba("Thulatha");        ## Tuesday
        qif;
    iftirad:
        itba("Other day");
}
```

Rules:
- The switch expression must be `adad` or `harf`.
- Each `hala` label must be a **constant** of a matching type (an integer or character literal, optionally with unary minus).
- Duplicate `hala` values are a semantic error.
- `iftirad` is optional, may appear **at most once**, and must be **last**.
- Execution **falls through** to the next `hala` unless `qif` (break) is used, like in C.

### 7.3 Loops

**For — `likull`**
```
likull (adad i = 0; i < 10; i += 1) {
    itba(i);
}
```
- Form: `likull ( init ; condition ; update ) { body }`
- `init`: a single-variable declaration **with an initializer** (`adad i = 0`), an assignment, or empty.
- `condition`: a `mantiqi` expression, or empty (empty means always true).
- `update`: an assignment, or empty.
- A variable declared in `init` is local to the loop.

**While — `talama`**
```
talama (n > 0) {
    n -= 1;
}
```

**Do-while — `ifal ... talama`**
```
ifal {
    iqra(n);
} talama (n < 0);        ## note the semicolon
```
The body runs at least once.

**Jump statements**
- `qif;` (break) exits the innermost loop or `ikhtar`.
- `istamir;` (continue) jumps to the next iteration of the innermost loop. In `likull`, the update part runs first.
- Using `qif` outside a loop or switch, or `istamir` outside a loop, is a semantic error.

### 7.4 Blocks
A `{ ... }` block can be used as a statement and opens a new scope.

### 7.5 Input / Output

```
itba("Salam, Dunya!");               ## prints text, then newline
itba("Umr: ", umr, " saal");         ## several values printed one after another
iqra(umr);                           ## reads a value matching umr's type
iqra(a, b, marks[2]);                ## reads several values
```

- `itba(e1, e2, ...)` evaluates each expression, prints them **with no separator**, then prints a newline. Any type except `farigh` can be printed. `mantiqi` prints as `sahih` / `khata`.
- `iqra(v1, v2, ...)` reads whitespace-separated values from input into variables or array elements. Each argument must be assignable: a variable or an `arr[i]`, not a literal or expression.

---

## 8. Functions

### 8.1 Definition

```
dalla <return-type> <name> ( <param-list> ) {
    <body>
}
```

`<return-type>` is any data type or `farigh`. `<param-list>` is empty or
`type name, type name, ...`.

```
dalla adad jama(adad a, adad b) {          ## returns an integer
    arji a + b;
}

dalla farigh salam(nass naam) {            ## returns nothing
    itba("Salam, ", naam);
    arji;                                  ## optional in farigh functions
}

dalla adad factorial(adad n) {             ## recursion allowed
    idha (n <= 1) {
        arji 1;
    }
    arji n * factorial(n - 1);
}
```

### 8.2 Calling

```
adad s = jama(3, 4);
salam("Fatima");                ## call as a statement
itba(factorial(5));
```

### 8.3 Rules
- Parameters are **passed by value**.
- The number of arguments must match the number of parameters, and each argument type must match its parameter type (implicit widening `adad`→`ashri` is allowed).
- A non-`farigh` function must return a value of its return type. `arji;` without a value in such a function is an error, and so is reaching the end of the function without an `arji`.
- In a `farigh` function, `arji expr;` is an error.
- A `farigh` call cannot be used as a value: `adad x = salam("a");` is an error.
- `arji` outside a function is an error.

### 8.4 Function overloading
Several functions may share a name if their **parameter lists differ** in
number or types. The return type alone cannot distinguish them.

```
dalla adad    jama(adad a, adad b)    { arji a + b; }
dalla ashri   jama(ashri a, ashri b)  { arji a + b; }
dalla adad    jama(adad a, adad b, adad c) { arji a + b + c; }

jama(1, 2);         ## → adad version
jama(1.5, 2.5);     ## → ashri version
jama(1, 2, 3);      ## → 3-parameter version
```

Overload resolution:
1. Prefer an **exact** match on all argument types.
2. Otherwise, accept a match that needs only implicit widening, and prefer the **closest** one. Each widening step costs 1 (`harf`→`adad` = 1, `adad`→`ashri` = 1, `harf`→`ashri` = 2), and the candidate with the smallest total cost wins. So `jama('a', 'b')` picks `jama(adad, adad)`.
3. If no candidate matches, or two candidates have the same smallest cost, report an error.

---

## 9. Type System (Semantic Rules)

### 9.1 Type equivalence
- Nur uses **name equivalence** for basic types: two types are equal only if they have the same type keyword.
- Two array types are equivalent if their element types are equal and their sizes are equal (structural). This is checked for whole-array assignment `b = a;`.

### 9.2 Implicit conversions (coercion)
Only **widening** conversions happen automatically:

| From | To | When |
|---|---|---|
| `harf` | `adad` | arithmetic or relational operations, `adad` assignment / parameter |
| `adad` | `ashri` | mixed arithmetic, `ashri` assignment / parameter / return |
| any printable type | `nass` | when it is an operand of `+` with a `nass` |

Narrowing (`ashri`→`adad`, `adad`→`harf`) needs an explicit cast. `mantiqi` never converts to or from other types.

### 9.3 Operator typing rules (operator overloading)

| Operator | Operand types | Result |
|---|---|---|
| `+ - * /` | numeric (`adad`, `ashri`, `harf`→`adad`) | `ashri` if either operand is `ashri`, otherwise `adad` |
| `/` on two `adad` | `adad` | integer division (truncates); division by constant `0` is an error |
| `%` | `adad` / `harf` only | `adad` |
| `+` with a `nass` operand | `nass` + any printable type | `nass` (concatenation, so `+` is **overloaded**) |
| `- `(unary) | numeric | same type |
| `< <= > >=` | numeric with numeric, or `harf` with `harf` | `mantiqi` |
| `== !=` | both numeric, or both `harf`, both `nass`, or both `mantiqi` | `mantiqi` |
| `wa aw laysa` | `mantiqi` only | `mantiqi` |

### 9.4 Assignment compatibility
`target = expr` is valid if `expr`'s type equals `target`'s type, or can be
widened to it. Compound operators (`+=` etc.) follow the rule of their
arithmetic operator plus assignment. For example, `s += " world"` is valid
for a `nass` variable `s`.

### 9.5 Conditions
Conditions of `idha`, `talama`, `likull`, and do-while must be **`mantiqi`**.
`idha (x)` with `adad x` is an error. Write `idha (x != 0)` instead.

---

## 10. Scope Rules

- **Static (lexical) scoping** with nested scopes:
  1. **Global scope**: variables declared directly in the program body, plus all function names.
  2. **Function scope**: parameters and the function's top-level locals.
  3. **Block scope**: each `{ ... }` (including `idha`, loop, and `ikhtar` bodies) opens a new scope. A `likull` init variable belongs to the loop's scope.
- A name must be **declared before it is used**. Functions are the exception and may be called before they are defined.
- **Redeclaring** a name in the **same** scope is an error. That includes redeclaring a parameter at the top level of the function body.
- **Shadowing** is allowed: an inner scope may declare a name that exists in an outer scope, and the inner one hides the outer one.
- Functions can see globals declared **before** the function definition, plus their own parameters and locals.

---

## 11. Errors the Compiler Detects

### 11.1 Lexical errors
- Invalid character (e.g. `@`, `$`, `` ` ``)
- Unterminated string or character literal
- Unterminated multi-line comment `#* ...`
- Malformed number (`12.`, `.5`, `1.2.3`, `12abc`)
- Empty or multi-character char literal (`''`, `'ab'`)
- Invalid escape sequence (`"\q"`)
- Identifier longer than 31 characters

### 11.2 Syntax errors
- Missing `;`, `)`, `}`, `]`, or `:`
- Missing `bidaya` / `nihaya` or the program name
- Unexpected token, e.g. `idha umr > 5 {` (missing parentheses)
- `illa` without a preceding `idha`
- Malformed `likull` header

Recovery uses **panic mode**: on an error the parser reports it, skips tokens until a synchronizing token (`;`, `}`, or a statement keyword), and continues, so several errors can be reported in one run.

### 11.3 Semantic errors
- Undeclared variable or function
- Redeclared variable in the same scope / duplicate function signature
- Type mismatch in assignment, operator, or condition
- Wrong number or types of function arguments / ambiguous overload
- Missing or wrong-type return; returning a value from `farigh`
- Using a `farigh` call as a value
- Indexing a non-array, using an array without an index, non-integer index
- Constant index out of bounds; non-constant or non-positive array size
- Too many array initializer elements
- Duplicate `hala` labels, non-constant `hala`, `iftirad` not last / repeated
- `qif` / `istamir` / `arji` used in an invalid place
- `iqra` argument that is not assignable

All errors report **line and column**, for example:
`[Semantic Error] line 12, col 5: variable 'umr' is not declared`

---

## 12. Complete Example Program

```
#*
   Nur demo program: covers every mandatory construct
*#
bidaya NurDemo {

    ## ---------- functions ----------
    dalla adad jama(adad a, adad b) {
        arji a + b;
    }

    dalla ashri jama(ashri a, ashri b) {      ## overloaded
        arji a + b;
    }

    dalla adad factorial(adad n) {
        idha (n <= 1) {
            arji 1;
        }
        arji n * factorial(n - 1);
    }

    dalla farigh salam(nass naam) {
        itba("Salam, " + naam + "!");
    }

    ## ---------- main program ----------
    adad umr;
    ashri tool = 5.7;
    harf grade = 'A';
    nass naam = "Ali";
    mantiqi talib = sahih;
    adad marks[5] = {70, 85, 40, 90, 66};

    salam(naam);
    itba("Umr likhiye:");               ## "enter age"
    iqra(umr);

    ## if / else-if / else + logical operators
    idha (umr >= 18 wa talib) {
        itba("Baligh talib");           ## adult student
    } illa idha (umr >= 18 aw laysa talib) {
        itba("Baligh");
    } illa {
        itba("Saghir");                 ## minor
    }

    ## for loop + arrays
    adad total = 0;
    likull (adad i = 0; i < 5; i += 1) {
        idha (marks[i] < 50) {
            istamir;                    ## skip failing marks
        }
        total += marks[i];
    }
    itba("Total: ", total);

    ## while loop
    adad n = 3;
    talama (n > 0) {
        itba("n = ", n);
        n -= 1;
    }

    ## do-while loop
    adad k = 0;
    ifal {
        k += 2;
    } talama (k < 10);

    ## switch
    ikhtar (grade) {
        hala 'A':
            itba("Mumtaz");             ## excellent
            qif;
        hala 'B':
            itba("Jayyid");             ## good
            qif;
        iftirad:
            itba("Maqbul");             ## acceptable
    }

    ## function calls, overloading, casts
    itba("jama(2,3) = ", jama(2, 3));
    itba("jama(1.5,2.5) = ", jama(1.5, 2.5));
    itba("5! = ", factorial(5));
    itba("adad(tool) = ", adad(tool));

} nihaya
```

---

## 13. Quick Reference Card

| Want to... | Write in Nur |
|---|---|
| Start / end program | `bidaya Name { ... } nihaya` |
| Declare int / float / char / string / bool | `adad x;` `ashri y;` `harf c;` `nass s;` `mantiqi b;` |
| True / False | `sahih` / `khata` |
| If / else | `idha (c) { } illa idha (c) { } illa { }` |
| Switch | `ikhtar (x) { hala 1: ... qif; iftirad: ... }` |
| For | `likull (adad i = 0; i < n; i += 1) { }` |
| While | `talama (c) { }` |
| Do-while | `ifal { } talama (c);` |
| Break / continue | `qif;` / `istamir;` |
| Function | `dalla adad f(adad a) { arji a; }` |
| Void function | `dalla farigh f() { }` |
| Array | `adad a[3] = {1, 2, 3};`  `a[0] = 5;` |
| Print / read | `itba("x = ", x);` / `iqra(x);` |
| AND / OR / NOT | `wa` / `aw` / `laysa` |
| Cast | `adad(3.7)`  `ashri(2)` |
| Comments | `## line`  `#* block *#` |
