import sys
import os

from lexer import tokenize, format_tokens
from parser import parse, format_tree
from semantic import analyze, format_symbol_tables
from codegen import generate, format_tac


# collects everything we print so the same text can be saved to a file at the end
class Report:
    def __init__(self):
        self.lines = []

    def show(self, text=""):
        print(text)
        self.lines.append(text)

    def heading(self, title):
        self.show("")
        self.show("=" * 60)
        self.show(f"  {title}")
        self.show("=" * 60)

    def errors(self, errors):
        for err in errors:
            self.show("  " + err)
        self.show(f"\n  {len(errors)} error(s) found.")

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")


# runs the four phases in order and stops at the first phase that reports errors
def compile_file(path, report):
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()

    report.show(f"SmartLang compiler - input file: {os.path.basename(path)}")

    tokens, lex_errors = tokenize(source)
    report.heading("PHASE 1: LEXICAL ANALYSIS - TOKENS")
    report.show(format_tokens(tokens))
    report.show(f"\n  Total tokens: {len(tokens) - 1}")
    if lex_errors:
        report.heading("LEXICAL ERRORS")
        report.errors(lex_errors)
        report.show("\nCompilation stopped after the lexical phase.")
        return False

    tree, syntax_errors = parse(tokens)
    report.heading("PHASE 2: SYNTAX ANALYSIS - PARSE TREE")
    if syntax_errors:
        report.heading("SYNTAX ERRORS")
        report.errors(syntax_errors)
        report.show("\nCompilation stopped after the syntax phase.")
        return False
    report.show(format_tree(tree))

    scopes, semantic_errors = analyze(tree)
    report.heading("PHASE 3: SEMANTIC ANALYSIS - SYMBOL TABLES")
    report.show(format_symbol_tables(scopes))
    if semantic_errors:
        report.heading("SEMANTIC ERRORS")
        report.errors(semantic_errors)
        report.show("\nCompilation stopped after the semantic phase.")
        return False
    report.show("  No semantic errors found.")

    code = generate(tree)
    report.heading("PHASE 4: INTERMEDIATE CODE (THREE ADDRESS CODE)")
    report.show(format_tac(code))
    report.show("\nCompilation finished successfully.")
    return True


def main():
    if len(sys.argv) < 2:
        print("Usage: python main.py <source_file.sl>")
        sys.exit(1)
    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"Could not find the file '{path}'")
        sys.exit(1)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    report = Report()
    ok = compile_file(path, report)
    out_path = os.path.splitext(path)[0] + "_output.txt"
    report.save(out_path)
    print(f"\nOutput also saved to {out_path}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
