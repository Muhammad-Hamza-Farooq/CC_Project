import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import bridge
import server
from shell import EXAMPLES


def example(name):
    return "\n".join(EXAMPLES[name]) + "\n"


def sample_source():
    with open(os.path.join(ROOT, "sample.sl"), encoding="utf-8") as f:
        return f.read()


# checks that the bridge hands the page the same results the compiler itself produces
class BridgeTests(unittest.TestCase):
    def test_valid_program_passes_every_phase(self):
        res = bridge.compile_source(sample_source())
        self.assertTrue(res["ok"])
        self.assertIsNone(res["failed_at"])
        self.assertEqual({p["status"] for p in res["phases"].values()}, {"ok"})
        self.assertEqual(res["stats"]["tokens"], len(res["tokens"]))
        self.assertGreater(res["stats"]["instructions"], 0)

    def test_trace_steps_have_token_positions(self):
        res = bridge.compile_source(sample_source())
        self.assertEqual(len(res["trace"]), res["stats"]["steps"])
        for step in res["trace"]:
            if "token" in step:
                self.assertTrue(0 <= step["token"] < len(res["tokens"]) + 1)
        first_match = next(s for s in res["trace"] if s["action"] == "match")
        self.assertEqual(res["tokens"][first_match["token"]]["value"], "const")

    def test_tac_lines_point_back_to_source(self):
        res = bridge.compile_source(sample_source())
        lines = len(sample_source().splitlines())
        instructions = [i for i in res["tac"] if i["type"] == "instr"]
        self.assertEqual(len(instructions), res["stats"]["instructions"])
        for item in instructions:
            self.assertTrue(1 <= item["line"] <= lines)

    def test_lexical_errors_stop_the_pipeline(self):
        res = bridge.compile_source(example("lexical"))
        self.assertEqual(res["failed_at"], "lexical")
        self.assertEqual(res["phases"]["syntax"]["status"], "skipped")
        self.assertIsNone(res["tree"])
        self.assertTrue(all(e["line"] for e in res["errors"]))

    def test_syntax_errors_keep_a_partial_tree(self):
        res = bridge.compile_source(example("syntax"))
        self.assertEqual(res["failed_at"], "syntax")
        self.assertEqual(res["tree"]["kind"], "Program")
        self.assertEqual(res["phases"]["semantic"]["status"], "skipped")

    def test_semantic_errors_fill_symbol_tables(self):
        res = bridge.compile_source(example("semantic"))
        self.assertEqual(res["failed_at"], "semantic")
        self.assertEqual(res["scopes"][0]["name"], "global")
        self.assertEqual(res["tac"], [])

    def test_console_matches_command_line_output(self):
        res = bridge.compile_source(sample_source())
        self.assertIn("PHASE 1", res["console"])
        self.assertIn("Compilation finished successfully", res["console"])

    def test_windows_line_endings_are_accepted(self):
        res = bridge.compile_source(sample_source().replace("\n", "\r\n"))
        self.assertTrue(res["ok"])

    def test_samples_include_sample_file_and_examples(self):
        names = [s["name"] for s in bridge.samples()]
        self.assertIn("sample.sl", names)
        self.assertIn("example: loop", names)


# runs the real HTTP server on a free port and talks to it like the browser does
class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.make_server(0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=10) as r:
            return r.status, r.read()

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read())

    def test_page_and_assets_are_served(self):
        for path in ("/", "/style.css", "/app.js"):
            status, body = self.get(path)
            self.assertEqual(status, 200)
            self.assertTrue(body)

    def test_health_and_samples(self):
        status, body = self.get("/api/health")
        self.assertEqual(json.loads(body)["mode"], "server")
        status, body = self.get("/api/samples")
        self.assertTrue(any(s["name"] == "sample.sl" for s in json.loads(body)))

    def test_compile_endpoint(self):
        status, data = self.post("/api/compile", json.dumps({"source": example("loop")}).encode())
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_bad_requests_are_rejected(self):
        self.assertEqual(self.post("/api/compile", b"not json")[0], 400)
        self.assertEqual(self.post("/api/compile", json.dumps({"source": 5}).encode())[0], 400)
        self.assertEqual(self.post("/api/other", b"{}")[0], 404)


# python main.py with no file should start the workbench on localhost
class MainLaunchTests(unittest.TestCase):
    def test_main_starts_local_server(self):
        proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py"), "--no-browser", "--port", "8790"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
        try:
            line = proc.stdout.readline()
            self.assertIn("running at http://127.0.0.1:", line)
            url = line.split("running at ")[1].strip()
            for _ in range(50):
                try:
                    with urllib.request.urlopen(url + "api/health", timeout=2) as r:
                        self.assertTrue(json.loads(r.read())["ok"])
                        break
                except urllib.error.URLError:
                    time.sleep(0.1)
            else:
                self.fail("server did not answer")
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            proc.stdout.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
