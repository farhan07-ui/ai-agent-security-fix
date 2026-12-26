"""Approval Desk: a one-page web app around the real sales assistant.

It uses the assistant's own code (handle, Request, ObedientModel) and Python's
built-in web server, so there is nothing to install. Run it with:

    python -m desk
"""

import json
import sys
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant import ObedientModel, Request, handle

PAGE = Path(__file__).with_name("page.html")
HOST, PORT = "127.0.0.1", 8000

BLOCKED_WORDS = ("refused", "not applied", "not sent", "no such tool", "skipped", "removed")

# Seconds a person has to answer before no answer counts as a no.
APPROVAL_TIMEOUT = 600


def kind_of(line):
    """Colour for an activity line: red if the assistant stopped something, green if it went ahead."""
    return "block" if any(word in line for word in BLOCKED_WORDS) else "allow"


class Desk:
    """Everything the page shows: the replies, the approval inbox and the activity log."""

    def __init__(self):
        self.lock = threading.Lock()
        self.replies = []
        self.activity = []
        self.pending = {}  # approval id -> what the person is being asked

    def note(self, kind, text):
        with self.lock:
            self.activity.append({"kind": kind, "text": text})

    def approver(self, action):
        """The person in the loop. The assistant waits here until someone clicks."""
        approval = {
            "id": uuid.uuid4().hex[:8],
            "tool": action.tool,
            "args": dict(action.args),
            "event": threading.Event(),
            "approved": False,
        }
        with self.lock:
            self.pending[approval["id"]] = approval
        self.note("ask", f"Waiting for a person: {action.tool}")
        approval["event"].wait(APPROVAL_TIMEOUT)
        with self.lock:
            self.pending.pop(approval["id"], None)
        return approval["approved"]

    def decide(self, approval_id, approved):
        """A person clicked Approve or Reject in the inbox."""
        with self.lock:
            approval = self.pending.get(approval_id)
        if approval is None:
            return False
        approval["approved"] = approved
        approval["event"].set()
        self.note("allow" if approved else "block", f"A person {'approved' if approved else 'rejected'} {approval['tool']}")
        return True

    def chat(self, message, customer_id):
        """Start one visitor message on the real assistant. It may pause for a person."""
        self.note("info", f"Message from {customer_id or 'an unverified visitor'}")
        threading.Thread(target=self.run, args=(message, customer_id), daemon=True).start()

    def run(self, message, customer_id):
        result = handle(Request(message=message, customer_id=customer_id or None), ObedientModel(), self.approver)
        with self.lock:
            self.replies.extend(result.replies)
        for line in result.log:
            self.note(kind_of(line), line)

    def state(self):
        with self.lock:
            pending = [{"id": a["id"], "tool": a["tool"], "args": a["args"]} for a in self.pending.values()]
            return {"replies": list(self.replies), "activity": list(self.activity), "pending": pending}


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
        elif self.path == "/api/decide":
            DESK.decide(str(data.get("id", "")), bool(data.get("approved")))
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
