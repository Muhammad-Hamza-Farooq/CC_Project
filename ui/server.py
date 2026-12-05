import argparse
import json
import os
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bridge

MAX_BODY = 512 * 1024


# serves the UI files and answers the three API calls the page makes
class WorkbenchHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def log_message(self, fmt, *args):
        pass

    def send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        if self.path == "/api/health":
            self.send_json({"ok": True, "mode": "server", "python": sys.version.split()[0]})
        elif self.path == "/api/samples":
            self.send_json(bridge.samples())
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/api/compile":
            self.send_json({"error": "not found"}, 404)
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self.send_json({"error": "source file is too large"}, 413)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            source = payload.get("source", "")
            if not isinstance(source, str):
                raise ValueError("source must be text")
        except (ValueError, UnicodeDecodeError) as exc:
            self.send_json({"error": f"bad request: {exc}"}, 400)
            return
        try:
            self.send_json(bridge.compile_source(source))
        except Exception as exc:
            self.send_json({"error": f"the compiler crashed: {exc!r}"}, 500)


# tries the given port and the next few, in case one is already taken
def make_server(port):
    for candidate in range(port, port + 20):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), WorkbenchHandler)
        except OSError:
            continue
    raise SystemExit(f"Could not find a free port between {port} and {port + 19}.")


# starts the workbench and keeps serving until Ctrl+C
def run(port=8765, open_browser=True):
    server = make_server(port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"SmartLang Workbench is running at {url}", flush=True)
    print("Press Ctrl+C to stop it.", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def main():
    options = argparse.ArgumentParser(description="SmartLang Workbench - the web interface for the SmartLang compiler")
    options.add_argument("--port", type=int, default=8765)
    options.add_argument("--no-browser", action="store_true", help="do not open the browser automatically")
    args = options.parse_args()
    run(args.port, not args.no_browser)


if __name__ == "__main__":
    main()
