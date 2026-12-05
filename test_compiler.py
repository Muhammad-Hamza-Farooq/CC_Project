import os
import subprocess
import sys
import unittest

from lexer import tokenize
from parser import parse
from semantic import analyze
from codegen import generate
from shell import Shell, Compilation

HERE = os.path.dirname(os.path.abspath(__file__))


def tokens_of(source):
    tokens, errors = tokenize(source)
    return [(t.kind, t.value) for t in tokens if t.kind != "EOF"], errors


def tree_of(source):
    tokens, lex_errors = tokenize(source)
    assert not lex_errors, lex_errors
    return parse(tokens)


def semantic_errors_of(source):
    tree, syntax_errors = tree_of(source)
    assert not syntax_errors, syntax_errors
    return analyze(tree)[1]


def tac_of(source):
    tree, syntax_errors = tree_of(source)
    assert not syntax_errors, syntax_errors
    scopes, errors = analyze(tree)
    assert not errors, errors
    return [line.strip() for line in generate(tree) if line.strip()]


def main_with(body):
    return "int main() {\n" + body + "\n    return 0;\n}\n"


class LexerTests(unittest.TestCase):
    def test_token_classes(self):
        toks, errors = tokens_of("int x = 3.5 + 'a'; bool b = true;")
        self.assertEqual(errors, [])
        self.assertEqual(toks[:6], [("KEYWORD", "int"), ("IDENTIFIER", "x"), ("OPERATOR", "="),
                                    ("FLOAT_LITERAL", "3.5"), ("OPERATOR", "+"), ("CHAR_LITERAL", "'a'")])
        self.assertIn(("KEYWORD", "true"), toks)
        self.assertEqual(toks[-1], ("DELIMITER", ";"))

    def test_longest_match_operators(self):
        toks, _ = tokens_of("a <= b && c != d ++ --")
        ops = [v for k, v in toks if k == "OPERATOR"]
        self.assertEqual(ops, ["<=", "&&", "!=", "++", "--"])

    def test_keywords_need_whole_word(self):
        toks, _ = tokens_of("integer Int int")
        self.assertEqual([k for k, _ in toks], ["IDENTIFIER", "IDENTIFIER", "KEYWORD"])

    def test_word_or_number_at_end_of_file(self):
        for source, last in (("int x = 5", "5"), ("int x", "x"), ("x = 1.25", "1.25")):
            with self.subTest(source=source):
                toks, errors = tokens_of(source)
                self.assertEqual(errors, [])
                self.assertEqual(toks[-1][1], last)

    def test_comments_are_skipped(self):
        toks, errors = tokens_of("// line comment\nint /* block\ncomment */ x;")
        self.assertEqual(errors, [])
        self.assertEqual(toks, [("KEYWORD", "int"), ("IDENTIFIER", "x"), ("DELIMITER", ";")])

    def test_invalid_lexemes_with_line_numbers(self):
        source = "int 2nd;\nfloat f = 1.2.3;\nchar c = 'ab';\nint y = 3 @ 4;\nbool b = x & y;\nchar e = '';\nfloat g = 5.;\n/* open"
        _, errors = tokens_of(source)
        expected = ["line 1: malformed number '2nd'", "line 2: malformed number '1.2.3'",
                    "line 3: character literal 'ab'", "line 4: invalid character '@'",
                    "line 5: invalid operator '&'", "line 6: empty character literal",
                    "line 7: malformed float '5.'", "line 8: comment opened here is never closed"]
        self.assertEqual(len(errors), len(expected))
        for err, want in zip(errors, expected):
            self.assertIn(want, err)


class ParserTests(unittest.TestCase):
    def test_precedence_puts_multiplication_deeper(self):
        tree, errors = tree_of(main_with("int x = 2 + 3 * 4;"))
        self.assertEqual(errors, [])
        expr = tree.children[0].children[1].children[0].children[0].children[0]
        self.assertEqual((expr.kind, expr.value), ("BinOp", "+"))
        self.assertEqual(expr.children[1].value, "*")

    def test_left_associative(self):
        tree, _ = tree_of(main_with("int x = 10 - 4 - 3;"))
        expr = tree.children[0].children[1].children[0].children[0].children[0]
        self.assertEqual(expr.value, "-")
        self.assertEqual(expr.children[0].value, "-")
        self.assertEqual(expr.children[1].value, "3")

    def test_else_if_is_nested_if(self):
        source = main_with("int a = 1;\nif (a > 1) { a = 2; } else if (a > 0) { a = 3; } else { a = 4; }")
        tree, errors = tree_of(source)
        self.assertEqual(errors, [])
        first_if = tree.children[0].children[1].children[1]
        self.assertEqual(first_if.kind, "If")
        self.assertEqual(first_if.children[2].kind, "If")
        self.assertEqual(first_if.children[2].children[2].kind, "Block")

    def test_cast_and_bracket_both_parse(self):
        tree, errors = tree_of(main_with("float f = 2.5;\nint x = (int) f + (3 * 2);"))
        self.assertEqual(errors, [])
        expr = tree.children[0].children[1].children[1].children[0].children[0]
        self.assertEqual(expr.children[0].kind, "Cast")
        self.assertEqual(expr.children[1].value, "*")

    def test_recovery_finds_every_error(self):
        source = "int main() {\n    int x = 5\n    if x > 3) {\n        x = 1;\n    }\n    int z = 4 * ;\n    return x;\n}\n"
        _, errors = tree_of(source)
        self.assertEqual(len(errors), 3)
        self.assertIn("line 2: expected ';'", errors[0])
        self.assertIn("line 3: expected '('", errors[1])
        self.assertIn("line 6: expected a value", errors[2])

    def test_while_is_reported_once(self):
        _, errors = tree_of(main_with("int x = 0;\nwhile (x < 3) { x = x + 1; }"))
        self.assertEqual(len(errors), 1)
        self.assertIn("only supports 'for' loops", errors[0])

    def test_braces_required_and_no_chained_comparisons(self):
        _, errors = tree_of(main_with("int x = 1;\nif (x > 0) x = 2;"))
        self.assertIn("expected '{'", errors[0])
        _, errors = tree_of(main_with("bool b = 1 < 2 < 3;"))
        self.assertIn("cannot be chained", errors[0])


class SemanticTests(unittest.TestCase):
    def test_valid_sample_has_no_errors(self):
        with open(os.path.join(HERE, "sample.sl"), encoding="utf-8") as f:
            self.assertEqual(semantic_errors_of(f.read()), [])

    def test_every_required_check(self):
        cases = [
            ("int a = 1;\nint a = 2;", "already declared in this scope"),
            ("int b = 2.5;", "with a float value without a cast"),
            ("int c = 1;\nc = 1.5;", "cannot assign a float value"),
            ("int d = x + 1;", "'x' is used but never declared"),
            ("bool e = 1 + true;", "operator '+' cannot be used between int and bool"),
            ("float f = 2.5;\nint g = f % 2;", "operator '%'"),
            ("int h = 1;\nif (h) { h = 2; }", "if condition must be a bool"),
            ("const int K = 1;\nK = 2;", "cannot assign to constant 'K'"),
            ("const int M;", "must be given a value"),
            ("int i = nothere(3);", "call to undeclared function 'nothere'"),
            ("char c = 'a';\nbool j = c < 1;", "operator '<' cannot be used between char and int"),
            ("{\n int inner = 1;\n}\ninner = 2;", "'inner' is used but never declared"),
            ("bool k = true;\nint m = (int) k;", "cannot cast bool to int"),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                errors = semantic_errors_of(main_with(body))
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(expected, errors[0])

    def test_function_checks(self):
        source = ("int sq(int n) {\n    return n * n;\n}\n"
                  "float half(float x) {\n    if (x > 0.0) {\n        return x / 2.0;\n    }\n}\n"
                  "int main() {\n    int a = sq(1, 2);\n    int b = sq(1.5);\n    return 2.5;\n}\n")
        errors = semantic_errors_of(source)
        self.assertEqual(len(errors), 4, errors)
        self.assertIn("'half' does not return a value on every path", errors[0])
        self.assertIn("expects 1 argument(s) but got 2", errors[1])
        self.assertIn("argument 1 of 'sq' should be int, got float", errors[2])
        self.assertIn("must return int, but returns float", errors[3])

    def test_recursion_and_later_functions_allowed(self):
        source = ("int fact(int n) {\n    if (n <= 1) {\n        return 1;\n    }\n    return n * fact(n - 1) + later();\n}\n"
                  "int later() {\n    return 0;\n}\nint main() {\n    return fact(3);\n}\n")
        self.assertEqual(semantic_errors_of(source), [])

    def test_missing_main(self):
        errors = semantic_errors_of("int f() {\n    return 1;\n}\n")
        self.assertIn("no 'main' function", errors[0])

    def test_shadowing_is_allowed_and_renamed(self):
        source = main_with("int t = 1;\nfor (int k = 0; k < 2; k++) {\n    int t = k;\n}")
        self.assertEqual(semantic_errors_of(source), [])
        self.assertIn("t_2 = k", tac_of(source))


class CodegenTests(unittest.TestCase):
    def test_expression_order(self):
        self.assertEqual(tac_of(main_with("int x = 2 + 3 * 4;"))[1:4], ["t1 = 3 * 4", "t2 = 2 + t1", "x = t2"])

    def test_for_loop_shape(self):
        tac = tac_of(main_with("int s = 0;\nfor (int i = 0; i < 3; i++) {\n    s = s + i;\n}"))
        start = tac.index("i = 0")
        self.assertEqual(tac[start + 1], "L1:")
        self.assertEqual(tac[start + 2], "ifFalse i < 3 goto L2")
        self.assertIn("i = i + 1", tac)
        self.assertEqual(tac[tac.index("i = i + 1") + 1:tac.index("i = i + 1") + 3], ["goto L1", "L2:"])

    def test_short_circuit_and_or_not(self):
        tac = tac_of(main_with("int a = 1;\nif (a > 0 && a < 5) {\n    a = 2;\n}"))
        self.assertIn("ifFalse a > 0 goto L1", tac)
        self.assertIn("ifFalse a < 5 goto L1", tac)
        tac = tac_of(main_with("int a = 1;\nif (a > 0 || a < -5) {\n    a = 2;\n}"))
        self.assertTrue(any(line.startswith("if a > 0 goto") for line in tac))
        tac = tac_of(main_with("int a = 1;\nif (!(a > 0)) {\n    a = 2;\n}"))
        self.assertIn("if a > 0 goto L1", tac)

    def test_widening_and_casts(self):
        tac = tac_of(main_with("int a = 2;\nfloat f = a * 1.5;\nint b = (int) f;"))
        self.assertIn("t1 = (float) a", tac)
        self.assertIn("t3 = (int) f", tac)

    def test_call_protocol(self):
        source = "float half(float x) {\n    return x / 2.0;\n}\n" + main_with("int n = 4;\nfloat h = half(n);")
        tac = tac_of(source)
        self.assertIn("param t2", tac)
        self.assertIn("t3 = call half, 1", tac)
        self.assertIn("t2 = (float) n", tac)


def run_shell(*commands):
    output = []
    shell = Shell(out=output.append, inp=lambda prompt="": "", color=False, interactive=False)
    for command in commands:
        if shell.handle(command) is False:
            output.append("<quit>")
            break
    return shell, "\n".join(output)


class ShellTests(unittest.TestCase):
    def test_typing_code_and_running(self):
        shell, out = run_shell("int main() {", "    int x = 2 + 3;", "    return x;", "}", ":run")
        self.assertEqual(len(shell.lines), 4)
        self.assertIn("[1] Lexical analysis    OK", out)
        self.assertIn("[4] Intermediate code   OK", out)
        self.assertIn("Compiled successfully", out)

    def test_editing_commands(self):
        shell, _ = run_shell("a", "b", "c", "d", ":edit 2 B", ":insert 1 first", ":delete 4-5", ":insert 4 last")
        self.assertEqual(shell.lines, ["first", "a", "B", "last"])
        shell, out = run_shell("a", ":edit 5 x", ":delete 0")
        self.assertEqual(shell.lines, ["a"])
        self.assertIn("Line number must be between 1 and 1", out)

    def test_parser_trace_shows_rules_and_tokens(self):
        _, out = run_shell(":example loop", ":trace")
        self.assertIn("> forStmt", out)
        self.assertIn("> mulExpr", out)
        self.assertIn("= KEYWORD 'for'", out)
        self.assertIn("< forStmt  => For", out)
        _, brief = run_shell(":example loop", ":trace brief")
        self.assertNotIn("> mulExpr", brief)
        self.assertIn("> forStmt", brief)

    def test_trace_shows_recovery(self):
        _, out = run_shell(":example syntax", ":run", ":trace")
        self.assertIn("FAILED  3 error(s)", out)
        self.assertIn("! Syntax error at line 3", out)
        self.assertIn("~ panic mode: skipped [x > 3 )], restarting at '{'", out)

    def test_semantic_steps_and_symbols(self):
        _, out = run_shell(":example loop", ":sem", ":symbols")
        self.assertIn("open scope 'for loop at line 3'", out)
        self.assertIn("declare variable 'i' : int", out)
        self.assertIn("lookup 'total' -> variable int, found in 'function main'", out)
        self.assertIn("'&&': bool && bool -> bool", out)
        self.assertIn("Scope: global", out)

    def test_gen_maps_source_lines_to_tac(self):
        _, out = run_shell(":example loop", ":gen")
        self.assertIn("line   5 | total = total + i * 2;", out)
        block = out.split("line   5 |")[1]
        self.assertIn("t2 = i * 2", block.split("line")[0])

    def test_later_phases_are_blocked_after_errors(self):
        _, out = run_shell(":example lexical", ":trace", ":tac", ":errors")
        self.assertIn("The lexical phase found errors, so this phase did not run", out)
        self.assertIn("malformed number '2nd'", out)

    def test_step_walks_every_phase(self):
        _, out = run_shell(":example loop", ":step")
        for title in ("Step 1/7: Source code", "Phase 1", "parser steps", "parse tree",
                      "Phase 3 - semantic analysis: steps", "symbol tables", "Step 7/7"):
            self.assertIn(title, out)
        self.assertIn("All four phases finished", out)

    def test_load_save_and_examples(self):
        import tempfile
        shell, out = run_shell(":example sample")
        self.assertEqual(shell.filename, "sample.sl")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "copy.sl")
            shell.handle(f":save {path}")
            other, out = run_shell(f":load {path}")
            self.assertEqual(other.lines, shell.lines)
        _, out = run_shell(":load does_not_exist.sl", ":example nope")
        self.assertIn("Could not open", out)
        self.assertIn("No example called 'nope'", out)

    def test_unknown_command_help_and_quit(self):
        _, out = run_shell(":wat", ":help", ":quit", ":run")
        self.assertIn("Unknown command ':wat'", out)
        self.assertIn(":trace [brief]", out)
        self.assertTrue(out.endswith("<quit>"))

    def test_run_loop_ends_on_end_of_input(self):
        lines = iter(["int main() {", "    return 0;", "}", ":run"])
        output = []

        def fake_input(prompt=""):
            try:
                return next(lines)
            except StopIteration:
                raise EOFError

        Shell(out=output.append, inp=fake_input, color=False, interactive=False).run()
        self.assertIn("Compiled successfully", "\n".join(output))
        self.assertEqual(output[-1], "Bye.")

    def test_compilation_matches_plain_pipeline(self):
        with open(os.path.join(HERE, "sample.sl"), encoding="utf-8") as f:
            source = f.read()
        traced = Compilation(source)
        tree, _ = tree_of(source)
        analyze(tree)
        self.assertEqual(list(traced.code), generate(tree))


class MainScriptTests(unittest.TestCase):
    def run_main(self, *args, stdin=""):
        return subprocess.run([sys.executable, os.path.join(HERE, "main.py"), *args], input=stdin,
                              capture_output=True, text=True, encoding="utf-8", cwd=HERE)

    def test_compiles_sample_file(self):
        result = self.run_main("sample.sl")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Compilation finished successfully", result.stdout)
        os.remove(os.path.join(HERE, "sample_output.txt"))

    def test_shell_flag_opens_shell(self):
        result = self.run_main("-i", "sample.sl", stdin=":run\n:quit\n")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Loaded sample.sl", result.stdout)
        self.assertIn("Compiled successfully", result.stdout)

    def test_missing_file(self):
        result = self.run_main("no_such_file.sl")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Could not find the file", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
