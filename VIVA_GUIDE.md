# SmartLang Compiler: Viva Guide

This is our own study guide for the viva. It explains what we built, how every part works, why we made each design choice, and the questions we expect to be asked (with answers). If you understand everything in here, you can defend any line of the project.

**Team:** Muhammad Hamza Farooq (BSCS23057), Muhammad Adil (BSCS23199), Tabish Ali (BSCS22090)
**Course:** CS426 Compiler Construction, Instructor: M. Imran Shafi

---

## Contents

1. [The project in one minute](#1-the-project-in-one-minute)
2. [How to run it](#2-how-to-run-it)
3. [The big picture: the pipeline](#3-the-big-picture-the-pipeline)
4. [The SmartLang language](#4-the-smartlang-language)
5. [File by file: what each part holds](#5-file-by-file-what-each-part-holds)
6. [Full walkthrough of one program](#6-full-walkthrough-of-one-program)
7. [The grammar and why it looks like that](#7-the-grammar-and-why-it-looks-like-that)
8. [Error handling in every phase](#8-error-handling-in-every-phase)
9. [Symbol table and scopes](#9-symbol-table-and-scopes)
10. [Type checking rules](#10-type-checking-rules)
11. [Three address code generation](#11-three-address-code-generation)
12. [Design decisions we made (and why)](#12-design-decisions-we-made-and-why)
13. [Limitations (be honest about these)](#13-limitations-be-honest-about-these)
14. [Viva questions and answers](#14-viva-questions-and-answers)
15. [Live demo plan](#15-live-demo-plan)
16. [Quick cheat sheet](#16-quick-cheat-sheet)

---

## 1. The project in one minute

We built the **front-end of a compiler** for a small C-like language called **SmartLang**. A front-end reads source code, checks it for every kind of error, and translates it into an intermediate form. It does not produce machine code and it does **not run** the program.

Our compiler has four phases:

| Phase | File | Input | Output |
|---|---|---|---|
| 1. Lexical analysis | `lexer.py` | source text | list of tokens + lexical errors |
| 2. Syntax analysis | `parser.py` | tokens | parse tree + syntax errors |
| 3. Semantic analysis | `semantic.py` | parse tree | symbol tables + semantic errors |
| 4. Intermediate code | `codegen.py` | checked tree | three address code (TAC) |

`main.py` connects them. It runs the phases in order, prints everything, saves a copy to `<file>_output.txt`, and stops after the first phase that finds errors.

Three extra parts sit on top of the compiler:
- `ui/`: the **SmartLang Workbench**, a web page that runs on localhost. `python main.py` starts it.
- `shell.py`: an **interactive terminal interface** where you type code and watch every phase work, including each step the parser takes.
- `test_compiler.py` and `ui/test_ui.py`: **53 automated tests** (39 + 14) for every phase, the shell, the workbench and `main.py`.

Everything is plain Python 3 with **no external libraries**.

---

## 2. How to run it

| Command | What happens |
|---|---|
| `python main.py` | starts the **web workbench** on `http://127.0.0.1:8765/` and opens it in the browser |
| `python main.py sample.sl` | compiles that file in the terminal (the normal command line compiler) |
| `python main.py --cli` | finds the `.sl` files next to `main.py` and in `tests\`, lists them and asks which one to compile |
| `python main.py -i` | opens the interactive terminal shell |
| `python main.py --port 9000 --no-browser` | workbench on another port, without opening the browser |

- `sample.sl` sits next to `main.py` on GitHub, so a fresh clone can run `python main.py sample.sl` straight away. It uses every SmartLang feature (globals, const, recursion, else-if chain, both kinds of for loop, `++`/`--`, casts, `!`, `&&`/`||`, shadowing, a call used as a statement).
- The output is printed **and** saved next to the input as `<name>_output.txt`.
- Exit code: `0` if compilation succeeded, `1` if there were errors.

### The web workbench

`python main.py` starts a small web server that only listens on this computer (127.0.0.1) and opens the **SmartLang Workbench** in the browser. Press Ctrl+C in the terminal to stop it. No internet and no extra libraries are needed.

The page has three areas:
- **Left sidebar:** the four phases as a timeline (green = passed, red = failed, dashed = skipped) and the list of views.
- **Editor (top):** type code or pick an example. Errors are marked in the gutter and on the line. **Compile** (Ctrl+Enter) runs the compiler, or turn on **Live** to compile while typing.
- **Output (bottom):** the selected view.

| View | What it shows |
|---|---|
| Summary | how far the program got, with numbers for every phase |
| Tokens | the token table, searchable and filterable by type; click a row to highlight the lexeme in the editor |
| Parser steps | a **replay of the recursive descent parser**: play/pause or step with the arrow keys; shows the rule stack, the lookahead token (also highlighted in the editor) and the trace |
| Parse tree | drawn as a diagram (sideways or top-down) or as text; drag, zoom, click a node to find its line, download as SVG |
| Symbols & types | every scope, declaration, lookup and type check in order, and the symbol tables |
| TAC listing | the three address code, or **source line ↔ TAC** side by side |
| Problems | all errors grouped by phase; click one to jump to the line |
| Terminal output | exactly what `python main.py file.sl` would print |

Shortcuts: Alt+1 to Alt+8 switch views, Ctrl+O / Ctrl+S open and save a `.sl` file, `?` lists all shortcuts. There is a light and a dark theme.

### The interactive shell

```
python shell.py
```
or `python main.py -i`. Both can take a file to open: `python shell.py sample.sl`.

Lines you type are SmartLang code (the prompt shows the next line number). Lines that start with `:` are commands:

| Command | What it shows |
|---|---|
| `:example [name]` | loads an example: `sample`, `loop`, `lexical`, `syntax`, `semantic` |
| `:show` | the code with line numbers |
| `:edit N <code>`, `:insert N <code>`, `:delete N` / `:delete N-M`, `:clear` | change the code |
| `:load <file>`, `:save [file]` | read or write a `.sl` file |
| `:run` | one status line per phase (OK / FAILED / skipped) plus the errors |
| `:tokens` | phase 1: token table with line **and column** |
| `:trace` | phase 2: **every parser step**: each grammar rule entered (`>`), each token matched (`=`), each rule left with the node it built (`<`), syntax errors (`!`), rules that failed (`x`) and panic mode recovery (`~`, showing exactly which tokens were skipped) |
| `:trace brief` | the same, hiding the expression ladder (`orExpr ... unary`) so the statement structure is easier to read |
| `:tree` | phase 2: the parse tree (partial if there were syntax errors) |
| `:sem` | phase 3: every scope opened and closed, every declaration, every lookup (and which scope the name was found in), every operator type check, call check and return check |
| `:symbols` | phase 3: the symbol tables |
| `:tac` | phase 4: the three address code |
| `:gen` | phase 4: **each source line next to the TAC generated from it** |
| `:errors` | all errors |
| `:step` | walks through every phase, one screen at a time, waiting for Enter |
| `:help`, `:quit` | |

Long output is shown a screen at a time (Enter for more, `q` to stop). Colours are used in a real terminal and switched off automatically when output is redirected (or when `NO_COLOR` is set).

### Running the automated tests

```
python -m unittest test_compiler -v
python ui/test_ui.py
```

All 53 tests should pass (39 + 14). They cover each phase separately, the interactive shell, the workbench server, and `main.py` run as a real program.

A `.sl` file is just a text file containing a SmartLang program. The extension is a convention; the compiler will read any text file.

Our extra test files (kept locally in `tests\`, not on GitHub):

| File | What it shows |
|---|---|
| `valid_program.sl` | every feature: globals, const, recursion, else-if chain, nested for loops, casts, shadowing |
| `valid_small.sl` | int to float widening for a function argument, `!`, `&&`, unary minus, `%`, cast to char, `--` |
| `lexical_errors.sl` | 9 different bad lexemes |
| `syntax_errors.sl` | 7 syntax errors, all found in one run thanks to recovery |
| `semantic_errors.sl` | 15 semantic errors covering every required check |

---

## 3. The big picture: the pipeline

```
 source.sl
    |
    v
+-----------+  tokens  +-----------+  parse tree  +-------------+  checked tree  +-----------+
|  lexer.py | -------> | parser.py | -----------> | semantic.py | -------------> | codegen.py|
+-----------+          +-----------+              +-------------+                +-----------+
    |                       |                          |                              |
 token table            parse tree               symbol tables                  three address
 lexical errors         syntax errors            semantic errors                    code
```

**Why stop at the first phase with errors?** If the tokens are broken, the parser would produce nonsense errors. If the syntax is broken, the tree is incomplete, so type checking it would also produce misleading errors. Inside one phase, though, we report **all** the errors, not just the first.

---

## 4. The SmartLang language

### Features

- **Types:** `int`, `float`, `char`, `bool`
- **Keywords:** `int float char bool const if else for while return true false`
- **Arithmetic:** `+ - * / %` and brackets
- **Relational / equality:** `< <= > >= == !=`
- **Logical:** `&& || !`
- **Increment / decrement:** `i++`, `i--` (only as a statement or as the for-loop update)
- **Casts:** `(int) x`, `(float) n`, `(char) 65`, `(int) 'a'`
- **Declarations:** `int a;`, `int a = 5;`, `int a, b = 2, c;`, `const float PI = 3.14;`
- **Global variables** (declared outside functions)
- **if / else if / else**, where every branch must use `{ }`
- **for loops**: `for (init; condition; update) { ... }`
- **Functions:** `type name(type p1, type p2) { ... return value; }`, with recursion allowed
- **Comments:** `// line` and `/* block */`

### Things SmartLang deliberately does NOT have

- `while` loops: the word is reserved (it's in the keyword list), but using it gives a clear syntax error
- `void` functions: every function must return a value
- Strings, arrays, pointers
- `+=`, `-=`
- `if` without braces
- Nested functions
- Chained comparisons like `a < b < c`

### A sample program

```c
const int LIMIT = 5;

int factorial(int n) {
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

int main() {
    int total = 0;
    for (int i = 1; i <= LIMIT; i++) {
        total = total + factorial(i);
    }
    float avg = total / 2.0;
    int whole = (int) avg;
    return whole;
}
```

---

## 5. File by file: what each part holds

### 5.1 `lexer.py`: the Lexical Analyzer

**Job:** turn a stream of characters into a list of tokens and report invalid lexemes with their line number.

**Main pieces:**

| Name | What it does |
|---|---|
| `KEYWORDS`, `TYPE_KEYWORDS` | sets of reserved words |
| `TWO_CHAR_OPERATORS`, `ONE_CHAR_OPERATORS`, `DELIMITERS` | the symbols we recognise |
| `ESCAPES` | allowed escapes in char literals: `\n \t \0 \\ \' \"` |
| `class Token` | one token: `kind`, `value`, `line`, `col` |
| `class Lexer` | the scanner itself |
| `peek(ahead)` | look at a character without consuming it |
| `advance()` | consume one character and update the line/column counters |
| `tokenize()` | **main loop**: looks at the current character and decides what to read |
| `skip_block_comment()` | skips `/* ... */`, and reports it if it is never closed |
| `read_word()` | reads identifiers and keywords; catches `total$`-style bad identifiers |
| `read_number()` | reads ints and floats; catches `2nd`, `12.5.3`, `5.`, `.5` |
| `read_char()` | reads `'a'` or `'\n'`; catches `''`, `'ab'`, unclosed quotes, bad escapes |
| `read_bad_string()` | SmartLang has no strings, so `"..."` is reported and skipped |
| `tokenize(source)` | helper that returns `(tokens, errors)` |
| `format_tokens()` | prints the token table |

**Token kinds:** `KEYWORD`, `IDENTIFIER`, `INT_LITERAL`, `FLOAT_LITERAL`, `CHAR_LITERAL`, `OPERATOR`, `DELIMITER`, plus `EOF` at the end (which makes the parser simpler because it never runs off the end of the list).

**How `tokenize()` decides:**

| Current character | Action |
|---|---|
| space, tab, newline | skip |
| `//` | skip to end of line |
| `/*` | skip block comment |
| letter or `_` | `read_word()` |
| digit, or `.` followed by digit | `read_number()` |
| `'` | `read_char()` |
| `"` | `read_bad_string()` (error) |
| two-char operator (`==`, `<=`, `&&`, `++` ...) | emit it (checked **before** single-char operators, which gives the **longest match**) |
| single-char operator | emit it |
| delimiter `( ) { } ; ,` | emit it |
| lone `&` or `\|` | error: "did you mean `&&`?" |
| anything else (`@`, `#`, `$` ...) | error: invalid character |

**Important behaviours:**
- `true` and `false` are tokenized as **KEYWORD** (because the assignment lists them as keywords). The parser turns them into bool literals.
- `-5` is two tokens: `-` and `5`. The minus is handled by the parser as unary minus.
- Keywords are case-sensitive: `Int` is an identifier, not a keyword.
- After an error, the lexer skips the bad lexeme and keeps scanning, so it finds every lexical error in one run.
- `2nd` is reported as **one** malformed number instead of `2` followed by identifier `nd`. That's deliberate: a number with letters glued to it is almost always a typo, and splitting it would give a confusing syntax error later.

---

### 5.2 `parser.py`: the Syntax Analyzer

**Job:** check that the tokens follow the grammar, build the parse tree, and recover from syntax errors.

**Type of parser:** hand-written **recursive descent** (top-down, predictive, no backtracking). Every grammar rule is one method.

**`class Node`** is one parse tree node:
- `kind`: which rule made it (`FuncDecl`, `If`, `BinOp`, ...)
- `value`: name or operator (`"main"`, `"+"`)
- `children`: sub-nodes
- `line`: source line, used in error messages
- `dtype`: declared type (for declarations, params, literals and casts)
- `is_const`: for `const` declarations
- `etype`: expression type, **filled in later by the semantic analyzer**
- `symbol`: link to the symbol table entry, **filled in later by the semantic analyzer**

**Node kinds:**

| Kind | Meaning | Children |
|---|---|---|
| `Program` | whole file | globals and functions |
| `FuncDecl` | function (value = name, dtype = return type) | `ParamList`, `Block` |
| `ParamList` / `Param` | parameters | - |
| `Block` | `{ ... }` | statements |
| `VarDecl` | declaration (dtype, is_const) | one `VarItem` per name |
| `VarItem` | one declared name | optional initial value |
| `Assign` | `x = expr` | the expression |
| `IncDec` | `i++` / `i--` | - |
| `If` | if statement | condition, then-block, optional else (a `Block` or another `If`) |
| `For` | for loop | init, condition, update, body |
| `Return` | return | the expression |
| `CallStmt` | a call used as a statement | the `Call` |
| `Call` | function call (value = name) | arguments |
| `BinOp` / `UnaryOp` | operators | operands |
| `Cast` | `(type) expr` | the expression |
| `Literal` / `Var` | leaves | - |

**Helper methods:**

| Method | Purpose |
|---|---|
| `current()`, `peek(n)`, `previous()`, `advance()`, `at_end()` | move through the token list |
| `check(v)` | is the current token `v`? |
| `match(*v)` | if the current token is one of `v`, consume it |
| `expect(v, what)` | consume `v` or report "expected 'v' ...". A missing `;` or `)` is reported on the **previous token's line** (where the programmer forgot it) |
| `fail(msg)` | record a syntax error and raise `ParseError` |
| `synchronize()` | panic mode recovery (see section 8) |

**Rule methods:** `parse_program`, `top_level`, `function`, `param`, `block`, `statement`, `skip_while`, `var_decl`, `assignment`, `update`, `if_stmt`, `for_stmt`, `return_stmt`, `expression`, `or_expr`, `and_expr`, `eq_expr`, `rel_expr`, `add_expr`, `mul_expr`, `unary`, `primary`, `call`.

**`binary_level(next_level, ops)`** is a shared helper for all left-associative operator levels. It parses one operand, then while the next token is one of `ops`, it parses another operand and builds a `BinOp` with the old tree on the left. That loop is what makes `a - b - c` group as `(a - b) - c`.

**How `statement()` decides what to parse** (one-token lookahead, sometimes two):

| Current token | Parsed as |
|---|---|
| type keyword or `const` | declaration |
| `if` / `for` / `return` | that statement |
| `while` | `skip_while()`: one error, then skip the whole loop |
| `else` | error: else without if |
| `{` | nested block |
| identifier followed by `(` | function call statement |
| identifier followed by `++`/`--` | increment statement |
| identifier (anything else) | assignment |

**`top_level()`**: a global variable and a function both start with `type ID`. The parser peeks at the **third** token: if it is `(`, it is a function.

**`unary()` and casts:** `(int) x` and `(x)` both start with `(`. The parser checks whether the next two tokens are a type keyword and `)`. If so it is a cast, otherwise it is a bracketed expression.

**`format_tree()`** draws the tree with ASCII branches (`|--`, `` `-- ``) so it looks the same in every terminal and pastes cleanly into the report.

**Is it really a parse tree?** It is a parse tree with the single-child chains collapsed. In the full grammar, the expression `5` would be `expr → orExpr → andExpr → eqExpr → relExpr → addExpr → mulExpr → unary → primary → 5`, eight useless nodes. We skip the levels that only pass one child upward, so the tree shows the real structure. (Some books would call this an abstract syntax tree; ours keeps statement and declaration nodes that mirror the grammar rules.)

---

### 5.3 `semantic.py`: the Semantic Analyzer

**Job:** build scoped symbol tables and check the meaning of the program (types, declarations, scopes, function calls, returns).

**Classes:**

| Class | Holds |
|---|---|
| `Symbol` | `name`, `kind` (variable / constant / parameter / function), `dtype`, `line`, `is_const`, `params` (list of parameter types, for functions), `tac_name` (unique name used in TAC) |
| `Scope` | `name`, `parent`, `level`, `symbols` (a dict). `lookup(name)` searches this scope, then the parent, then its parent, up to global |
| `SemanticAnalyzer` | the walker. Holds `errors`, `scopes` (every scope ever opened, for printing), `current` scope, `current_function`, `name_counts` |

**Key methods:**

| Method | What it does |
|---|---|
| `analyze(tree)` | **Pass 1:** registers every function signature in the global scope. **Pass 2:** visits globals and function bodies in order. At the end, checks that `main` exists |
| `open_scope` / `close_scope` | push and pop a scope |
| `declare(symbol)` | adds to the **current** scope; error if the name is already in the **same** scope. Gives shadowed names a unique `tac_name` like `total_2` |
| `find_variable(name)` | lookup for reading or writing; reports undeclared names, or using a function name as a variable |
| `visit_function` | opens the function scope, declares params, visits the body, then calls `always_returns` |
| `always_returns(node)` | true if every path returns (see below) |
| `visit_var_decl` | checks the initial value's type, that `const` has a value, then declares the name |
| `visit_assign` | variable exists, is not const, and the types are compatible |
| `visit_incdec` | variable exists, is not const, and is int or float |
| `visit_if` / `visit_for` | condition must be `bool`; each block gets its own scope |
| `visit_return` | the returned type must fit the function's declared return type |
| `expr_type` / `compute_type` | works out an expression's type and **stores it on the node** (`node.etype`) for the code generator |
| `binary_type` | the operator type rules (section 10) |
| `check_call` | the function exists, is a function, the argument count is equal and each argument type is compatible |
| `assignable(target, source)` | the single compatibility rule: same type, or int into float |
| `cast_hint` | adds "use (int)" to an error message when a cast would fix it |
| `format_symbol_tables` | prints every scope as an indented table |

**Why two passes over the functions?** Pass 1 records all function signatures first, so a function can call another function written **later** in the file, and can call **itself** (recursion), because its signature is already known before its body is checked.

**Why is the variable declared after checking its initializer?** So `int x = x + 1;` reports that `x` is used but never declared (unless an outer `x` exists). This matches C's intuition that you can't use a variable in its own initialization.

**The `error` type:** when part of an expression already has an error, its type becomes `"error"`, and `"error"` is accepted everywhere. This stops one mistake from causing a cascade of follow-up messages.

**`always_returns` rules:**
- `Return` → yes
- `Block` → yes if **any** statement in it always returns
- `If` with `else` → yes if **both** branches always return
- `If` without `else` → no (the condition might be false)
- `For` → no (the body might run zero times)

---

### 5.4 `codegen.py`: the Intermediate Code Generator

**Job:** turn the checked tree into three address code.

**`class TACGenerator`:**

| Method | What it does |
|---|---|
| `new_temp()` | `t1, t2, ...` (one counter for the whole program, so every temp is unique) |
| `new_label()` | `L1, L2, ...` |
| `emit(line)` / `place_label(L)` | add an instruction / a label |
| `name_of(node)` | the variable's TAC name (uses `tac_name`, so shadowed variables don't clash) |
| `generate(tree)` | globals first (under `globals:`), then each function |
| `gen_function` | `function name(params):` ... `end function name` |
| `gen_statement` | dispatches on node kind |
| `gen_var_decl` | `x = value` for declarations that have a value (a declaration without a value produces no code) |
| `gen_if` / `gen_if_chain` | if / else-if / else with one shared end label |
| `gen_for` | init, top label, condition test, body, update, `goto` top, end label |
| `jump_if_false` / `jump_if_true` | **short-circuit jumping code** for conditions; they call each other for `&&`, `\|\|`, `!` |
| `relational_operands` | evaluates both sides of a comparison, widening to float if needed |
| `widen(place, from, to)` | emits `t = (float) x` when an int is used where a float is needed |
| `gen_expr` | returns the "place" (variable, literal or temp) that holds the value |
| `gen_bool_value` | for `&&`/`\|\|` used as a **value** (`bool ok = a && b;`): turns the jumps into `t = true` / `t = false` |
| `gen_call` | evaluates arguments, widens them to the parameter types, emits `param` lines then `t = call f, n` |
| `format_tac` | numbers the instructions (labels are not numbered) |

---

### 5.5 `main.py`: the Driver

| Name | What it does |
|---|---|
| `class Report` | `show()` prints a line **and** remembers it; `heading()`, `errors()`, `save()` |
| `compile_file(path, report)` | runs the phases in order and stops at the first phase with errors |
| `pick_source_file()` | for `--cli`: finds `.sl` files next to `main.py` and in `tests\`, and asks which one to compile |
| `open_shell(args)` | `python main.py -i [file]` opens the interactive shell instead |
| `open_workbench(args)` | `python main.py` with no file: starts `ui/server.py` on localhost (reads `--port` and `--no-browser`) |
| `main()` | reads arguments, sets UTF-8 output, compiles, saves `<name>_output.txt`, and sets the exit code |

### 5.6 `shell.py`: the Interactive Shell

The shell does **not** contain a second copy of the compiler. It reuses the real classes and **subclasses** them to record what they do, so the trace you see is the real compiler working:

| Name | What it does |
|---|---|
| `TracingParser(Parser)` | overrides `advance()` to log each matched token and `synchronize()` to log what panic mode skipped. Copies syntax errors into the trace as they happen |
| `make_traced(method, rule)` | wraps each grammar-rule method (`for_stmt`, `add_expr`, ...) so entering, leaving (with the node built) and failing are logged with the current depth. Applied to every rule in `RULE_NAMES` |
| `TracingAnalyzer(SemanticAnalyzer)` | overrides `open_scope`, `close_scope`, `declare`, `find_variable`, `binary_type`, `check_call`, `check_condition`, `visit_return` and `error` to write a note, then calls the real method |
| `OriginList` / `TracingGenerator(TACGenerator)` | the code list remembers which source line was being translated when each instruction was added. That's what powers `:gen` |
| `Compilation` | runs the four phases with the tracing classes, following the same stop-at-first-failing-phase rule as `main.py`, and keeps every result |
| `Shell` | the editor loop: `handle()` treats `:`-lines as commands and everything else as code. Each `cmd_*` method is one command. The result is cached until the code changes |

**Why subclass instead of adding print statements to the parser?** The compiler files stay clean and unchanged, and the trace is guaranteed to show what the real parser does. A test (`test_compilation_matches_plain_pipeline`) checks that the traced pipeline produces exactly the same TAC as the plain one.

### 5.7 `test_compiler.py`: the Tests

Plain `unittest`, no libraries. 39 tests in six groups:

| Group | Examples of what is checked |
|---|---|
| `LexerTests` | token classes, longest match (`<=`, `&&`, `++`), keywords need the whole word, comments skipped, a word or number at the very end of the file, eight kinds of bad lexeme with the right line numbers |
| `ParserTests` | precedence and left associativity in the tree, else-if nesting, cast vs bracket, recovery finds every error, `while` reported once, braces required, no chained comparisons |
| `SemanticTests` | every required check one at a time (13 cases), function checks (missing return path, argument count and type, return type), recursion and calling later functions, missing `main`, shadowing |
| `CodegenTests` | expression order, for loop layout, short-circuit `&&` / `\|\|` / `!`, `(float)` widening and casts, `param` / `call` |
| `ShellTests` | typing code and `:run`, editing commands, the parser trace and its brief mode, recovery in the trace, semantic steps, `:gen`, blocked phases after errors, `:step`, load/save/examples, unknown commands, end of input |
| `MainScriptTests` | runs `main.py` as a real program: compiles `sample.sl`, `-i` opens the shell, a missing file gives exit code 1 |

`ui/test_ui.py` adds 14 more: the bridge returns the same results as the compiler for valid, lexical, syntax and semantic examples, parser steps point at the right token, every TAC line points back to a real source line, the HTTP server answers and rejects bad requests, and `python main.py` really starts the server on localhost.

The tests found one real bug while we were writing them: when the last thing in a file was a number with no newline after it (e.g. `int x = 5`), the lexer crashed. The cause was that Python treats the empty string as part of every string (`"" in "._"` is `True`), so at end of file the loop kept going past the last character. It's fixed by checking that there is a character first, and a test now covers it.

### 5.8 `ui/`: the Web Workbench

| File | What it does |
|---|---|
| `server.py` | a tiny web server from Python's standard library. Serves the page and answers `GET /api/health`, `GET /api/samples` and `POST /api/compile`. Only listens on 127.0.0.1 and tries the next port if 8765 is busy |
| `bridge.py` | runs the **real** compiler (the same tracing classes the shell uses) and turns every result into plain JSON: tokens, parser steps with token positions, tree, scopes, semantic steps, TAC with source lines, errors and the console text |
| `index.html`, `style.css`, `app.js` | the page itself, plain HTML/CSS/JavaScript with no frameworks. The editor is a textarea with a highlighted layer behind it |
| `test_ui.py` | the 14 workbench tests |

**Important for the viva:** the web page does not contain a second compiler. Every result comes from `lexer.py`, `parser.py`, `semantic.py` and `codegen.py`, so the web page, the shell and the command line always agree. If the page is opened without the server (for example on GitHub Pages), it can load Python into the browser with Pyodide and run the same `.py` files there.

---

## 6. Full walkthrough of one program

Input:

```c
int main() {
    int x = 2 + 3 * 4;
    if (x > 10 && x != 15) {
        x = x - 1;
    }
    return x;
}
```

### Phase 1: tokens (36 in total, first lines shown)

```
No.  Line  Type            Lexeme
1    1     KEYWORD         int
2    1     IDENTIFIER      main
3    1     DELIMITER       (
4    1     DELIMITER       )
5    1     DELIMITER       {
6    2     KEYWORD         int
7    2     IDENTIFIER      x
8    2     OPERATOR        =
9    2     INT_LITERAL     2
10   2     OPERATOR        +
11   2     INT_LITERAL     3
12   2     OPERATOR        *
13   2     INT_LITERAL     4
14   2     DELIMITER       ;
...
```

### Phase 2: parse tree

```
Program
`-- FuncDecl: main -> int
    |-- ParamList
    `-- Block
        |-- VarDecl: int
        |   `-- VarItem: x
        |       `-- BinOp: +
        |           |-- Literal: 2 (int)
        |           `-- BinOp: *
        |               |-- Literal: 3 (int)
        |               `-- Literal: 4 (int)
        |-- If
        |   |-- BinOp: &&
        |   |   |-- BinOp: >
        |   |   |   |-- Var: x
        |   |   |   `-- Literal: 10 (int)
        |   |   `-- BinOp: !=
        |   |       |-- Var: x
        |   |       `-- Literal: 15 (int)
        |   `-- Block
        |       `-- Assign: x
        |           `-- BinOp: -
        |               |-- Var: x
        |               `-- Literal: 1 (int)
        `-- Return
            `-- Var: x
```

Notice that `*` sits **below** `+`. That's precedence in action: `mul_expr` is called from inside `add_expr`, so the multiplication is grouped first.

**How the parser got there (call sequence for `2 + 3 * 4`):**
`expression → or_expr → and_expr → eq_expr → rel_expr → add_expr`
`add_expr` calls `mul_expr`, which calls `unary` and `primary`, giving `2`. No `*` follows, so it returns `2`.
`add_expr` sees `+`, consumes it, and calls `mul_expr` again. That gets `3`, sees `*`, gets `4`, and builds `BinOp(*, 3, 4)`.
`add_expr` builds `BinOp(+, 2, BinOp(*, 3, 4))`.

### Phase 3: symbol tables

```
Scope: global  (level 0, parent: -)
  main        function   int    1     params()

    Scope: function main  (level 1, parent: global)
      x           variable   int    2

        Scope: if block at line 3  (level 2, parent: function main)
          (no symbols)
```

The checks performed here: `2 + 3 * 4` is int + int = int, which fits `int x`. `x > 10` is bool, `x != 15` is bool, and `bool && bool` is bool, so the if condition is fine. `x - 1` is int, so the assignment is fine. `return x` is int, which matches `int main`. The body ends with a return, so every path returns.

### Phase 4: three address code

```
function main():
   1  t1 = 3 * 4
   2  t2 = 2 + t1
   3  x = t2
   4  ifFalse x > 10 goto L1
   5  ifFalse x != 15 goto L1
   6  t3 = x - 1
   7  x = t3
L1:
   8  return x
end function main
```

- Lines 1–3: the expression is broken into one operator per instruction, innermost first.
- Lines 4–5: `&&` is **short-circuit**. If `x > 10` is false, we jump straight to `L1` and never test `x != 15`.
- No temporary is created for the conditions; they are tested directly in the jumps.

---

## 7. The grammar and why it looks like that

```
program     -> { function | varDecl }
function    -> type ID '(' [ params ] ')' block
params      -> type ID { ',' type ID }
block       -> '{' { statement } '}'
statement   -> varDecl | assign ';' | ifStmt | forStmt | returnStmt
             | call ';' | ID ('++' | '--') ';' | block
varDecl     -> [ 'const' ] type ID [ '=' expr ] { ',' ID [ '=' expr ] } ';'
assign      -> ID '=' expr
ifStmt      -> 'if' '(' expr ')' block [ 'else' ( ifStmt | block ) ]
forStmt     -> 'for' '(' ( varDecl | assign ';' ) expr ';' update ')' block
update      -> ID '++' | ID '--' | assign
returnStmt  -> 'return' expr ';'
expr        -> orExpr
orExpr      -> andExpr { '||' andExpr }
andExpr     -> eqExpr  { '&&' eqExpr }
eqExpr      -> relExpr { ('==' | '!=') relExpr }
relExpr     -> addExpr [ ('<' | '<=' | '>' | '>=') addExpr ]
addExpr     -> mulExpr { ('+' | '-') mulExpr }
mulExpr     -> unary   { ('*' | '/' | '%') unary }
unary       -> ('-' | '!') unary | '(' type ')' unary | primary
primary     -> INT_LITERAL | FLOAT_LITERAL | CHAR_LITERAL | 'true' | 'false'
             | ID | call | '(' expr ')'
call        -> ID '(' [ expr { ',' expr } ] ')'
type        -> 'int' | 'float' | 'char' | 'bool'
```

`{ }` means zero or more, and `[ ]` means optional.

### Three transformations we applied

**1. Left recursion removed.**
The textbook rule `E → E + T | T` is left recursive. A recursive descent function for `E` would call `E` again before consuming any token, which recurses forever. We rewrote it as `E → T { + T }`, which is a **loop** in code, and the loop builds the tree left-to-right, so associativity stays left.

**2. Left factoring.**
When two alternatives start with the same symbols, a predictive parser can't choose between them. For example, assignment, call and increment all start with `ID`. Instead of separate rules, the parser reads the shared prefix and decides from the next token (`=`, `(`, `++`/`--`). Same for function vs global variable: the parser looks for `(` after `type ID`.

**3. Precedence by layering.**
Each precedence level is its own rule. A rule only calls the next-tighter level, so tighter operators end up deeper in the tree.

| Level | Operators | Associativity |
|---|---|---|
| 1 (lowest) | `\|\|` | left |
| 2 | `&&` | left |
| 3 | `== !=` | left |
| 4 | `< <= > >=` | none (cannot chain) |
| 5 | `+ -` | left |
| 6 | `* / %` | left |
| 7 (highest) | unary `-`, `!`, cast | right |

### else-if without a special rule

`else ( ifStmt | block )`: after `else`, another full `if` statement can follow. An `else if` chain is just an `If` nested inside the else part of the previous `If`, and recursion handles any length of chain.

### Is it LL(1)?

Almost every decision needs one token of lookahead. Two places peek further:
- cast vs bracket: `(` followed by a type and `)`, which is two tokens ahead
- function vs global variable: the third token is `(`

These are **fixed, bounded** lookaheads, so the parser is still predictive and **never backtracks**. You could say it is LL(1) except for those two small LL(2)/LL(3) decisions.

### Why the `for` loop only?

The assignment says "for loop OR while loop". We picked `for` because it has three parts (init, condition, update). That means it exercises declarations, conditions and assignments in one construct, and it produces more interesting TAC. A `while` loop can always be written as a `for`.

---

## 8. Error handling in every phase

### Lexical
- Every bad lexeme is recorded with its line number, skipped, and scanning continues.
- All lexical errors are listed in one run.

Examples from `lexical_errors.sl`:
```
Lexical error at line 3: malformed number '2nd'
Lexical error at line 4: malformed number '12.5.3'
Lexical error at line 5: character literal 'ab' has more than one character
Lexical error at line 6: invalid identifier 'total$'
Lexical error at line 6: invalid character '@'
Lexical error at line 7: invalid operator '&' (did you mean '&&'?)
Lexical error at line 8: empty character literal ''
Lexical error at line 9: malformed float '5.' (digits needed on both sides of '.')
Lexical error at line 10: comment opened here is never closed
```

### Syntax: panic mode recovery

1. The parser meets an unexpected token.
2. `fail()` records the message and raises `ParseError`.
3. The loop in `block()` (or `parse_program()` at the top level) catches it.
4. `synchronize()` skips tokens until a **safe restart point**: a `;` (consumed), a `{` or `}`, or a keyword that starts a statement (`int float char bool const if for while return`).
5. Parsing continues with the next statement.

**No infinite loops:** the loops remember the position before each statement. If an error happens and no token was consumed, they force one `advance()`.

**Line numbers for a missing `;`:** the error is noticed at the **next** token (often on the next line), but we report the line of the **previous** token, which is where the semicolon belongs.

Example from `syntax_errors.sl`:
```
Syntax error at line 2: expected ';' after the return value, found '}'
Syntax error at line 7: expected ')' to close the bracket, found ';'
Syntax error at line 8: expected '(' after 'if', found 'x'
Syntax error at line 11: 'while' is reserved but SmartLang only supports 'for' loops
Syntax error at line 14: expected ')' to close the for header, found '{'
Syntax error at line 17: expected a value, variable or '(' in the expression, found ';'
Syntax error at line 18: 'else' without a matching 'if', found 'else'
```

### Semantic
- Every check adds a message and the walk continues.
- The `"error"` type prevents cascades.
- Messages suggest fixes where possible ("use (int)").

---

## 9. Symbol table and scopes

### When a new scope opens

| Construct | Scope name printed |
|---|---|
| start of program | `global` |
| each function (params **and** the body's top-level variables share it) | `function name` |
| if block / else block | `if block at line N` / `else block at line N` |
| for header (holds the loop variable) | `for loop at line N` |
| for body | `for body at line N` |
| a bare `{ }` block | `block at line N` |

### Lookup

`Scope.lookup(name)` searches the current scope's dictionary, and if the name isn't found it moves to `parent`, and so on up to global. The first match wins, which is exactly how **shadowing** works.

### Rules enforced

- **Redeclaration** is an error only in the **same** scope. `int a; int a;` in one block is an error. Declaring `a` again in an inner block is allowed (shadowing).
- Since params and the function body share a scope, `int f(int a) { int a; ... }` **is** a redeclaration error, the same as in C.
- **Scope violation:** a variable declared in an inner block can't be used after that block closes. It is reported as undeclared, because by then it really is out of scope.
- **Globals** must be declared before the code that uses them (they are processed in order). **Functions** can be used anywhere because of the first pass.

### Why `tac_name`? (`total` becomes `total_2`)

In TAC there are no scopes, just names. If an inner block declares its own `total`, the TAC needs a different name or the two would collide. The analyzer counts how many times each name has been declared in the whole program, and the second one becomes `total_2`, the third `total_3`, and so on. (This counts across the whole program, so a name reused in a different function also gets a suffix. It's harmless; it just keeps every TAC name unique.)

---

## 10. Type checking rules

| Construct | Allowed | Result |
|---|---|---|
| `+ - * /` | int/float with int/float | `float` if either is float, else `int` |
| `%` | int with int **only** | `int` |
| `< <= > >=` | numeric with numeric, **or** char with char | `bool` |
| `== !=` | same type, or numeric with numeric | `bool` |
| `&& \|\| !` | bool only | `bool` |
| unary `-` | int or float | same type |
| assignment / initialization | same type, or **int into float** (widening) | - |
| float into int | **error** unless cast | - |
| cast `(T) e` | int↔float, int↔char, or the same type | `T` |
| if / for condition | must be `bool` | - |
| `return e` | `e` must be assignable to the return type | - |
| function call | declared, a function, right argument count, each argument assignable to its parameter | the return type |

Things that are **errors** in SmartLang (unlike C):
- `if (a)` where `a` is int: conditions must be bool
- `int + bool`: bool is not a number
- `char + int`: no char arithmetic (cast it: `(int) c + 1`)
- `char c = 65;`: needs `(char) 65`
- `c == 1` where `c` is char: compare with `'A'` or cast
- casting bool to or from anything else

Errors we do **not** detect (runtime problems, not front-end ones): division by zero, overflow, infinite loops.

---

## 11. Three address code generation

### Instruction forms

| Form | Example |
|---|---|
| binary op | `t1 = a + b` |
| unary op | `t2 = minus x`, `t3 = not flag` |
| conversion | `t4 = (float) n`, `t5 = (int) avg` |
| copy | `x = t1` |
| jump | `goto L3` |
| conditional jump | `if a < b goto L1`, `ifFalse x > 10 goto L2`, `ifFalse flag goto L2` |
| call | `param x`, then `t6 = call f, 2` (value used) or `call f, 2` (statement) |
| return | `return t7` |
| function boundaries | `function f(a, b):` ... `end function f` |

### Patterns

**if / else-if / else:**
```
    ifFalse cond1 goto L2
    ...then part...
    goto L1
L2:
    ifFalse cond2 goto L3
    ...else-if part...
    goto L1
L3:
    ...else part...
L1:
```

**for loop:**
```
    init
Lstart:
    ifFalse cond goto Lend
    body
    update
    goto Lstart
Lend:
```

**Short-circuit `A && B`** (jump to F when false):
```
    ifFalse A goto F
    ifFalse B goto F
```

**Short-circuit `A || B`** (jump to F when false):
```
    if A goto Skip        ; A true means the whole thing is true, skip testing B
    ifFalse B goto F
Skip:
```

**`!A`**: no instruction at all. We just swap `jump_if_false` and `jump_if_true`.

**`&&`/`||` used as a value:**
```
    ifFalse A goto L1
    ifFalse B goto L1
    t1 = true
    goto L2
L1:
    t1 = false
L2:
    ok = t1
```

**Implicit widening:** when an int meets a float (`rate * k`, `float f = 3;`, passing an int to a float parameter), the generator inserts `t = (float) k` first, using the `etype` stored by the semantic analyzer.

**`i++`** becomes `i = i + 1`, and **`n--`** becomes `n = n - 1`.

---

## 12. Design decisions we made (and why)

| Decision | Why |
|---|---|
| Python, no libraries | easy to read and run anywhere; nothing hidden in a library |
| Hand-written recursive descent | one method per rule, so it's easy to explain, gives good error messages and makes recovery simple. A table-driven LL(1) or LR parser would need parse tables that are hard to read or debug by hand |
| `for` only | covers init, condition and update; richer TAC |
| `while` reserved but rejected | it's in the keyword list from the assignment, so we can't allow it as an identifier; we give a helpful message instead |
| No `void` | the spec says functions end on `return`, and the type list has no void |
| C-style casts | the spec hints at "assigning float to int without cast", so a cast must exist |
| int→float implicit, float→int needs cast | widening never loses data; narrowing can, so the programmer must say it explicitly |
| Conditions must be bool | stricter than C; catches `if (x = 5)`-style mistakes and makes bool a real type |
| `char` comparison only | cleaner type rules; arithmetic needs a cast to int |
| `%` only on ints | the same as C |
| No chained comparisons | `a < b < c` would compare a bool with a number, which is almost always a bug |
| Braces required on if/else/for | removes the "dangling else" ambiguity completely |
| Stop after the first failing phase | later phases would only produce misleading errors |
| Functions registered first | allows recursion and calling functions defined later |
| ASCII tree and plain text output | looks right in every terminal and pastes cleanly into the report |
| Output saved to a file | easy to attach as evidence |

---

## 13. Limitations (be honest about these)

- Only `for` loops (no `while` / `do-while`).
- No strings, arrays, pointers, `void`, `+=`, `switch`, `break`, `continue`.
- `i++` only as a statement, not inside expressions.
- Stops after the first phase with errors (e.g. no type checks if there's a syntax error).
- No optimization: you may see a `goto` right after a `return` (dead code).
- No warnings for unused variables or unreachable code.
- Runtime errors (division by zero, overflow, infinite loops) are not detected; that's not a front-end job.
- The TAC is not executed; there is no back-end or interpreter.

**Future work:** while loops, warnings, TAC optimizations (constant folding, dead code removal), and a back-end or virtual machine to actually run the TAC.

---

## 14. Viva questions and answers

### A. General compiler concepts

**Q1. What is a compiler? How is it different from an interpreter?**
A compiler translates the whole program into another language (usually lower level) before running it. An interpreter executes the program directly, statement by statement. Our project is the front-end of a compiler: it translates SmartLang into three address code.

**Q2. What are the phases of a compiler?**
Lexical analysis, syntax analysis, semantic analysis, intermediate code generation, optimization, and target code generation. The symbol table and error handler are used by all phases. We implemented the first four.

**Q3. What is the front-end and what is the back-end?**
The front-end (analysis) understands and checks the source program and is language-dependent. The back-end (synthesis) optimizes and generates machine code and is machine-dependent. The intermediate code is the bridge between them, so one front-end can be paired with many back-ends.

**Q4. Why have an intermediate representation at all?**
It separates the language from the machine. With N languages and M machines, you need N front-ends and M back-ends instead of N×M compilers. TAC is also easy to optimize.

**Q5. What is a token, a lexeme and a pattern?**
A **lexeme** is the actual text (`count`). A **token** is its category (`IDENTIFIER`). A **pattern** is the rule describing which lexemes belong to a token (a letter or `_` followed by letters, digits or `_`).

### B. Lexical analysis

**Q6. How does your lexer work?**
It walks the source one character at a time in `tokenize()`. Based on the current character, it calls a reader: `read_word` for identifiers and keywords, `read_number` for numbers, `read_char` for char literals. Operators and delimiters are matched directly. It keeps line and column counters in `advance()` so every token and error has a line number.

**Q7. How do you tell a keyword from an identifier?**
`read_word` reads the whole word first, then checks if it's in the `KEYWORDS` set. If it is, it's a KEYWORD; otherwise it's an IDENTIFIER. That's why `integer` is an identifier even though it starts with `int`: we read the whole word before deciding.

**Q8. What is the longest match rule? Where do you use it?**
When several tokens could match, take the longest one. We check two-character operators (`<=`, `==`, `&&`, `++`) before single-character ones, so `<=` is one token, not `<` followed by `=`. Reading whole words and whole numbers is also longest match.

**Q9. Did you use regular expressions or a DFA?**
We hand-coded the scanner. Each `read_*` method behaves like a small DFA: it stays in a state (reading digits, reading the fraction, ...) and moves on depending on the next character. The token patterns could be written as regular expressions, e.g. identifier `[A-Za-z_][A-Za-z0-9_]*`, int `[0-9]+`, float `[0-9]+\.[0-9]+`.

**Q10. Which lexical errors do you detect?**
Invalid characters (`@`, `#`), invalid identifiers (`total$`), a single `&` or `|`, malformed numbers (`2nd`, `12.5.3`), malformed floats (`5.`, `.5`), empty, multi-character or unclosed char literals, unknown escapes, string literals (not supported), and unclosed block comments. Each one comes with its line number.

**Q11. What happens after a lexical error?**
The bad lexeme is skipped and scanning continues, so all lexical errors are reported in one run. Then `main.py` stops before parsing.

**Q12. Why is `2nd` one error and not `2` plus the identifier `nd`?**
`read_number` keeps reading any letters glued to the digits and reports the whole thing as one malformed number. Splitting it would cause a confusing syntax error later, and a programmer almost certainly made a typo there.

**Q13. Are `true` and `false` keywords or literals?**
The assignment lists them as keywords, so the lexer marks them KEYWORD. The parser's `primary()` turns them into `Literal` nodes of type `bool`.

**Q14. How are comments handled?**
`//` skips to the end of the line. `/* */` skips until `*/`; if the file ends first, we report "comment opened here is never closed" with the starting line. Comments never become tokens.

### C. Syntax analysis

**Q15. What kind of parser did you build?**
A hand-written recursive descent parser. It is top-down and predictive, with no backtracking. Each grammar rule is one method, which calls the methods for the rules on its right-hand side.

**Q16. Why recursive descent and not LR?**
It maps directly to the grammar, so it's easy to read and explain, and it gives precise error messages. It is also easy to add recovery. LR parsers handle more grammars, but they need parse tables (usually from a tool like yacc) that are hard to debug by hand. Our grammar fits top-down parsing once left recursion is removed.

**Q17. What is left recursion and why is it a problem?**
A rule like `E → E + T` is left recursive. A recursive descent function for `E` would call itself before consuming any token, which recurses forever. We rewrote it as `E → T { + T }` and implemented the repetition with a while loop in `binary_level()`.

**Q18. If you removed left recursion, how is `a - b - c` still left-associative?**
The loop in `binary_level` takes the tree built so far as the **left** child of each new operator, so we get `(a - b) - c`.

**Q19. What is left factoring? Where did you need it?**
When two alternatives share a prefix, we factor it out so one token of lookahead can choose. Assignment, call and increment all start with `ID`, so we read the ID and look at the next token. A function and a global variable both start with `type ID`, so we look for `(`.

**Q20. How does your parser handle operator precedence?**
One grammar rule per precedence level, from `or_expr` (lowest) down to `unary` (highest). A level only calls the next tighter level, so higher-precedence operators end up deeper in the tree and are evaluated first.

**Q21. Is your grammar LL(1)?**
Nearly. Most decisions need one token. Telling a cast `(int) x` from a bracket `(x)` peeks two tokens ahead, and telling a function from a global variable peeks at the third token. These are fixed lookaheads with no backtracking, so the parser is still predictive.

**Q22. Is your grammar ambiguous? What about the dangling else?**
No. Precedence is fixed by the layered rules. The dangling-else problem can't happen because every `if`/`else` body must be a block in braces, so it's always clear which `if` an `else` belongs to.

**Q23. How do you handle `else if`?**
After `else`, the grammar allows either a block or another `ifStmt`. An else-if chain is just an `If` nested inside the previous `If`'s else part.

**Q24. What is a parse tree vs an abstract syntax tree? Which did you build?**
A parse tree shows every grammar rule used, including chains like `expr → orExpr → ... → primary`. An AST keeps only the meaningful structure. Ours is a parse tree with the single-child chains collapsed. It keeps one node per statement and declaration rule, but skips the empty expression levels, which would otherwise add eight nodes for a single number.

**Q25. How does syntax error recovery work?**
Panic mode. On an unexpected token, `fail()` records the error and raises `ParseError`. The statement loop catches it, and `synchronize()` skips tokens until a `;`, a brace, or a statement keyword. Then parsing continues. The syntax test file finds all 7 errors in one run.

**Q26. Can recovery get stuck in an infinite loop?**
No. The loops save the position before each statement. If an error happened without consuming any token, they force one token forward.

**Q27. Why is a missing semicolon reported on the line before?**
The parser only notices it at the next token, which is often on the next line. In `expect()`, for `;` and `)` we use the previous token's line, which is where the programmer actually forgot it.

**Q28. What happens with `if (x) y = 2;` (no braces)?**
Syntax error: "expected '{' to start a block". SmartLang requires braces.

**Q29. Why is `a < b < c` an error?**
`rel_expr` allows only one comparison. The first comparison would give a bool, and comparing a bool with a number is meaningless. The message suggests using `&&`.

**Q30. Can functions be nested?**
No. Inside a block, `int g() {` is parsed as a declaration, which fails at the `(` with "expected ';' after the declaration".

**Q31. Can you write `a = b = c`?**
No. In SmartLang, assignment is a statement, not an expression. It gives "expected ';' after the assignment".

### D. Semantic analysis

**Q32. Why do we need semantic analysis if the parser already checks the code?**
A context-free grammar can't express rules like "declare before use", "types must match" or "the argument count must match". The parser accepts `int x = true + 5;` because it's grammatically fine; the semantic analyzer rejects it.

**Q33. What is a symbol table? What does yours store?**
A data structure mapping each name to its information. Ours stores the name, kind (variable, constant, parameter, function), type, declaration line, whether it's const, the parameter types for functions, and a unique `tac_name`.

**Q34. How is your symbol table scoped?**
A chain of `Scope` objects. Each one has a dictionary of symbols and a pointer to its parent. Lookup checks the current scope and then walks up the parents to global. A new scope opens for every function, if/else block, for header, for body and bare block.

**Q35. Why a dictionary per scope instead of one big table?**
Each scope's lookup is O(1). Leaving a scope just means moving back to the parent, and redeclaration only needs checking in the current dictionary. We also keep every scope in a list so all of them can be printed at the end.

**Q36. What is shadowing? Is it allowed?**
Declaring the same name in an inner scope hides the outer one. Yes, it's allowed. Redeclaring in the **same** scope is an error. In TAC, the inner variable gets a different name (e.g. `total_2`) so they don't clash.

**Q37. How do you detect undeclared variables?**
`find_variable` calls `lookup`. If the name isn't found in any enclosing scope, it reports "'x' is used but never declared".

**Q38. Give an example of a scope violation your compiler catches.**
```c
{
    int inner = 1;
}
inner = 5;
```
After the block closes, its scope is gone, so `inner` is no longer visible and is reported as undeclared (line 34 in our semantic test).

**Q39. How does a function call itself (recursion) if it's still being checked?**
In the first pass, `analyze` registers every function's signature in the global scope before checking any body, so `factorial` is already in the table when its body calls it. This also lets a function call one defined later in the file.

**Q40. What does `int x = x + 1;` give?**
"'x' is used but never declared", because the initializer is checked **before** `x` is added to the table. (If an outer `x` existed, it would use that one.)

**Q41. How do you check function calls?**
`check_call`: the name must exist and be a function, the number of arguments must equal the number of parameters, and each argument's type must be assignable to its parameter's type (int can widen to float).

**Q42. How do you check return statements?**
`visit_return` checks that the returned expression's type is assignable to the function's declared return type. `always_returns` checks that every path ends in a return. An `if` without `else`, or a `for` loop, doesn't guarantee a return.

**Q43. Why is `float divide(...) { if (b != 0) { return a / b; } }` an error?**
If `b` is 0, the function reaches its end without returning. `always_returns` returns false for an `if` without `else`.

**Q44. What is type coercion? Which do you allow?**
Coercion is an automatic type conversion. We allow only int to float (widening), because it never loses information. Float to int would lose the fraction, so it needs an explicit cast `(int)`.

**Q45. Which casts are allowed?**
int↔float, int↔char, and casting to the same type. Anything with bool (other than bool to bool) is an error.

**Q46. What is the `error` type for?**
To avoid cascading errors. If `undeclaredVar + 1` already failed, the `+` would otherwise report another error, then the assignment another. Expressions with errors get type `error`, which is accepted everywhere, so you see one message per real mistake.

**Q47. Why must conditions be bool? C allows `if (x)`.**
It's a design choice for a stricter, safer language. It catches mistakes, and the assignment's "logical expressions" are expressions that return true/false. `if (a)` with int `a` gives "if condition must be a bool expression, got int".

**Q48. Can a constant be changed?**
No. `const` must be initialized when declared. Assigning to it, `++`/`--` on it, all give errors ("cannot assign to constant 'PI'").

**Q49. Is `main` required?**
Yes. If there is no `main` function, we report "program has no 'main' function".

### E. Intermediate code generation

**Q50. What is three address code?**
An intermediate form where each instruction has at most one operator and at most three addresses (two operands and a result), e.g. `t1 = a + b`. Control flow uses labels and jumps.

**Q51. What are temporaries and labels?**
Temporaries (`t1, t2, ...`) hold intermediate results of expressions. Labels (`L1, L2, ...`) mark jump targets. `new_temp()` and `new_label()` generate fresh ones from counters.

**Q52. Show the TAC for `x = a + b * c`.**
```
t1 = b * c
t2 = a + t1
x = t2
```

**Q53. How does your for loop translate?**
Init, then a start label, `ifFalse cond goto end`, the body, the update, `goto start`, then the end label.

**Q54. How do you translate if / else-if / else?**
Each condition jumps to the next branch when it is false. Each branch ends with `goto` to one shared end label. The last else runs if every condition failed.

**Q55. What is short-circuit evaluation? Do you implement it?**
Yes. In `A && B`, if A is false, B is never evaluated; in `A || B`, if A is true, B is skipped. `jump_if_false` and `jump_if_true` call each other to generate jumping code. `!` costs nothing: we just swap which jump we generate.

**Q56. Why don't you compute conditions into temporaries?**
Jumping code is shorter and faster: `ifFalse x > 10 goto L1` is one instruction, instead of `t1 = x > 10` followed by `ifFalse t1 goto L1`. When a comparison is used as a **value** (`bool b = x > 10;`), we do compute it into a temp.

**Q57. How are function calls translated?**
Evaluate every argument, emit `param` for each, then `t = call f, n`, where n is the number of arguments. Inside the function, `return value`. When the call is a statement, it's just `call f, n`.

**Q58. How do you handle int + float in TAC?**
The semantic phase stored each expression's type in `etype`. When `codegen` sees an int operand in a float operation (or an int passed to a float parameter), `widen()` emits `t = (float) x` first.

**Q59. Why does the TAC sometimes have `goto` right after `return`?**
For if-chains where every branch returns, the generator still emits the `goto end` after each branch. It's dead code but harmless. Removing it would be an optimization pass, which is outside the front-end.

**Q60. Why do some variables show up as `total_2` in the TAC?**
TAC has no scopes. A shadowed variable gets a unique name from the semantic phase so it doesn't overwrite the outer variable.

### F. Project and design questions

**Q61. Why Python?**
Readable, quick to write, and has built-in dictionaries and lists that suit symbol tables and token lists. It also needs no setup. Performance isn't important for small source files.

**Q62. Why did you stop compilation after the first phase with errors?**
Errors from a broken phase make the later phases report nonsense. Within each phase we report everything we find.

**Q63. How did you test the compiler?**
One file per category: two valid programs covering every feature, plus one file each with deliberate lexical, syntax and semantic errors. We checked every reported line and message by hand, and read through the TAC to confirm the control flow is right.

**Q64. What are the limitations?**
See section 13: for loops only, no strings or arrays, `++` only as a statement, no optimization or warnings, and no execution of the TAC.

**Q65. How would you add a `while` loop?**
Add the rule `whileStmt → 'while' '(' expr ')' block`. Add a `while_stmt()` method in the parser (replacing `skip_while`), a visit in semantic (condition must be bool, body in a new scope), and in codegen: start label, `ifFalse cond goto end`, body, `goto start`, end label. That's the same as `gen_for` without init and update.

**Q66. How would you add a new operator, say `+=`?**
Lexer: add `+=` to the two-char operators. Parser: in `statement()`, accept `ID += expr`, maybe by building an `Assign` node holding `BinOp(+, Var, expr)`. Semantic and codegen then work unchanged, because it becomes a normal assignment.

**Q67. What would the next phase after TAC be?**
Optimization (constant folding like `t1 = 3 * 4` becoming `12`, dead code removal, common subexpression elimination). Then target code generation: register allocation and instruction selection to produce assembly.

**Q68. What does each member's work cover?**
Decide this as a team before the viva so you all say the same thing. A natural split: one person on the lexer + `main.py`, one on the parser and grammar, one on semantic analysis + TAC, with the report shared. Everyone should still be able to explain the whole pipeline.

**Q69. How does the shell show the parser's steps without changing the parser?**
`TracingParser` is a subclass of `Parser`. Every grammar-rule method is wrapped by `make_traced`, which logs "enter rule", calls the original method, then logs "exit rule => node" (or "fail" if it raised `ParseError`). `advance()` is overridden to log each token matched, and `synchronize()` to log what panic mode skipped. Because it is the same parser code underneath, the trace is exactly what the real parser does.

**Q70. In the trace, why do you see `orExpr`, `andExpr` ... `unary` even for a single number?**
That's recursive descent with precedence layers: to parse any expression, the parser has to go down through every level until `primary` finds the number. `:trace brief` hides those levels.

**Q71. How did you test the project?**
Two ways. Five `.sl` programs exercise every feature and every kind of error from start to finish. On top of that, `test_compiler.py` and `ui/test_ui.py` have 53 unit tests for each phase, the shell, the workbench and `main.py`. Run them with `python -m unittest test_compiler -v` and `python ui/test_ui.py`. The tests found a real end-of-file bug in the lexer, which we fixed.

**Q72. What does `:gen` show and how does it work?**
Each source line followed by the TAC instructions generated from it. `TracingGenerator` keeps a stack of the line numbers of the statements being translated, and its code list (`OriginList`) records the top of that stack every time an instruction is added.

**Q73. Does the web workbench have its own compiler in JavaScript?**
No. The page only draws results. `python main.py` starts `ui/server.py`, the page sends the code to `POST /api/compile`, and `ui/bridge.py` runs our real Python phases and sends back JSON. So the page, the shell and the command line can never disagree.

**Q74. How does the parser replay know which token the parser is looking at?**
`bridge.py` subclasses the shell's `TracingParser` and stores the parser's position (`self.pos`) next to every logged step. For a match the token is the one just consumed, for every other step it is the current lookahead. The page highlights that token in the editor and in the input strip.

**Q75. Is it safe to run the server?**
It only listens on 127.0.0.1, so other computers cannot reach it. It accepts at most 512 KB per request, rejects anything that is not JSON with a `source` string, and never runs the SmartLang program, it only compiles it.

---

## 15. Live demo plan

1. `python main.py` opens the workbench with `sample.sl`. Show the Summary, then press **Parser steps** and play the replay, then the **Parse tree**, **Symbols & types** and **TAC listing** (switch to Source ↔ TAC). Pick `example: semantic` to show the errors in the editor and in Problems.
2. In the terminal, `python main.py tests\valid_program.sl` shows the same results as plain text (point out the `total_2` shadowing, the for loop and the else-if chain).
3. `lexical_errors.sl`: nine errors, each with its line.
4. `syntax_errors.sl`: seven errors in one run, which shows the recovery working.
5. `semantic_errors.sl`: fifteen errors covering every required check.
6. If the examiner wants to type their own code, open the shell (`python shell.py`), type it, and use `:run`. Then `:trace brief` shows how the parser read it, `:sem` shows the scopes and type checks, and `:gen` shows each line's TAC. Use `:edit N <code>` to introduce a mistake and `:run` again to show the error. `:step` walks through everything screen by screen.

Good mini programs to type live:

```c
int main() {
    int a = 5;
    float b = a * 2.5;
    int c = (int) b;
    return c;
}
```
(shows the widening `(float) a` in the TAC and an explicit cast)

```c
int main() {
    int a = 2.5;
    return a;
}
```
(semantic error: float into int without a cast)

---

## 16. Quick cheat sheet

- **Pipeline:** lexer → parser → semantic → codegen, driven by main.py
- **Lexer:** hand-coded scanner, longest match, 7 token kinds + EOF, errors with line numbers
- **Parser:** recursive descent, one method per rule, left recursion removed with loops, precedence by layers, panic mode recovery
- **Tree:** parse tree with single-child chains collapsed
- **Symbol table:** chain of scopes (dict + parent pointer), functions registered first
- **Types:** int→float allowed implicitly, float→int needs a cast, conditions must be bool, `%` ints only, char comparison only
- **Returns:** every path must return; if without else and for loops don't count
- **TAC:** temps `tN`, labels `LN`, short-circuit jumping code, `(float)` widening, `param`/`call`/`return`
- **Tests:** 2 valid, 9 lexical, 7 syntax, 15 semantic errors, all correct; 53 unit tests passing (`python -m unittest test_compiler -v` and `python ui/test_ui.py`)
- **Workbench:** `python main.py` → http://127.0.0.1:8765/, reuses the real compiler through `ui/bridge.py`
- **Shell:** `python shell.py`, then `:example`, `:run`, `:trace brief`, `:sem`, `:gen`, `:step`. Built by subclassing the real compiler classes
