from urllib.parse import parse_qs

from ..classroom.criteria import identity
from ..classroom.packets import LessonMissing
from ..classroom.queue import review_queue
from ..classroom.report import criteria_sheet, csv_report, html_report
from ..classroom.rubric import rubric_evidence
from ..classroom.variants import variants
from .review import Conflict

PREFIX = "/api/lessons"


def is_lesson(url):
    return url.path == PREFIX or url.path.startswith(PREFIX + "/")


def specific(url):
    return url.path[len(PREFIX):].strip("/").split("/")


def export(handler, lessons, key, kind, query):
    revision, payload = lessons.bundle(key)
    expected = parse_qs(query).get("revision")
    if expected is not None and expected != [str(revision)]:
        raise Conflict("Open the current lesson before downloading a handout.")
    if kind == "review.csv":
        mimetype, content = "text/csv; charset=utf-8", csv_report(payload, revision)
    elif kind == "criteria.csv":
        mimetype, content = "text/csv; charset=utf-8", criteria_sheet(payload, revision)
    else:
        mimetype, content = "text/html; charset=utf-8", html_report(payload, revision)
    safe = identity(key, "lesson")
    name = f"inkequate-{safe}-r{revision}-{kind}"
    handler.send_bytes(200, content, mimetype, {"Content-Disposition": f'attachment; filename="{name}"'})


def lesson_get(handler, lessons, url):
    if url.path == PREFIX:
        handler.reply(200, lessons.all())
        return
    path = specific(url)
    if len(path) == 1:
        handler.reply(200, lessons.detail(path[0]))
    elif len(path) == 3 and path[1] == "cards":
        handler.reply(200, rubric_evidence(lessons.evidence(path[0], path[2])))
    elif len(path) == 2 and path[1] == "queue":
        revision, payload = lessons.bundle(path[0])
        settings = parse_qs(url.query, keep_blank_values=True)
        if settings.get("revision") not in (None, [str(revision)]):
            raise Conflict("Reload the lesson before opening this review queue.")
        get = lambda key, default: settings.get(key, [default])[0]
        handler.reply(200, review_queue(payload, revision, get("kind", "any"),
                                       get("criterion", ""), get("order", "packet")))
    elif len(path) == 2 and path[1] == "variants":
        revision, payload = lessons.bundle(path[0])
        expected = parse_qs(url.query).get("revision")
        if expected is not None and expected != [str(revision)]:
            raise Conflict("Reload the current packet before comparing its boards.")
        handler.reply(200, variants(payload, revision))
    elif len(path) == 2 and path[1] in {"review.csv", "criteria.csv", "handout.html"}:
        export(handler, lessons, path[0], path[1], url.query)
    else:
        handler.reply(404, {"error": "Page not found."})


def lesson_post(handler, lessons, url):
    if url.path == PREFIX:
        handler.reply(201, lessons.create(handler.body()))
        return
    path = specific(url)
    if len(path) == 2 and path[1] == "edit":
        handler.reply(200, lessons.edit(path[0], handler.body()))
    else:
        handler.reply(404, {"error": "Action not found."})

