from lexer import TYPE_KEYWORDS

STATEMENT_STARTERS = TYPE_KEYWORDS | {"const", "if", "for", "while", "return"}
RELATIONAL = {"<", "<=", ">", ">="}


# a node of the parse tree; kind says what grammar rule it came from
class Node:
    def __init__(self, kind, value=None, children=None, line=0, dtype=None):
        self.kind = kind
        self.value = value
        self.children = children or []
        self.line = line
        self.dtype = dtype
        self.is_const = False
        self.etype = None
        self.symbol = None

    def label(self):
        text = self.kind
        if self.kind == "FuncDecl":
            text += f": {self.value} -> {self.dtype}"
        elif self.kind == "VarDecl":
            text += f": {'const ' if self.is_const else ''}{self.dtype}"
        elif self.kind in ("Param", "Cast"):
            text += f": {self.dtype} {self.value or ''}".rstrip()
        elif self.kind == "Literal":
            text += f": {self.value} ({self.dtype})"
        elif self.value is not None:
            text += f": {self.value}"
        return text


class ParseError(Exception):
    pass


# recursive descent parser, one method per grammar rule
class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.errors = []

    def current(self):
        return self.tokens[self.pos]

    def peek(self, ahead=1):
        i = min(self.pos + ahead, len(self.tokens) - 1)
        return self.tokens[i]

    def previous(self):
        return self.tokens[self.pos - 1] if self.pos > 0 else self.tokens[0]

    def at_end(self):
        return self.current().kind == "EOF"

    def advance(self):
        tok = self.current()
        if not self.at_end():
            self.pos += 1
        return tok

    def check(self, value):
        return self.current().value == value and self.current().kind in ("KEYWORD", "OPERATOR", "DELIMITER")

    def match(self, *values):
        if any(self.check(v) for v in values):
            return self.advance()
        return None

    # records a syntax error and throws so the caller can recover
    def fail(self, msg, line=None):
        tok = self.current()
        line = line or tok.line
        self.errors.append(f"Syntax error at line {line}: {msg}, found '{tok.value}'")
        raise ParseError()

    # consumes the expected token or fails; a missing ';' is blamed on the line before it
    def expect(self, value, what):
        if self.check(value):
            return self.advance()
        line = self.previous().line if value in (";", ")") else None
        self.fail(f"expected '{value}' {what}", line)

    def expect_identifier(self, what):
        if self.current().kind == "IDENTIFIER":
            return self.advance()
        self.fail(f"expected an identifier {what}")

    def expect_type(self, what):
        if self.current().kind == "KEYWORD" and self.current().value in TYPE_KEYWORDS:
            return self.advance().value
        self.fail(f"expected a type (int, float, char, bool) {what}")

    def is_type(self, tok):
        return tok.kind == "KEYWORD" and tok.value in TYPE_KEYWORDS

    # panic mode: skip tokens until something that looks like a safe restart point
    def synchronize(self):
        while not self.at_end():
            tok = self.current()
            if tok.value == ";" and tok.kind == "DELIMITER":
                self.advance()
                return
            if tok.value in ("}", "{") and tok.kind == "DELIMITER":
                return
            if tok.kind == "KEYWORD" and tok.value in STATEMENT_STARTERS:
                return
            self.advance()

    # program -> { global variable | function }
    def parse_program(self):
        root = Node("Program", line=1)
        while not self.at_end():
            before = self.pos
            try:
                root.children.append(self.top_level())
            except ParseError:
                self.synchronize()
                if self.pos == before:
                    self.advance()
        return root

    # decides between a function and a global declaration by looking for '('
    def top_level(self):
        if self.check("const"):
            return self.var_decl()
        if not self.is_type(self.current()):
            self.fail("expected a function or variable declaration")
        if self.peek(1).kind == "IDENTIFIER" and self.peek(2).value == "(":
            return self.function()
        return self.var_decl()

    # function -> type ID ( [params] ) block
    def function(self):
        line = self.current().line
        rtype = self.expect_type("for the return type")
        name = self.expect_identifier("for the function name").value
        self.expect("(", "after the function name")
        params = Node("ParamList", line=line)
        if not self.check(")"):
            params.children.append(self.param())
            while self.match(","):
                params.children.append(self.param())
        self.expect(")", "to close the parameter list")
        body = self.block()
        return Node("FuncDecl", name, [params, body], line, rtype)

    def param(self):
        line = self.current().line
        ptype = self.expect_type("for the parameter")
        name = self.expect_identifier("for the parameter name").value
        return Node("Param", name, line=line, dtype=ptype)

    # block -> '{' { statement } '}'
    def block(self):
        line = self.current().line
        self.expect("{", "to start a block")
        node = Node("Block", line=line)
        while not self.check("}") and not self.at_end():
            before = self.pos
            try:
                stmt = self.statement()
                if stmt is not None:
                    node.children.append(stmt)
            except ParseError:
                self.synchronize()
                if self.pos == before:
                    self.advance()
        if self.at_end():
            self.errors.append(f"Syntax error at line {line}: block opened here is never closed with '}}'")
            raise ParseError()
        self.advance()
        return node

    def statement(self):
        tok = self.current()
        if tok.kind == "KEYWORD":
            if tok.value in TYPE_KEYWORDS or tok.value == "const":
                return self.var_decl()
            if tok.value == "if":
                return self.if_stmt()
            if tok.value == "for":
                return self.for_stmt()
            if tok.value == "return":
                return self.return_stmt()
            if tok.value == "while":
                return self.skip_while()
            if tok.value == "else":
                self.fail("'else' without a matching 'if'")
        if tok.value == "{" and tok.kind == "DELIMITER":
            return self.block()
        if tok.kind == "IDENTIFIER":
            nxt = self.peek(1).value
            if nxt == "(":
                call = self.call()
                self.expect(";", "after the function call")
                return Node("CallStmt", children=[call], line=tok.line)
            if nxt in ("++", "--"):
                node = self.update()
                self.expect(";", "after the statement")
                return node
            node = self.assignment()
            self.expect(";", "after the assignment")
            return node
        self.fail("this is not the start of a valid statement")

    # 'while' is a keyword but not supported, so report it once and skip the whole loop
    def skip_while(self):
        tok = self.advance()
        self.errors.append(f"Syntax error at line {tok.line}: 'while' is reserved but SmartLang only supports 'for' loops")
        if self.check("("):
            depth = 0
            while not self.at_end():
                t = self.advance()
                if t.value == "(":
                    depth += 1
                elif t.value == ")":
                    depth -= 1
                    if depth == 0:
                        break
        if self.check("{"):
            self.block()
        return None

    # varDecl -> [const] type ID [= expr] { , ID [= expr] } ;
    def var_decl(self):
        line = self.current().line
        is_const = bool(self.match("const"))
        vtype = self.expect_type("in the declaration")
        node = Node("VarDecl", line=line, dtype=vtype)
        node.is_const = is_const
        while True:
            name_tok = self.expect_identifier("for the variable name")
            item = Node("VarItem", name_tok.value, line=name_tok.line)
            if self.match("="):
                item.children.append(self.expression())
            node.children.append(item)
            if not self.match(","):
                break
        self.expect(";", "after the declaration")
        return node

    # assign -> ID = expr
    def assignment(self):
        name_tok = self.expect_identifier("at the start of the assignment")
        self.expect("=", "in the assignment")
        return Node("Assign", name_tok.value, [self.expression()], name_tok.line)

    # update -> ID ++ | ID -- | ID = expr
    def update(self):
        if self.peek(1).value in ("++", "--"):
            name_tok = self.expect_identifier("before '++' or '--'")
            op = self.advance().value
            return Node("IncDec", f"{name_tok.value}{op}", line=name_tok.line)
        return self.assignment()

    # ifStmt -> if ( expr ) block [ else ( ifStmt | block ) ]
    def if_stmt(self):
        line = self.advance().line
        self.expect("(", "after 'if'")
        cond = self.expression()
        self.expect(")", "after the if condition")
        then_part = self.block()
        node = Node("If", children=[cond, then_part], line=line)
        if self.match("else"):
            if self.check("if"):
                node.children.append(self.if_stmt())
            else:
                node.children.append(self.block())
        return node

    # forStmt -> for ( varDecl | assign ; expr ; update ) block
    def for_stmt(self):
        line = self.advance().line
        self.expect("(", "after 'for'")
        if self.is_type(self.current()) or self.check("const"):
            init = self.var_decl()
        else:
            init = self.assignment()
            self.expect(";", "after the loop initialization")
        cond = self.expression()
        self.expect(";", "after the loop condition")
        step = self.update()
        self.expect(")", "to close the for header")
        body = self.block()
        return Node("For", children=[init, cond, step, body], line=line)

    # returnStmt -> return expr ;
    def return_stmt(self):
        line = self.advance().line
        if self.check(";"):
            self.fail("every SmartLang function must return a value")
        value = self.expression()
        self.expect(";", "after the return value")
        return Node("Return", children=[value], line=line)

    def expression(self):
        return self.or_expr()

    # builds a left-leaning chain for operators of the same precedence level
    def binary_level(self, next_level, ops):
        left = next_level()
        while self.current().kind == "OPERATOR" and self.current().value in ops:
            op_tok = self.advance()
            right = next_level()
            left = Node("BinOp", op_tok.value, [left, right], op_tok.line)
        return left

    def or_expr(self):
        return self.binary_level(self.and_expr, {"||"})

    def and_expr(self):
        return self.binary_level(self.eq_expr, {"&&"})

    def eq_expr(self):
        return self.binary_level(self.rel_expr, {"==", "!="})

    # relational operators do not chain, so a < b < c is rejected
    def rel_expr(self):
        left = self.add_expr()
        if self.current().kind == "OPERATOR" and self.current().value in RELATIONAL:
            op_tok = self.advance()
            right = self.add_expr()
            left = Node("BinOp", op_tok.value, [left, right], op_tok.line)
            if self.current().value in RELATIONAL and self.current().kind == "OPERATOR":
                self.fail("comparisons cannot be chained, use && between them")
        return left

    def add_expr(self):
        return self.binary_level(self.mul_expr, {"+", "-"})

    def mul_expr(self):
        return self.binary_level(self.unary, {"*", "/", "%"})

    # unary -> - unary | ! unary | ( type ) unary | primary
    def unary(self):
        tok = self.current()
        if tok.kind == "OPERATOR" and tok.value in ("-", "!"):
            self.advance()
            return Node("UnaryOp", tok.value, [self.unary()], tok.line)
        if tok.value == "(" and self.is_type(self.peek(1)) and self.peek(2).value == ")":
            self.advance()
            ctype = self.advance().value
            self.advance()
            return Node("Cast", children=[self.unary()], line=tok.line, dtype=ctype)
        return self.primary()

    def primary(self):
        tok = self.current()
        if tok.kind == "INT_LITERAL":
            self.advance()
            return Node("Literal", tok.value, line=tok.line, dtype="int")
        if tok.kind == "FLOAT_LITERAL":
            self.advance()
            return Node("Literal", tok.value, line=tok.line, dtype="float")
        if tok.kind == "CHAR_LITERAL":
            self.advance()
            return Node("Literal", tok.value, line=tok.line, dtype="char")
        if tok.kind == "KEYWORD" and tok.value in ("true", "false"):
            self.advance()
            return Node("Literal", tok.value, line=tok.line, dtype="bool")
        if tok.kind == "IDENTIFIER":
            if self.peek(1).value == "(":
                return self.call()
            self.advance()
            return Node("Var", tok.value, line=tok.line)
        if self.match("("):
            inner = self.expression()
            self.expect(")", "to close the bracket")
            return inner
        self.fail("expected a value, variable or '(' in the expression")

    # call -> ID ( [ expr { , expr } ] )
    def call(self):
        name_tok = self.advance()
        self.advance()
        node = Node("Call", name_tok.value, line=name_tok.line)
        if not self.check(")"):
            node.children.append(self.expression())
            while self.match(","):
                node.children.append(self.expression())
        self.expect(")", f"to close the call to '{name_tok.value}'")
        return node


# runs the parser and hands back the tree along with any syntax errors
def parse(tokens):
    parser = Parser(tokens)
    tree = parser.parse_program()
    return tree, parser.errors


# draws the tree with simple ascii branches so it looks fine in any terminal
def format_tree(node, prefix="", is_last=True, is_root=True):
    if is_root:
        lines = [node.label()]
        child_prefix = ""
    else:
        lines = [prefix + ("`-- " if is_last else "|-- ") + node.label()]
        child_prefix = prefix + ("    " if is_last else "|   ")
    for i, child in enumerate(node.children):
        last = i == len(node.children) - 1
        lines.append(format_tree(child, child_prefix, last, False))
    return "\n".join(lines)
