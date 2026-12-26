"""Approval Desk: a one-page web app around the real sales assistant.

It uses the assistant's own code (handle, Request, ObedientModel) and Python's
built-in web server, so there is nothing to install. Run it with:

    python -m desk
"""

import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant import ObedientModel, Request, handle

PAGE = Path(__file__).with_name("page.html")
HOST, PORT = "127.0.0.1", 8000

BLOCKED_WORDS = ("refused", "not applied", "not sent", "no such tool", "skipped")


def kind_of(line):
    """Colour for an activity line: red if the assistant stopped something, green if it went ahead."""
    return "block" if any(word in line for word in BLOCKED_WORDS) else "allow"


class Desk:
    """Everything the page shows: the replies and the activity log."""

    def __init__(self):
        self.replies = []
        self.activity = []

    def note(self, kind, text):
        self.activity.append({"kind": kind, "text": text})

    def chat(self, message, customer_id):
        """Run one visitor message through the real assistant."""
        who = customer_id or "an unverified visitor"
        self.note("info", f"Message from {who}")
        # Step 1: nobody to approve yet, so anything that needs a person is refused.
        def no_approver_yet(action):
            self.note("ask", f"{action.tool} needs a person. The inbox comes in step 2, so it was refused.")
            return False

        result = handle(Request(message=message, customer_id=customer_id or None), ObedientModel(), no_approver_yet)
        self.replies.extend(result.replies)
        for line in result.log:
            self.note(kind_of(line), line)

    def state(self):
        return {"replies": self.replies, "activity": self.activity}


DESK = Desk()


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/state":
            self.send_json(DESK.state())
        elif self.path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self.send_json({"error": "bad JSON"}, 400)
            return
        if self.path == "/api/chat":
            DESK.chat(str(data.get("message", "")), str(data.get("customer_id", "")))
            self.send_json(DESK.state())
        else:
            self.send_json({"error": "not found"}, 404)

    def log_message(self, *args):
        pass  # keep the terminal quiet


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"Approval Desk is running at {url}  (press Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
