import time

import json
import os
import urllib.request
import urllib.error
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler

BASE = Path(__file__).parent

class Handler(SimpleHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/results":
            try:
                file_path = BASE / "pilot.jsonl"
                data = [
                    json.loads(line)
                    for line in file_path.read_text().splitlines()
                    if line.strip()
                ]
                self.send_json(200, data)
            except Exception as error:
                self.send_json(500, {"error": str(error)})
            return

        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/gemini":
            self.send_json(404, {"error": "Endpoint not found"})
            return

        key = os.environ.get("GEMINI_API_KEY", "").strip()

        if not key:
            self.send_json(503, {
                "error": "GEMINI_API_KEY is not configured in the server environment."
            })
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            case = json.loads(self.rfile.read(length))

            prompt = (
                "You are a renewal operations assistant. "
                "Explain this renewal case using only the supplied JSON. "
                "Do not invent approvals, facts, or actions. "
                "Clearly distinguish confirmed facts from pending items. "
                "Give a concise operational summary with these headings: "
                "Situation, Confirmed facts, Pending items, Recommended next step.\n\n"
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

            url = (
                "https://generativelanguage.googleapis.com/v1beta/"
               "models/gemini-3.5-flash-lite:generateContent"
            )

            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": key
                },
                method="POST"
            )
            result = None

            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=45) as response:
                        result = json.loads(response.read().decode("utf-8"))
                    break

                except urllib.error.HTTPError as error:
                    if error.code not in (429, 500, 502, 503, 504):
                        raise

                    if attempt == 2:
                        raise

                    print(
                        f"Gemini temporarily unavailable. "
                        f"Retrying in {2 ** (attempt + 1)} seconds..."
                    )
                    time.sleep(2 ** (attempt + 1))

                except urllib.error.URLError:
                    if attempt == 2:
                        raise

                    print("Gemini network issue. Retrying...")
                    time.sleep(2 ** (attempt + 1))

            candidates = result.get("candidates", [])
            if not candidates:
                self.send_json(502, {
                    "error": "Gemini returned no candidates.",
                    "details": result.get("promptFeedback", result)
                })
                return

            parts = candidates[0].get("content", {}).get("parts", [])
            answer = "\n".join(
                part["text"] for part in parts if "text" in part
            ).strip()

            if not answer:
                self.send_json(502, {
                    "error": "Gemini returned an empty response."
                })
                return

            self.send_json(200, {"text": answer})

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            print("GEMINI API ERROR:", error.code, details)
            self.send_json(error.code, {
                "error": "Gemini API rejected the request.",
                "details": details
            })

        except urllib.error.URLError as error:
            print("NETWORK ERROR:", repr(error))
            self.send_json(502, {
                "error": "Could not connect to Gemini.",
                "details": str(error.reason)
            })

        except Exception as error:
            print("SERVER ERROR:", repr(error))
            self.send_json(500, {
                "error": str(error)
            })

    def log_message(self, format, *args):
        print(format % args)


if __name__ == "__main__":
    os.chdir(BASE)
    print("Renewal dashboard: http://localhost:8000")
    HTTPServer(("127.0.0.1", 8000), Handler).serve_forever()
