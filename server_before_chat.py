import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler

from starter import TABLES, read, prepare, answer

BASE = Path(__file__).parent
DATA = BASE / "data" / "1000" / "renewal"

TABLE_DATA = {
    name: list(read(DATA, name))
    for name in TABLES
}
CONTEXT = prepare(TABLE_DATA)

QUESTIONS = list(read(DATA, "questions"))
RESULTS = [dict(answer(q, CONTEXT), q=q["id"]) for q in QUESTIONS]
QUESTION_BY_ID = {q["id"]: q for q in QUESTIONS}
RESULT_BY_ID = {r["q"]: r for r in RESULTS}


def safe_case(qid):
    question = QUESTION_BY_ID.get(qid)
    result = RESULT_BY_ID.get(qid)

    if not question or not result:
        return None

    if not any(result.get(group) for group in
               ("agreement", "price", "approval", "followup", "next")):
        return None

    task = next(
        (t for t in TABLE_DATA["tasks"]
         if t["id"] == question["task"]),
        None
    )

    if not task:
        return None

    timestamp = question["at"]
    room = task["room"]
    org = question["org"]

    evidence = {}
    for name, rows in TABLE_DATA.items():
        evidence[name] = [
            row for row in rows
            if row.get("org") == org
            and row.get("room") == room
            and row.get("at", "") <= timestamp
        ]

    return {
        "question": question,
        "result": result,
        "task": task,
        "evidence": evidence
    }


class Handler(SimpleHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/results":
            self.send_json(200, RESULTS)
            return

        if self.path.startswith("/api/case/"):
            qid = self.path.split("/api/case/", 1)[1]
            case = safe_case(qid)
            if case is None:
                self.send_json(404, {"error": "Case not found or unavailable"})
            else:
                self.send_json(200, case)
            return

        if self.path == "/api/analytics":
            actions = {}
            states = {}
            for result in RESULTS:
                action = (result.get("next") or {}).get("action", "unknown")
                state = (result.get("followup") or {}).get("state", "unknown")
                actions[action] = actions.get(action, 0) + 1
                states[state] = states.get(state, 0) + 1

            self.send_json(200, {
                "total": len(RESULTS),
                "actions": actions,
                "followups": states,
                "pending_approvals": sum(
                    1 for r in RESULTS
                    if not (r.get("approval") or {}).get("cleared", False)
                )
            })
            return

        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/gemini":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key:
            self.send_json(503, {"error": "Gemini API key is not configured."})
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            case = json.loads(self.rfile.read(length))

            prompt = (
                "You are a renewal operations assistant. Explain this case "
                "using only the supplied JSON. Do not invent facts or approvals. "
                "Separate confirmed facts, pending items and next steps.\n\n"
                + json.dumps(case, ensure_ascii=False)
            )

            payload = json.dumps({
                "contents": [{
                    "role": "user",
                    "parts": [{"text": prompt}]
                }],
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": 700
                }
            }).encode("utf-8")

            req = urllib.request.Request(
                "https://generativelanguage.googleapis.com/v1beta/"
                "models/gemini-3.5-flash-lite:generateContent",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": key
                },
                method="POST"
            )

            with urllib.request.urlopen(req, timeout=45) as response:
                result = json.loads(response.read().decode("utf-8"))

            candidates = result.get("candidates", [])
            if not candidates:
                self.send_json(502, {"error": "Gemini returned no answer."})
                return

            parts = candidates[0].get("content", {}).get("parts", [])
            text = "\n".join(
                part["text"] for part in parts if "text" in part
            ).strip()

            self.send_json(200, {"text": text})

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            self.send_json(error.code, {
                "error": "Gemini API error",
                "details": details
            })
        except Exception as error:
            self.send_json(500, {"error": str(error)})

    def log_message(self, format, *args):
        print(format % args)


if __name__ == "__main__":
    os.chdir(BASE)
    print("Renewal dashboard: http://localhost:8000")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()