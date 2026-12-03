RELATIONAL = {"<", "<=", ">", ">=", "==", "!="}


# turns the checked parse tree into three address code
class TACGenerator:
    def __init__(self):
        self.code = []
        self.temp_count = 0
        self.label_count = 0

    def new_temp(self):
        self.temp_count += 1
        return f"t{self.temp_count}"

    def new_label(self):
        self.label_count += 1
        return f"L{self.label_count}"

    def emit(self, line):
        self.code.append("    " + line)

    def place_label(self, label):
        self.code.append(f"{label}:")

    # the name a variable gets in the output, shadowed names were renamed by the analyzer
    def name_of(self, node, fallback):
        return node.symbol.tac_name if node.symbol else fallback

    # globals first, then each function in the order it was written
    def generate(self, tree):
        globals_ = [n for n in tree.children if n.kind == "VarDecl"]
        if globals_:
            self.code.append("globals:")
            for decl in globals_:
                self.gen_var_decl(decl)
            self.code.append("")
        for node in tree.children:
            if node.kind == "FuncDecl":
                self.gen_function(node)
        return self.code

    def gen_function(self, node):
        params, body = node.children
        names = [self.name_of(p, p.value) for p in params.children]
        self.code.append(f"function {node.value}({', '.join(names)}):")
        self.gen_block(body)
        self.code.append(f"end function {node.value}")
        self.code.append("")

    def gen_block(self, block):
        for stmt in block.children:
            self.gen_statement(stmt)

    def gen_statement(self, node):
        kind = node.kind
        if kind == "VarDecl":
            self.gen_var_decl(node)
        elif kind == "Assign":
            value = self.gen_expr(node.children[0])
            value = self.widen(value, node.children[0].etype, node.symbol.dtype if node.symbol else None)
            self.emit(f"{self.name_of(node, node.value)} = {value}")
        elif kind == "IncDec":
            name = self.name_of(node, node.value[:-2])
            op = "+" if node.value.endswith("++") else "-"
            self.emit(f"{name} = {name} {op} 1")
        elif kind == "If":
            self.gen_if(node)
        elif kind == "For":
            self.gen_for(node)
        elif kind == "Return":
            value = self.gen_expr(node.children[0])
            self.emit(f"return {value}")
        elif kind == "CallStmt":
            self.gen_call(node.children[0], want_result=False)
        elif kind == "Block":
            self.gen_block(node)

    def gen_var_decl(self, node):
        for item in node.children:
            if item.children:
                value = self.gen_expr(item.children[0])
                value = self.widen(value, item.children[0].etype, node.dtype)
                self.emit(f"{self.name_of(item, item.value)} = {value}")

    # if / else if / else all come through here, the else-if is just a nested If
    def gen_if(self, node):
        end_label = self.new_label()
        self.gen_if_chain(node, end_label)
        self.place_label(end_label)

    def gen_if_chain(self, node, end_label):
        cond, then_part = node.children[0], node.children[1]
        if len(node.children) == 3:
            else_label = self.new_label()
            self.jump_if_false(cond, else_label)
            self.gen_block(then_part)
            self.emit(f"goto {end_label}")
            self.place_label(else_label)
            other = node.children[2]
            if other.kind == "If":
                self.gen_if_chain(other, end_label)
            else:
                self.gen_block(other)
        else:
            self.jump_if_false(cond, end_label)
            self.gen_block(then_part)

    # init, test at the top, body, update, then jump back to the test
    def gen_for(self, node):
        init, cond, step, body = node.children
        start = self.new_label()
        end = self.new_label()
        self.gen_statement(init)
        self.place_label(start)
        self.jump_if_false(cond, end)
        self.gen_block(body)
        self.gen_statement(step)
        self.emit(f"goto {start}")
        self.place_label(end)

    # short circuit jumping code: skip to target when the condition is false
    def jump_if_false(self, node, target):
        if node.kind == "BinOp" and node.value == "&&":
            self.jump_if_false(node.children[0], target)
            self.jump_if_false(node.children[1], target)
        elif node.kind == "BinOp" and node.value == "||":
            skip = self.new_label()
            self.jump_if_true(node.children[0], skip)
            self.jump_if_false(node.children[1], target)
            self.place_label(skip)
        elif node.kind == "UnaryOp" and node.value == "!":
            self.jump_if_true(node.children[0], target)
        elif node.kind == "BinOp" and node.value in RELATIONAL:
            left, right = self.relational_operands(node)
            self.emit(f"ifFalse {left} {node.value} {right} goto {target}")
        else:
            value = self.gen_expr(node)
            self.emit(f"ifFalse {value} goto {target}")

    # mirror image of jump_if_false
    def jump_if_true(self, node, target):
        if node.kind == "BinOp" and node.value == "||":
            self.jump_if_true(node.children[0], target)
            self.jump_if_true(node.children[1], target)
        elif node.kind == "BinOp" and node.value == "&&":
            skip = self.new_label()
            self.jump_if_false(node.children[0], skip)
            self.jump_if_true(node.children[1], target)
            self.place_label(skip)
        elif node.kind == "UnaryOp" and node.value == "!":
            self.jump_if_false(node.children[0], target)
        elif node.kind == "BinOp" and node.value in RELATIONAL:
            left, right = self.relational_operands(node)
            self.emit(f"if {left} {node.value} {right} goto {target}")
        else:
            value = self.gen_expr(node)
            self.emit(f"if {value} goto {target}")

    def relational_operands(self, node):
        a, b = node.children
        left = self.gen_expr(a)
        right = self.gen_expr(b)
        if "float" in (a.etype, b.etype):
            left = self.widen(left, a.etype, "float")
            right = self.widen(right, b.etype, "float")
        return left, right

    # adds an explicit int to float conversion when the types differ
    def widen(self, place, from_type, to_type):
        if from_type == "int" and to_type == "float":
            temp = self.new_temp()
            self.emit(f"{temp} = (float) {place}")
            return temp
        return place

    # returns the place (variable, literal or temp) that holds the expression value
    def gen_expr(self, node):
        kind = node.kind
        if kind == "Literal":
            return node.value
        if kind == "Var":
            return self.name_of(node, node.value)
        if kind == "Call":
            return self.gen_call(node, want_result=True)
        if kind == "Cast":
            inner = self.gen_expr(node.children[0])
            temp = self.new_temp()
            self.emit(f"{temp} = ({node.dtype}) {inner}")
            return temp
        if kind == "UnaryOp":
            inner = self.gen_expr(node.children[0])
            temp = self.new_temp()
            op = "minus" if node.value == "-" else "not"
            self.emit(f"{temp} = {op} {inner}")
            return temp
        if node.value in ("&&", "||"):
            return self.gen_bool_value(node)
        if node.value in RELATIONAL:
            left, right = self.relational_operands(node)
        else:
            a, b = node.children
            left = self.widen(self.gen_expr(a), a.etype, node.etype)
            right = self.widen(self.gen_expr(b), b.etype, node.etype)
        temp = self.new_temp()
        self.emit(f"{temp} = {left} {node.value} {right}")
        return temp

    # && and || used as a value (for example bool ok = a && b;) still short circuit
    def gen_bool_value(self, node):
        temp = self.new_temp()
        false_label = self.new_label()
        end_label = self.new_label()
        self.jump_if_false(node, false_label)
        self.emit(f"{temp} = true")
        self.emit(f"goto {end_label}")
        self.place_label(false_label)
        self.emit(f"{temp} = false")
        self.place_label(end_label)
        return temp

    # arguments are worked out first, then pushed with param and the function is called
    def gen_call(self, node, want_result):
        wanted = node.symbol.params if node.symbol else []
        places = []
        for i, arg in enumerate(node.children):
            place = self.gen_expr(arg)
            if i < len(wanted):
                place = self.widen(place, arg.etype, wanted[i])
            places.append(place)
        for place in places:
            self.emit(f"param {place}")
        if want_result:
            temp = self.new_temp()
            self.emit(f"{temp} = call {node.value}, {len(places)}")
            return temp
        self.emit(f"call {node.value}, {len(places)}")
        return None


# helper used by main.py
def generate(tree):
    return TACGenerator().generate(tree)


def format_tac(code):
    numbered = []
    n = 0
    for line in code:
        if line.startswith("    "):
            n += 1
            numbered.append(f"{n:>4}  {line.strip()}")
        else:
            numbered.append(line)
    return "\n".join(numbered)
