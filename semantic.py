NUMERIC = {"int", "float"}
ARITHMETIC = {"+", "-", "*", "/", "%"}
RELATIONAL = {"<", "<=", ">", ">="}
EQUALITY = {"==", "!="}
LOGICAL = {"&&", "||"}
ALLOWED_CASTS = {
    ("int", "float"), ("float", "int"), ("int", "char"), ("char", "int"),
}


# everything we know about one name: what it is, its type and where it was declared
class Symbol:
    def __init__(self, name, kind, dtype, line, is_const=False, params=None):
        self.name = name
        self.kind = kind
        self.dtype = dtype
        self.line = line
        self.is_const = is_const
        self.params = params or []
        self.tac_name = name


# one level of scope, linked to the scope around it
class Scope:
    def __init__(self, name, parent):
        self.name = name
        self.parent = parent
        self.level = 0 if parent is None else parent.level + 1
        self.symbols = {}

    # searches this scope and then every enclosing one
    def lookup(self, name):
        scope = self
        while scope:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None


# walks the parse tree, fills the symbol tables and checks the typing rules
class SemanticAnalyzer:
    def __init__(self):
        self.errors = []
        self.scopes = []
        self.current = None
        self.current_function = None
        self.name_counts = {}

    def error(self, line, msg):
        self.errors.append(f"Semantic error at line {line}: {msg}")

    def open_scope(self, name):
        self.current = Scope(name, self.current)
        self.scopes.append(self.current)

    def close_scope(self):
        self.current = self.current.parent

    # adds a name to the current scope unless it is already there
    def declare(self, symbol):
        old = self.current.symbols.get(symbol.name)
        if old:
            self.error(symbol.line, f"'{symbol.name}' is already declared in this scope (first declared at line {old.line})")
            return False
        count = self.name_counts.get(symbol.name, 0) + 1
        self.name_counts[symbol.name] = count
        if count > 1 and symbol.kind != "function":
            symbol.tac_name = f"{symbol.name}_{count}"
        self.current.symbols[symbol.name] = symbol
        return True

    # finds a variable for reading or writing and reports misuse
    def find_variable(self, name, line):
        sym = self.current.lookup(name)
        if sym is None:
            self.error(line, f"'{name}' is used but never declared")
            return None
        if sym.kind == "function":
            self.error(line, f"'{name}' is a function and cannot be used like a variable")
            return None
        return sym

    # entry point; functions are registered first so call order does not matter
    def analyze(self, tree):
        self.open_scope("global")
        for node in tree.children:
            if node.kind == "FuncDecl":
                params = [p.dtype for p in node.children[0].children]
                self.declare(Symbol(node.value, "function", node.dtype, node.line, params=params))
        for node in tree.children:
            if node.kind == "FuncDecl":
                self.visit_function(node)
            else:
                self.visit_var_decl(node)
        main = self.scopes[0].symbols.get("main")
        if main is None or main.kind != "function":
            self.error(1, "program has no 'main' function")
        self.close_scope()
        return self.errors

    def visit_function(self, node):
        params, body = node.children
        self.current_function = self.scopes[0].symbols.get(node.value)
        self.open_scope(f"function {node.value}")
        for p in params.children:
            sym = Symbol(p.value, "parameter", p.dtype, p.line)
            if self.declare(sym):
                p.symbol = sym
        for stmt in body.children:
            self.visit_statement(stmt)
        if not self.always_returns(body):
            self.error(node.line, f"function '{node.value}' does not return a value on every path")
        self.close_scope()
        self.current_function = None

    # true when the code is guaranteed to hit a return before falling off the end
    def always_returns(self, node):
        if node.kind == "Return":
            return True
        if node.kind == "Block":
            return any(self.always_returns(s) for s in node.children)
        if node.kind == "If" and len(node.children) == 3:
            return self.always_returns(node.children[1]) and self.always_returns(node.children[2])
        return False

    def visit_statement(self, node):
        kind = node.kind
        if kind == "VarDecl":
            self.visit_var_decl(node)
        elif kind == "Assign":
            self.visit_assign(node)
        elif kind == "IncDec":
            self.visit_incdec(node)
        elif kind == "If":
            self.visit_if(node)
        elif kind == "For":
            self.visit_for(node)
        elif kind == "Return":
            self.visit_return(node)
        elif kind == "CallStmt":
            self.expr_type(node.children[0])
        elif kind == "Block":
            self.open_scope(f"block at line {node.line}")
            for stmt in node.children:
                self.visit_statement(stmt)
            self.close_scope()

    def visit_block_in_new_scope(self, block, name):
        self.open_scope(name)
        for stmt in block.children:
            self.visit_statement(stmt)
        self.close_scope()

    # checks each declared name and its initial value
    def visit_var_decl(self, node):
        for item in node.children:
            if item.children:
                value_type = self.expr_type(item.children[0])
                if not self.assignable(node.dtype, value_type):
                    self.error(item.line, f"cannot initialize {node.dtype} '{item.value}' with {self.article(value_type)} value{self.cast_hint(node.dtype, value_type)}")
            elif node.is_const:
                self.error(item.line, f"constant '{item.value}' must be given a value when declared")
            sym = Symbol(item.value, "constant" if node.is_const else "variable", node.dtype, item.line, node.is_const)
            if self.declare(sym):
                item.symbol = sym

    def visit_assign(self, node):
        value_type = self.expr_type(node.children[0])
        sym = self.find_variable(node.value, node.line)
        if sym is None:
            return
        node.symbol = sym
        if sym.is_const:
            self.error(node.line, f"cannot assign to constant '{node.value}'")
        elif not self.assignable(sym.dtype, value_type):
            self.error(node.line, f"cannot assign {self.article(value_type)} value to {sym.dtype} '{node.value}'{self.cast_hint(sym.dtype, value_type)}")

    def visit_incdec(self, node):
        name = node.value[:-2]
        sym = self.find_variable(name, node.line)
        if sym is None:
            return
        node.symbol = sym
        if sym.is_const:
            self.error(node.line, f"cannot change constant '{name}'")
        elif sym.dtype not in NUMERIC:
            self.error(node.line, f"'{node.value[-2:]}' needs an int or float, but '{name}' is {sym.dtype}")

    def check_condition(self, expr, where):
        ctype = self.expr_type(expr)
        if ctype not in ("bool", "error"):
            self.error(expr.line, f"{where} must be a bool expression, got {ctype}")

    def visit_if(self, node):
        self.check_condition(node.children[0], "if condition")
        self.visit_block_in_new_scope(node.children[1], f"if block at line {node.children[1].line}")
        if len(node.children) == 3:
            other = node.children[2]
            if other.kind == "If":
                self.visit_if(other)
            else:
                self.visit_block_in_new_scope(other, f"else block at line {other.line}")

    # the loop variable lives in its own scope that wraps the body
    def visit_for(self, node):
        init, cond, step, body = node.children
        self.open_scope(f"for loop at line {node.line}")
        self.visit_statement(init)
        self.check_condition(cond, "for loop condition")
        self.visit_statement(step)
        self.visit_block_in_new_scope(body, f"for body at line {body.line}")
        self.close_scope()

    def visit_return(self, node):
        value_type = self.expr_type(node.children[0])
        func = self.current_function
        if func and not self.assignable(func.dtype, value_type):
            self.error(node.line, f"function '{func.name}' must return {func.dtype}, but returns {value_type}{self.cast_hint(func.dtype, value_type)}")

    # int can silently widen to float, every other pair must match exactly
    def assignable(self, target, source):
        if "error" in (target, source):
            return True
        return target == source or (target == "float" and source == "int")

    def article(self, word):
        return ("an " if word[0] in "aeiou" else "a ") + word

    def cast_hint(self, target, source):
        if (source, target) in ALLOWED_CASTS:
            return f" without a cast, use ({target})"
        return ""

    # works out the type of an expression and stores it on the node for the code generator
    def expr_type(self, node):
        node.etype = self.compute_type(node)
        return node.etype

    def compute_type(self, node):
        kind = node.kind
        if kind == "Literal":
            return node.dtype
        if kind == "Var":
            sym = self.find_variable(node.value, node.line)
            if sym is None:
                return "error"
            node.symbol = sym
            return sym.dtype
        if kind == "Call":
            return self.check_call(node)
        if kind == "Cast":
            inner = self.expr_type(node.children[0])
            if inner == "error" or inner == node.dtype or (inner, node.dtype) in ALLOWED_CASTS:
                return node.dtype
            self.error(node.line, f"cannot cast {inner} to {node.dtype}")
            return "error"
        if kind == "UnaryOp":
            inner = self.expr_type(node.children[0])
            if inner == "error":
                return "error"
            if node.value == "-" and inner in NUMERIC:
                return inner
            if node.value == "!" and inner == "bool":
                return "bool"
            need = "int or float" if node.value == "-" else "bool"
            self.error(node.line, f"unary '{node.value}' needs {need}, got {inner}")
            return "error"
        if kind == "BinOp":
            return self.binary_type(node)
        return "error"

    # type rules for every binary operator in SmartLang
    def binary_type(self, node):
        op = node.value
        left = self.expr_type(node.children[0])
        right = self.expr_type(node.children[1])
        if "error" in (left, right):
            return "error"
        if op == "%":
            if left == "int" and right == "int":
                return "int"
        elif op in ARITHMETIC:
            if left in NUMERIC and right in NUMERIC:
                return "float" if "float" in (left, right) else "int"
        elif op in RELATIONAL:
            if (left in NUMERIC and right in NUMERIC) or left == right == "char":
                return "bool"
        elif op in EQUALITY:
            if left == right or (left in NUMERIC and right in NUMERIC):
                return "bool"
        elif op in LOGICAL:
            if left == right == "bool":
                return "bool"
        self.error(node.line, f"operator '{op}' cannot be used between {left} and {right}")
        return "error"

    # checks the function exists and the arguments match in number and type
    def check_call(self, node):
        sym = self.current.lookup(node.value)
        arg_types = [self.expr_type(a) for a in node.children]
        if sym is None:
            self.error(node.line, f"call to undeclared function '{node.value}'")
            return "error"
        if sym.kind != "function":
            self.error(node.line, f"'{node.value}' is a {sym.kind}, not a function")
            return "error"
        node.symbol = sym
        if len(arg_types) != len(sym.params):
            self.error(node.line, f"function '{node.value}' expects {len(sym.params)} argument(s) but got {len(arg_types)}")
            return sym.dtype
        for i, (given, wanted) in enumerate(zip(arg_types, sym.params), 1):
            if not self.assignable(wanted, given):
                self.error(node.line, f"argument {i} of '{node.value}' should be {wanted}, got {given}")
        return sym.dtype


# runs the analyzer and returns the scopes (for printing) and the error list
def analyze(tree):
    analyzer = SemanticAnalyzer()
    errors = analyzer.analyze(tree)
    return analyzer.scopes, errors


# prints every scope as a small table, nested scopes are indented
def format_symbol_tables(scopes):
    out = []
    for scope in scopes:
        pad = "    " * scope.level
        parent = scope.parent.name if scope.parent else "-"
        out.append(f"{pad}Scope: {scope.name}  (level {scope.level}, parent: {parent})")
        if not scope.symbols:
            out.append(f"{pad}  (no symbols)")
            out.append("")
            continue
        width = max(12, max(len(name) for name in scope.symbols) + 2)
        out.append(f"{pad}  {'Name':<{width}}{'Kind':<11}{'Type':<7}{'Line':<6}Details")
        out.append(f"{pad}  " + "-" * (width + 38))
        for sym in scope.symbols.values():
            details = ""
            if sym.kind == "function":
                details = "params(" + ", ".join(sym.params) + ")"
            elif sym.tac_name != sym.name:
                details = f"renamed to {sym.tac_name} in TAC"
            out.append(f"{pad}  {sym.name:<{width}}{sym.kind:<11}{sym.dtype:<7}{sym.line:<6}{details}")
        out.append("")
    return "\n".join(out)
