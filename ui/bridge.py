import glob
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for folder in (HERE, ROOT):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from lexer import Lexer
from parser import format_tree
from semantic import format_symbol_tables
from codegen import format_tac
from shell import TracingParser, TracingAnalyzer, TracingGenerator, EXAMPLES, EXPRESSION_LADDER, count_nodes
from main import Report, compile_file

PHASES = ["lexical", "syntax", "semantic", "tac"]
LINE_PATTERN = re.compile(r"at line (\d+)")


# the tracing parser from the shell, plus the token position at every step so the UI can highlight it
class PositionTracingParser(TracingParser):
    def __init__(self, tokens):
        super().__init__(tokens)
        self.positions = []

    def flush(self):
        before = len(self.steps)
        super().flush()
        self.positions += [self.pos] * (len(self.steps) - before)

    def log(self, action, text, line):
        super().log(action, text, line)
        self.positions.append(self.pos)


# main.py's report, but it only collects the text instead of printing it
class SilentReport(Report):
    def show(self, text=""):
        self.lines.append(text)


def error_items(phase, messages):
    items = []
    for msg in messages:
        found = LINE_PATTERN.search(msg)
        text = msg.split(": ", 1)[1] if ": " in msg else msg
        items.append({"phase": phase, "line": int(found.group(1)) if found else None, "message": text, "full": msg})
    return items


def tree_to_dict(node):
    return {"kind": node.kind, "label": node.label(), "line": node.line,
            "children": [tree_to_dict(c) for c in node.children]}


# turns the parser's raw trace into small records the step player understands
def trace_items(parser, tokens):
    items = []
    for (depth, action, text, line), pos in zip(parser.steps, parser.positions):
        item = {"depth": depth, "action": action, "line": line, "pos": pos, "text": text}
        if action in ("enter", "exit", "fail"):
            item["rule"] = text.split()[0]
            item["ladder"] = item["rule"] in EXPRESSION_LADDER
            if action == "exit" and "=>" in text:
                item["node"] = text.split("=>")[1].strip()
        if action == "match":
            item["token"] = pos - 1
        elif action in ("enter", "recover", "error", "fail"):
            item["token"] = min(pos, len(tokens) - 1)
        items.append(item)
    return items


def scope_items(scopes):
    out = []
    for scope in scopes:
        symbols = [{"name": s.name, "kind": s.kind, "type": s.dtype, "line": s.line, "const": s.is_const,
                    "params": s.params, "tac": s.tac_name} for s in scope.symbols.values()]
        out.append({"name": scope.name, "level": scope.level,
                    "parent": scope.parent.name if scope.parent else None, "symbols": symbols})
    return out


# every TAC line with the source line it came from and whether it is a label, header or instruction
def tac_items(generator):
    items = []
    number = 0
    for text, origin in zip(generator.code, generator.code.origins):
        if not text.strip():
            continue
        if text.startswith("    "):
            number += 1
            items.append({"type": "instr", "n": number, "text": text.strip(), "line": origin})
        elif text.startswith(("function ", "end function", "globals")):
            items.append({"type": "header", "text": text, "line": origin})
        else:
            items.append({"type": "label", "text": text, "line": origin})
    return items


# runs main.py's own driver on the source so the console tab shows exactly what the command line prints
def console_text(source):
    folder = tempfile.mkdtemp(prefix="smartlang_")
    try:
        path = os.path.join(folder, "editor.sl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(source)
        report = SilentReport()
        compile_file(path, report)
        return "\n".join(report.lines)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# the one function the UI calls: compiles the source and returns everything as plain data
def compile_source(source):
    started = time.perf_counter()
    source = source.replace("\r\n", "\n")
    result = {"ok": False, "failed_at": None, "tokens": [], "errors": [], "trace": [], "tree": None,
              "tree_text": "", "scopes": [], "symbols_text": "", "semantic_steps": [], "tac": [],
              "tac_text": "", "stats": {}}

    lexer = Lexer(source)
    tokens = lexer.tokenize()
    result["tokens"] = [{"kind": t.kind, "value": t.value, "line": t.line, "col": t.col}
                        for t in tokens if t.kind != "EOF"]
    result["errors"] += error_items("lexical", lexer.errors)
    result["stats"]["tokens"] = len(result["tokens"])

    if lexer.errors:
        result["failed_at"] = "lexical"
    else:
        parser = PositionTracingParser(tokens)
        tree = parser.parse_program()
        parser.flush()
        result["trace"] = trace_items(parser, tokens)
        result["tree"] = tree_to_dict(tree)
        result["tree_text"] = format_tree(tree)
        result["errors"] += error_items("syntax", parser.errors)
        result["stats"]["nodes"] = count_nodes(tree)
        result["stats"]["steps"] = len(parser.steps)
        if parser.errors:
            result["failed_at"] = "syntax"
        else:
            analyzer = TracingAnalyzer()
            semantic_errors = analyzer.analyze(tree)
            result["scopes"] = scope_items(analyzer.scopes)
            result["symbols_text"] = format_symbol_tables(analyzer.scopes)
            result["semantic_steps"] = [{"level": lv, "kind": k, "text": t} for lv, k, t in analyzer.steps]
            result["errors"] += error_items("semantic", semantic_errors)
            result["stats"]["scopes"] = len(analyzer.scopes)
            result["stats"]["symbols"] = sum(len(s.symbols) for s in analyzer.scopes)
            if semantic_errors:
                result["failed_at"] = "semantic"
            else:
                generator = TracingGenerator()
                code = generator.generate(tree)
                result["tac"] = tac_items(generator)
                result["tac_text"] = format_tac(code)
                result["stats"]["instructions"] = sum(1 for i in result["tac"] if i["type"] == "instr")
                result["stats"]["temps"] = generator.temp_count
                result["stats"]["labels"] = generator.label_count
                result["ok"] = True

    stop = PHASES.index(result["failed_at"]) if result["failed_at"] else len(PHASES)
    result["phases"] = {}
    for i, phase in enumerate(PHASES):
        count = sum(1 for e in result["errors"] if e["phase"] == phase)
        status = "ok" if i < stop else ("failed" if i == stop else "skipped")
        result["phases"][phase] = {"status": status, "errors": count}
    result["console"] = console_text(source)
    result["stats"]["ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result


# example programs for the picker: sample.sl, the local test files if present, and the shell's small examples
def samples():
    found = []
    paths = [os.path.join(ROOT, "sample.sl")] + sorted(glob.glob(os.path.join(ROOT, "tests", "*.sl")))
    for path in paths:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                found.append({"name": os.path.relpath(path, ROOT).replace("\\", "/"), "source": f.read()})
    for name, lines in EXAMPLES.items():
        found.append({"name": f"example: {name}", "source": "\n".join(lines) + "\n"})
    return found
