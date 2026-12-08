"""Local HTTP and browser entry point. The review store is also usable without HTTP."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from .ink import HEIGHT, WIDTH
from .boards.review import BoardNotFound, Conflict, Reviews
from .boards.lesson_routes import is_lesson, lesson_get, lesson_post
from .classroom.packets import LessonMissing, Lessons


ROOT = Path(__file__).resolve().parents[1]
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


ASSETS["/lessons/"] = ("lessons/index.html", "text/html")
ASSETS["/lessons/lessons.css"] = ("lessons/lessons.css", "text/css")
for module in ("api", "board", "desk", "dom", "library", "matrix", "queue", "variants"):
    filename = f"lessons/{module}.js"
    ASSETS["/" + filename] = (filename, "text/javascript")


def samples():
    records = json.loads((ROOT / "samples" / "boards.json").read_text(encoding="utf-8"))
    return {record["id"]: record for record in records}


def handler_for(reviews):
    examples = samples()
    lessons = Lessons(reviews)

    class Handler(BaseHTTPRequestHandler):
        def send_bytes(self, status, body, content_type, headers=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def reply(self, status, payload):
            self.send_bytes(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

        def body(self):
            length = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "application/json" or not 1 <= length <= 1_500_000:
                raise ValueError("Send a JSON object of at most 1.5 MB.")
            obj = json.loads(self.rfile.read(length))
            if not isinstance(obj, dict):
                raise ValueError("Expected a JSON object.")
            return obj

        def do_GET(self):
            url = urlsplit(self.path)
            path = url.path
            try:
                if path in ASSETS:
                    name, mime = ASSETS[path]
                    self.send_bytes(200, (ROOT / "web" / name).read_bytes(), mime + "; charset=utf-8")
                elif is_lesson(url):
                    lesson_get(self, lessons, url)
                elif path == "/api/samples":
                    self.reply(200, {"width": WIDTH, "height": HEIGHT, "samples": list(examples.values())})
                elif path == "/api/boards":
                    self.reply(200, reviews.list())
                elif path.startswith("/api/boards/"):
                    self.reply(200, reviews.get(path.removeprefix("/api/boards/")))
                else:
                    self.reply(404, {"error": "Page not found."})
            except (BoardNotFound, LessonMissing) as exc:
                self.reply(404, {"error": str(exc)})
            except Conflict as exc:
                self.reply(409, {"error": str(exc)})
            except ValueError as exc:
                self.reply(422, {"error": str(exc)})

        def do_POST(self):
            url = urlsplit(self.path)
            path = url.path
            parts = path.strip("/").split("/")
            try:
                if is_lesson(url):
                    lesson_post(self, lessons, url)
                elif path == "/api/boards":
                    board = self.body()
                    self.reply(201, reviews.create(board.get("strokes"), board.get("title")))
                elif path == "/api/compare":
                    query = self.body()
                    first, second = query.get("left"), query.get("right")
                    if not isinstance(first, str) or not isinstance(second, str):
                        raise ValueError("Choose two saved boards.")
                    self.reply(200, reviews.compare(first, second))
                elif len(parts) == 4 and parts[:2] == ["api", "boards"] and parts[3] == "review":
                    edit = self.body()
                    target = edit.get("node") or edit.get("target") or edit.get("part")
                    self.reply(200, reviews.revise(parts[2], edit.get("revision"), target,
                                                   edit.get("operation"), edit.get("value")))
                elif len(parts) == 4 and parts[:2] == ["api", "boards"] and parts[3] == "reform":
                    edit = self.body()
                    target = edit.get("node") or edit.get("target") or edit.get("part")
                    self.reply(200, reviews.reform(parts[2], edit.get("revision"),
                                                   target, edit.get("value")))
                else:
                    self.reply(404, {"error": "Action not found."})
            except (BoardNotFound, LessonMissing) as exc:
                self.reply(404, {"error": str(exc)})
            except Conflict as exc:
                self.reply(409, {"error": str(exc)})
            except ValueError as exc:
                self.reply(422, {"error": str(exc)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=Path("var/boards.sqlite3"))
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    app = Reviews(args.db)
    with ThreadingHTTPServer((args.host, args.port), handler_for(app)) as server:
        print(f"InkEquate is listening at http://{args.host}:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
