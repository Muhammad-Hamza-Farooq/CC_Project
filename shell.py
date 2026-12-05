import os
import sys

from lexer import Lexer
from parser import Parser, ParseError, Node, format_tree
from semantic import SemanticAnalyzer, format_symbol_tables
from codegen import TACGenerator, format_tac

HERE = os.path.dirname(os.path.abspath(__file__))

RULE_NAMES = {
    "parse_program": "program", "top_level": "topLevel", "function": "function",
    "param": "param", "block": "block", "statement": "statement", "var_decl": "varDecl",
    "assignment": "assign", "update": "update", "if_stmt": "ifStmt", "for_stmt": "forStmt",
    "return_stmt": "returnStmt", "call": "call", "expression": "expr", "or_expr": "orExpr",
    "and_expr": "andExpr", "eq_expr": "eqExpr", "rel_expr": "relExpr", "add_expr": "addExpr",
    "mul_expr": "mulExpr", "unary": "unary", "primary": "primary",
}
EXPRESSION_LADDER = {"expr", "orExpr", "andExpr", "eqExpr", "relExpr", "addExpr", "mulExpr", "unary"}

EXAMPLES = {
    "loop": [
        "int main() {",
        "    int total = 0;",
        "    for (int i = 1; i <= 5; i++) {",
        "        if (i % 2 == 0 && i != 4) {",
        "            total = total + i * 2;",
        "        } else {",
        "            total = total - 1;",
        "        }",
        "    }",
        "    return total;",
        "}",
    ],
    "lexical": [
        "int main() {",
        "    int 2nd = 5;",
        "    float price = 12.5.3;",
        "    char c = 'ab';",
        "    int total = 3 @ 4;",
        "    return 0;",
        "}",
    ],
    "syntax": [
        "int main() {",
        "    int x = 5",
        "    if x > 3) {",
        "        x = x + 1;",
        "    }",
        "    int y = 4 * ;",
        "    return x;",
        "}",
    ],
    "semantic": [
        "int square(int n) {",
        "    return n * n;",
        "}",
        "",
        "int main() {",
        "    int a = 10;",
        "    float f = 2.5;",
        "    int b = f;",
        "    bool ok = a + true;",
        "    int s = square(2, 3);",
        "    c = 4;",
        "    return f;",
        "}",
    ],
}

COLORS = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33",
          "blue": "34", "magenta": "35", "cyan": "36"}


# a normal parser that also writes down every rule it enters, every token it matches and every recovery
class TracingParser(Parser):
    def __init__(self, tokens):
        super().__init__(tokens)
        self.depth = 0
        self.steps = []
        self.quiet = False
        self.reported = 0

    def log(self, action, text, line):
        self.flush()
        self.steps.append((self.depth, action, text, line))

    # copies any syntax errors recorded since the last step into the trace
    def flush(self):
        while self.reported < len(self.errors):
            self.steps.append((self.depth, "error", self.errors[self.reported], None))
            self.reported += 1

    def advance(self):
        tok = super().advance()
        if not self.quiet and tok.kind != "EOF":
            self.log("match", f"{tok.kind} '{tok.value}'", tok.line)
        return tok

    def synchronize(self):
        start = self.pos
        self.quiet = True
        super().synchronize()
        self.quiet = False
        skipped = " ".join(t.value for t in self.tokens[start:self.pos]) or "nothing"
        stop = self.current().value
        self.log("recover", f"panic mode: skipped [{skipped}], restarting at '{stop}'", self.current().line)


# wraps one grammar rule method so entering and leaving it shows up in the trace
def make_traced(method_name, rule):
    original = getattr(Parser, method_name)

    def traced(self, *args):
        tok = self.current()
        self.log("enter", f"{rule}   (next token '{tok.value}')", tok.line)
        self.depth += 1
        try:
            result = original(self, *args)
        except ParseError:
            self.depth -= 1
            self.log("fail", rule, self.current().line)
            raise
        self.depth -= 1
        built = f"  => {result.kind}" if isinstance(result, Node) else ""
        self.log("exit", f"{rule}{built}", self.previous().line)
        return result

    return traced


for _name, _rule in RULE_NAMES.items():
    setattr(TracingParser, _name, make_traced(_name, _rule))


# the semantic analyzer with notes about scopes, declarations, lookups and type checks
class TracingAnalyzer(SemanticAnalyzer):
    def __init__(self):
        super().__init__()
        self.steps = []

    def note(self, kind, text):
        level = self.current.level if self.current else 0
        self.steps.append((level, kind, text))

    def open_scope(self, name):
        super().open_scope(name)
        self.note("scope", f"open scope '{name}' (level {self.current.level})")

    def close_scope(self):
        self.note("scope", f"close scope '{self.current.name}'")
        super().close_scope()

    def declare(self, symbol):
        ok = super().declare(symbol)
        if ok:
            self.note("declare", f"declare {symbol.kind} '{symbol.name}' : {symbol.dtype}")
        return ok

    def error(self, line, msg):
        super().error(line, msg)
        self.note("error", f"line {line}: {msg}")

    # tells which scope a name was actually found in
    def scope_of(self, name):
        scope = self.current
        while scope and name not in scope.symbols:
            scope = scope.parent
        return scope.name if scope else "?"

    def find_variable(self, name, line):
        sym = super().find_variable(name, line)
        if sym:
            self.note("lookup", f"lookup '{name}' -> {sym.kind} {sym.dtype}, found in '{self.scope_of(name)}'")
        return sym

    def visit_function(self, node):
        self.note("check", f"checking body of function '{node.value}'")
        super().visit_function(node)

    def binary_type(self, node):
        result = super().binary_type(node)
        left, right = node.children
        self.note("type", f"'{node.value}': {left.etype} {node.value} {right.etype} -> {result}")
        return result

    def check_call(self, node):
        result = super().check_call(node)
        args = ", ".join(str(a.etype) for a in node.children)
        self.note("check", f"call {node.value}({args}) -> returns {result}")
        return result

    def check_condition(self, expr, where):
        super().check_condition(expr, where)
        self.note("check", f"{where} has type {expr.etype}")

    def visit_return(self, node):
        super().visit_return(node)
        func = self.current_function
        if func:
            self.note("check", f"return {node.children[0].etype} from '{func.name}' (declared {func.dtype})")


# a list that remembers which source line was being translated when each item was added
class OriginList(list):
    def __init__(self, generator):
        super().__init__()
        self.generator = generator
        self.origins = []

    def append(self, item):
        super().append(item)
        stack = self.generator.line_stack
        self.origins.append(stack[-1] if stack else None)


# the TAC generator, but every instruction is tagged with the source line it came from
class TracingGenerator(TACGenerator):
    def __init__(self):
        super().__init__()
        self.line_stack = []
        self.code = OriginList(self)

    def with_line(self, node, work):
        self.line_stack.append(node.line)
        try:
            work(node)
        finally:
            self.line_stack.pop()

    def gen_statement(self, node):
        self.with_line(node, super().gen_statement)

    def gen_function(self, node):
        self.with_line(node, super().gen_function)

    def gen_var_decl(self, node):
        self.with_line(node, super().gen_var_decl)


# runs all the phases once and keeps every result so the view commands can show them
class Compilation:
    def __init__(self, source):
        self.source = source
        self.source_lines = source.split("\n")
        self.tree = None
        self.parser = None
        self.analyzer = None
        self.generator = None
        self.syntax_errors = []
        self.semantic_errors = []
        self.code = []
        self.failed_at = None

        lexer = Lexer(source)
        self.tokens = lexer.tokenize()
        self.lex_errors = lexer.errors
        if self.lex_errors:
            self.failed_at = "lexical"
            return

        self.parser = TracingParser(self.tokens)
        self.tree = self.parser.parse_program()
        self.parser.flush()
        self.syntax_errors = self.parser.errors
        if self.syntax_errors:
            self.failed_at = "syntax"
            return

        self.analyzer = TracingAnalyzer()
        self.semantic_errors = self.analyzer.analyze(self.tree)
        if self.semantic_errors:
            self.failed_at = "semantic"
            return

        self.generator = TracingGenerator()
        self.code = self.generator.generate(self.tree)

    def errors(self):
        return self.lex_errors + self.syntax_errors + self.semantic_errors


def count_nodes(node):
    return 1 + sum(count_nodes(c) for c in node.children)


# the interactive editor: plain lines are code, lines starting with ':' are commands
class Shell:
    def __init__(self, out=None, inp=None, color=None, interactive=None):
        self.out = out or print
        self.inp = inp or input
        if color is None:
            color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        if interactive is None:
            interactive = sys.stdin.isatty() and sys.stdout.isatty()
        self.color = color
        self.interactive = interactive
        self.page_size = 32
        self.lines = []
        self.filename = None
        self.result = None
        self.commands = {
            "help": self.cmd_help, "h": self.cmd_help, "?": self.cmd_help,
            "show": self.cmd_show, "list": self.cmd_show, "ls": self.cmd_show,
            "clear": self.cmd_clear, "new": self.cmd_clear,
            "edit": self.cmd_edit, "insert": self.cmd_insert, "delete": self.cmd_delete, "del": self.cmd_delete,
            "load": self.cmd_load, "save": self.cmd_save, "example": self.cmd_example,
            "run": self.cmd_run, "tokens": self.cmd_tokens, "trace": self.cmd_trace, "tree": self.cmd_tree,
            "sem": self.cmd_semantic, "semantic": self.cmd_semantic, "symbols": self.cmd_symbols,
            "tac": self.cmd_tac, "gen": self.cmd_gen, "errors": self.cmd_errors, "step": self.cmd_step,
            "quit": self.cmd_quit, "q": self.cmd_quit, "exit": self.cmd_quit,
        }

    def paint(self, text, *styles):
        if not self.color or not styles:
            return text
        codes = ";".join(COLORS[s] for s in styles)
        return f"\033[{codes}m{text}\033[0m"

    def say(self, text="", *styles):
        self.out(self.paint(text, *styles))

    # prints long output a screen at a time when someone is actually sitting at the terminal
    def page(self, lines):
        for i, line in enumerate(lines):
            if self.interactive and i and i % self.page_size == 0:
                try:
                    answer = self.inp(self.paint("-- more (Enter to continue, q to stop) --", "dim"))
                except (EOFError, KeyboardInterrupt):
                    return
                if answer.strip().lower() == "q":
                    return
            self.out(line)

    def heading(self, title):
        self.say("")
        self.say(f"== {title} ==", "bold", "cyan")

    def banner(self):
        self.say("SmartLang interactive compiler shell", "bold", "cyan")
        self.say("Type SmartLang code line by line. Commands start with ':'  (:help for the list, :example to load one)", "dim")
        if self.lines:
            self.say(f"Loaded {self.filename} ({len(self.lines)} lines). Type :show to see it or :run to compile.", "dim")

    def prompt(self):
        return self.paint(f"{len(self.lines) + 1:>3} | ", "dim")

    def run(self):
        if self.color and os.name == "nt":
            os.system("")
        self.banner()
        while True:
            try:
                line = self.inp(self.prompt())
            except (EOFError, KeyboardInterrupt):
                self.out("")
                break
            if not self.handle(line):
                break
        self.say("Bye.", "dim")

    # one line of input: either a command or another line of code
    def handle(self, line):
        stripped = line.strip()
        if stripped.startswith(":"):
            parts = stripped[1:].split(maxsplit=1)
            if not parts:
                return True
            name = parts[0].lower()
            arg = parts[1] if len(parts) > 1 else ""
            command = self.commands.get(name)
            if command is None:
                self.say(f"Unknown command ':{name}'. Type :help to see the commands.", "red")
                return True
            return command(arg) is not False
        self.lines.append(line.rstrip("\r\n"))
        self.result = None
        return True

    # compiles the current code once and reuses the result until the code changes
    def compiled(self):
        if not self.lines:
            self.say("There is no code yet. Type some SmartLang, or use :example or :load <file>.", "yellow")
            return None
        if self.result is None:
            self.result = Compilation("\n".join(self.lines) + "\n")
        return self.result

    # explains why a phase has nothing to show when an earlier phase failed
    def reached(self, result, phase):
        order = ["lexical", "syntax", "semantic", "tac"]
        if result.failed_at and order.index(result.failed_at) < order.index(phase):
            self.say(f"The {result.failed_at} phase found errors, so this phase did not run. Use :errors to see them.", "yellow")
            return False
        return True

    def cmd_help(self, arg):
        self.heading("Commands")
        rows = [
            ("Editing", ""),
            (":show", "show the code with line numbers"),
            (":edit N <code>", "replace line N"),
            (":insert N <code>", "insert a new line before line N"),
            (":delete N  or  :delete N-M", "delete one line or a range"),
            (":clear", "start again with empty code"),
            (":load <file>  /  :save [file]", "read or write a .sl file"),
            (":example [name]", "load an example: sample, loop, lexical, syntax, semantic"),
            ("Compiling", ""),
            (":run", "compile and show a summary of every phase"),
            (":tokens", "phase 1: the token table with line and column"),
            (":trace [brief]", "phase 2: every step the parser takes (brief hides the expression ladder)"),
            (":tree", "phase 2: the parse tree"),
            (":sem", "phase 3: scopes opened, names declared and looked up, type checks"),
            (":symbols", "phase 3: the symbol tables"),
            (":tac", "phase 4: the three address code"),
            (":gen", "phase 4: each source line next to the TAC made from it"),
            (":errors", "all errors found"),
            (":step", "walk through every phase one screen at a time"),
            (":quit", "leave the shell"),
        ]
        for name, text in rows:
            if not text:
                self.say(name, "bold")
            else:
                self.say(f"  {self.paint(f'{name:<30}', 'green')}{text}")

    def cmd_show(self, arg):
        if not self.lines:
            self.say("(no code yet)", "dim")
            return
        title = self.filename or "current code"
        self.heading(f"{title} - {len(self.lines)} lines")
        self.page([f"{self.paint(f'{i:>3} |', 'dim')} {line}" for i, line in enumerate(self.lines, 1)])

    def cmd_clear(self, arg):
        self.lines = []
        self.filename = None
        self.result = None
        self.say("Code cleared.", "dim")

    def line_number(self, text, allow_end=False):
        limit = len(self.lines) + (1 if allow_end else 0)
        if not text.isdigit() or not 1 <= int(text) <= limit:
            self.say(f"Line number must be between 1 and {limit}.", "red")
            return None
        return int(text)

    def cmd_edit(self, arg):
        parts = arg.split(" ", 1)
        n = self.line_number(parts[0]) if parts[0] else None
        if n is None:
            self.say("Usage: :edit N <new code for that line>", "dim")
            return
        self.lines[n - 1] = parts[1] if len(parts) > 1 else ""
        self.result = None
        self.say(f"Line {n} is now: {self.lines[n - 1]}", "dim")

    def cmd_insert(self, arg):
        parts = arg.split(" ", 1)
        n = self.line_number(parts[0], allow_end=True) if parts[0] else None
        if n is None:
            self.say("Usage: :insert N <code>   (the new line becomes line N)", "dim")
            return
        self.lines.insert(n - 1, parts[1] if len(parts) > 1 else "")
        self.result = None
        self.say(f"Inserted line {n}.", "dim")

    def cmd_delete(self, arg):
        first, _, last = arg.strip().partition("-")
        a = self.line_number(first.strip()) if first.strip() else None
        b = self.line_number(last.strip()) if last.strip() else a
        if a is None or b is None or b < a:
            self.say("Usage: :delete N   or   :delete N-M", "dim")
            return
        del self.lines[a - 1:b]
        self.result = None
        self.say(f"Deleted {b - a + 1} line(s).", "dim")

    def cmd_load(self, arg):
        path = arg.strip().strip('"')
        if not path:
            self.say("Usage: :load <file.sl>", "dim")
            return
        if not os.path.isfile(path) and os.path.isfile(os.path.join(HERE, path)):
            path = os.path.join(HERE, path)
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except OSError:
            self.say(f"Could not open '{arg.strip()}'.", "red")
            return
        self.lines = text.replace("\r", "").rstrip("\n").split("\n")
        self.filename = os.path.basename(path)
        self.result = None
        self.say(f"Loaded {self.filename} ({len(self.lines)} lines).", "green")

    def cmd_save(self, arg):
        path = arg.strip().strip('"') or self.filename
        if not path:
            self.say("Usage: :save <file.sl>", "dim")
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        self.filename = os.path.basename(path)
        self.say(f"Saved {len(self.lines)} lines to {path}.", "green")

    def cmd_example(self, arg):
        name = arg.strip().lower() or "sample"
        if name == "sample":
            sample = os.path.join(HERE, "sample.sl")
            if os.path.isfile(sample):
                self.cmd_load(sample)
                return
            name = "loop"
        if name not in EXAMPLES:
            self.say(f"No example called '{name}'. Try: sample, {', '.join(EXAMPLES)}", "red")
            return
        self.lines = list(EXAMPLES[name])
        self.filename = f"example '{name}'"
        self.result = None
        self.say(f"Loaded example '{name}' ({len(self.lines)} lines). Try :show, :run or :step.", "green")

    # one status line per phase, with the errors of the phase that failed
    def cmd_run(self, arg):
        result = self.compiled()
        if not result:
            return
        self.heading("Compilation summary")
        phases = [
            ("1", "Lexical analysis", "lexical", result.lex_errors,
             lambda: f"{len(result.tokens) - 1} tokens"),
            ("2", "Syntax analysis", "syntax", result.syntax_errors,
             lambda: f"{count_nodes(result.tree)} tree nodes, {len(result.parser.steps)} parser steps"),
            ("3", "Semantic analysis", "semantic", result.semantic_errors,
             lambda: f"{len(result.analyzer.scopes)} scopes, {sum(len(s.symbols) for s in result.analyzer.scopes)} symbols"),
            ("4", "Intermediate code", "tac", [],
             lambda: f"{sum(1 for l in result.code if l.startswith('    '))} instructions, "
                     f"{result.generator.temp_count} temps, {result.generator.label_count} labels"),
        ]
        order = ["lexical", "syntax", "semantic", "tac"]
        stop = order.index(result.failed_at) if result.failed_at else 99
        for number, title, key, errors, detail in phases:
            index = order.index(key)
            label = f"  [{number}] {title:<20}"
            if index > stop:
                self.say(label + self.paint("skipped", "dim"))
            elif errors:
                self.say(label + self.paint(f"FAILED  {len(errors)} error(s)", "red", "bold"))
                for err in errors:
                    self.say(f"        {err}", "red")
            else:
                self.say(label + self.paint("OK", "green", "bold") + f"      {detail()}")
        self.say("")
        if result.failed_at:
            self.say("Fix the errors and :run again. :edit N <code> changes a line.", "yellow")
        else:
            self.say("Compiled successfully. Look inside with :tokens :trace :tree :sem :symbols :tac :gen or :step.", "green")

    def token_lines(self, result):
        lines = [self.paint(f"{'No.':<5}{'Line':<6}{'Col':<5}{'Type':<16}Lexeme", "bold"), "-" * 50]
        for i, tok in enumerate(result.tokens, 1):
            if tok.kind == "EOF":
                continue
            lines.append(f"{i:<5}{tok.line:<6}{tok.col:<5}{self.paint(f'{tok.kind:<16}', 'cyan')}{tok.value}")
        lines.append(f"\n{len(result.tokens) - 1} tokens")
        for err in result.lex_errors:
            lines.append(self.paint(err, "red"))
        return lines

    def cmd_tokens(self, arg):
        result = self.compiled()
        if not result:
            return
        self.heading("Phase 1 - tokens")
        self.page(self.token_lines(result))

    def trace_lines(self, result, brief):
        styles = {"enter": ("blue",), "exit": ("dim",), "match": ("green",), "fail": ("red",),
                  "error": ("red", "bold"), "recover": ("yellow", "bold")}
        marks = {"enter": ">", "exit": "<", "match": "=", "fail": "x", "error": "!", "recover": "~"}
        lines = [self.paint("step  line  action", "bold"),
                 self.paint("> enter rule   < leave rule (=> node built)   = token matched   "
                            "x rule failed   ! syntax error   ~ recovery", "dim")]
        n = 0
        depth = 0
        for _, action, text, line in result.parser.steps:
            rule = text.split()[0] if action in ("enter", "exit", "fail") else ""
            if brief and rule in EXPRESSION_LADDER:
                continue
            if action in ("exit", "fail"):
                depth -= 1
            n += 1
            where = f"{line:>4}" if line else "    "
            body = f"{'  ' * depth}{marks[action]} {text}"
            if action == "enter":
                depth += 1
            lines.append(f"{n:>4}  {where}  {self.paint(body, *styles[action])}")
        return lines

    def cmd_trace(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "syntax"):
            return
        brief = arg.strip().lower().startswith("b")
        self.heading("Phase 2 - parser trace" + (" (brief)" if brief else ""))
        self.page(self.trace_lines(result, brief))

    def tree_lines(self, result):
        lines = format_tree(result.tree).split("\n")
        if result.syntax_errors:
            lines.insert(0, self.paint("(partial tree - the statements with syntax errors were dropped)", "yellow"))
            lines += [self.paint(e, "red") for e in result.syntax_errors]
        return lines

    def cmd_tree(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "syntax"):
            return
        self.heading("Phase 2 - parse tree")
        self.page(self.tree_lines(result))

    def semantic_lines(self, result):
        styles = {"scope": ("magenta",), "declare": ("green",), "lookup": ("cyan",), "type": ("blue",),
                  "check": (), "error": ("red", "bold")}
        lines = []
        for i, (level, kind, text) in enumerate(result.analyzer.steps, 1):
            lines.append(f"{i:>4}  {'  ' * level}{self.paint(text, *styles[kind])}")
        return lines

    def cmd_semantic(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "semantic"):
            return
        self.heading("Phase 3 - semantic analysis steps")
        self.page(self.semantic_lines(result))

    def symbol_lines(self, result):
        lines = format_symbol_tables(result.analyzer.scopes).rstrip("\n").split("\n")
        lines += [self.paint(e, "red") for e in result.semantic_errors]
        return lines

    def cmd_symbols(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "semantic"):
            return
        self.heading("Phase 3 - symbol tables")
        self.page(self.symbol_lines(result))

    def cmd_tac(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "tac"):
            return
        self.heading("Phase 4 - three address code")
        self.page(format_tac(result.code).rstrip("\n").split("\n"))

    def gen_lines(self, result):
        lines = []
        current = object()
        for text, origin in zip(result.code, result.code.origins):
            if not text.strip():
                continue
            if origin != current:
                current = origin
                source = result.source_lines[origin - 1].strip() if origin else "(program)"
                lines.append("")
                lines.append(self.paint(f"line {origin or '-':>3} | {source}", "yellow"))
            lines.append(f"           {self.paint(text.strip(), 'green')}")
        return lines[1:]

    def cmd_gen(self, arg):
        result = self.compiled()
        if not result or not self.reached(result, "tac"):
            return
        self.heading("Phase 4 - source line -> three address code")
        self.page(self.gen_lines(result))

    def cmd_errors(self, arg):
        result = self.compiled()
        if not result:
            return
        errors = result.errors()
        if not errors:
            self.say("No errors. The program compiles.", "green")
            return
        self.heading(f"{result.failed_at.capitalize()} errors")
        for err in errors:
            self.say(err, "red")

    # shows each phase in turn and waits for Enter between them
    def cmd_step(self, arg):
        result = self.compiled()
        if not result:
            return
        pages = [("Source code", [f"{i:>3} | {l}" for i, l in enumerate(self.lines, 1)]),
                 ("Phase 1 - lexical analysis: tokens", self.token_lines(result))]
        if result.failed_at != "lexical":
            pages.append(("Phase 2 - syntax analysis: parser steps (brief)", self.trace_lines(result, True)))
            pages.append(("Phase 2 - syntax analysis: parse tree", self.tree_lines(result)))
        if result.failed_at not in ("lexical", "syntax"):
            pages.append(("Phase 3 - semantic analysis: steps", self.semantic_lines(result)))
            pages.append(("Phase 3 - semantic analysis: symbol tables", self.symbol_lines(result)))
        if not result.failed_at:
            pages.append(("Phase 4 - intermediate code, line by line", self.gen_lines(result)))
        for i, (title, lines) in enumerate(pages, 1):
            self.heading(f"Step {i}/{len(pages)}: {title}")
            self.page(lines)
            if self.interactive and i < len(pages):
                try:
                    answer = self.inp(self.paint("Press Enter for the next step (q to stop) ", "dim"))
                except (EOFError, KeyboardInterrupt):
                    return
                if answer.strip().lower() == "q":
                    return
        self.say("")
        if result.failed_at:
            self.say(f"Stopped after the {result.failed_at} phase because it found errors.", "red")
        else:
            self.say("All four phases finished.", "green")

    def cmd_quit(self, arg):
        return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    shell = Shell()
    if len(sys.argv) > 1:
        shell.cmd_load(sys.argv[1])
    shell.run()


if __name__ == "__main__":
    main()
