import sys
import os
import glob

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


# when no file is given, finds the .sl files next to main.py (and in tests/) and lets the user pick one
def pick_source_file():
    base = os.path.dirname(os.path.abspath(__file__))
    found = sorted(glob.glob(os.path.join(base, "*.sl"))) + sorted(glob.glob(os.path.join(base, "tests", "*.sl")))
    if not found:
        return None
    names = [os.path.relpath(f, base) for f in found]
    if len(found) == 1:
        print(f"No file given, compiling {names[0]}\n")
        return found[0]
    print("No file given. SmartLang files found:")
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name}")
    try:
        choice = input(f"Enter a number to compile (1-{len(found)}, Enter = 1): ").strip()
    except EOFError:
        choice = ""
    print()
    if choice == "":
        return found[0]
    if choice.isdigit() and 1 <= int(choice) <= len(found):
        return found[int(choice) - 1]
    print(f"'{choice}' is not one of the listed numbers.")
    sys.exit(1)


# python main.py -i [file] opens the interactive shell instead of compiling straight away
def open_shell(args):
    from shell import Shell
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    shell = Shell()
    if args:
        shell.cmd_load(args[0])
    shell.run()


# python main.py with no arguments starts the web workbench on localhost
def open_workbench(args):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui"))
    import server
    port = 8765
    if "--port" in args:
        spot = args.index("--port")
        if spot + 1 >= len(args) or not args[spot + 1].isdigit():
            print("Usage: python main.py --port <number>")
            sys.exit(1)
        port = int(args[spot + 1])
    server.run(port, open_browser="--no-browser" not in args)


def main():
    args = sys.argv[1:]
    if args and args[0] in ("-i", "--shell"):
        open_shell(args[1:])
        return
    if not args or args[0] in ("--web", "--port", "--no-browser"):
        open_workbench(args)
        return
    if args[0] == "--cli":
        path = pick_source_file()
        if path is None:
            print("No .sl file found. Usage: python main.py <source_file.sl>")
            sys.exit(1)
    else:
        path = args[0]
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
