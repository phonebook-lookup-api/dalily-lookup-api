# wsgi.py - Dalily Lookup API (number search + name search)
# Endpoints:
#   GET  /health
#   GET  /lookup-number?number=+967737958704&country=967
#   GET  /lookup-name?name=محمد&country=967&offset=0
#   POST /lookup-number  {"number": "...", "country": "967"}
#   POST /lookup-name    {"name": "...", "country": "967", "offset": 0}
# Auth: X-Api-Key header or ?key= query param.
import json
import os
import sys
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine

API_KEY = os.environ.get("API_KEY", "")
if not API_KEY:
    _kf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_key.txt")
    if os.path.exists(_kf):
        with open(_kf, encoding="utf-8") as _fh:
            API_KEY = _fh.read().strip()

DEFAULT_COUNTRY = "967"


def _read_body(environ):
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    raw = environ["wsgi.input"].read(length) if length else b""
    try:
        return json.loads(raw.decode("utf-8")) if raw else {}
    except Exception:
        return {}


def application(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET")
    path = environ.get("PATH_INFO", "/")
    qs = parse_qs(environ.get("QUERY_STRING", ""))

    def send(code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        start_response(code, [("Content-Type", "application/json"),
                              ("Content-Length", str(len(body))),
                              ("Access-Control-Allow-Origin", "*"),
                              ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
                              ("Access-Control-Allow-Headers", "X-Api-Key, Content-Type")])
        return [body]

    # CORS preflight: رد بدون مفتاح، حتى يقبل المتصفح الطلبات من أي موقع
    if method == "OPTIONS":
        start_response("204 No Content", [("Access-Control-Allow-Origin", "*"),
                                          ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
                                          ("Access-Control-Allow-Headers", "X-Api-Key, Content-Type"),
                                          ("Content-Length", "0")])
        return [b""]

    if path == "/health":
        return send("200 OK", {
            "ok": True,
            "service": "dalily-lookup",
            "endpoints": [
                "GET /lookup-number?number=...&country=967",
                "GET /lookup-name?name=...&country=967&offset=0",
                "POST /lookup-number",
                "POST /lookup-name",
            ],
        })

    if path not in ("/lookup-number", "/lookup-name"):
        return send("404 Not Found", {"ok": False, "error": "not found"})

    key = environ.get("HTTP_X_API_KEY", "") or (qs.get("key") or [""])[0]
    if not key or key != API_KEY:
        return send("401 Unauthorized", {"ok": False, "error": "unauthorized"})
    if method not in ("GET", "POST"):
        return send("405 Method Not Allowed", {"ok": False, "error": "method not allowed"})

    data = _read_body(environ) if method == "POST" else {}
    if not isinstance(data, dict):
        data = {}

    def param(name, default=""):
        if method == "GET":
            return (qs.get(name) or [""])[0] or default
        v = data.get(name, "")
        return str(v) if v != "" else default

    try:
        if path == "/lookup-number":
            number = param("number")
            if not number:
                return send("400 Bad Request", {"ok": False, "error": "number required"})
            country = param("country", DEFAULT_COUNTRY)
            res = engine.search_number(number, country)
            return send("200 OK", {
                "status": "ok", "mode": "number",
                "number": res["number"], "country": res["country"],
                "country_name": res["country_name"],
                "count": len(res["entries"]), "total": res["total"],
                "has_more": res["has_more"], "results": res["entries"],
            })

        name = param("name")
        if not name:
            return send("400 Bad Request", {"ok": False, "error": "name required"})
        country = param("country", DEFAULT_COUNTRY)
        try:
            offset = int(param("offset", "0") or 0)
        except ValueError:
            offset = 0
        res = engine.search_name(name, country, offset=max(offset, 0))
        return send("200 OK", {
            "status": "ok", "mode": "name",
            "name": res["name"], "country": res["country"],
            "country_name": res["country_name"], "offset": res["offset"],
            "count": len(res["entries"]), "total": res["total"],
            "has_more": res["has_more"], "results": res["entries"],
        })
    except engine.LookupError as exc:
        return send("502 Bad Gateway", {"ok": False, "status": "error", "error": str(exc)})
    except Exception as exc:  # pragma: no cover
        return send("500 Internal Server Error",
                    {"ok": False, "status": "error", "error": f"{type(exc).__name__}: {exc}"})
