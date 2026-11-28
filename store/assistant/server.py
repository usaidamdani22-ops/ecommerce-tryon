"""MyStore web server: serves the website AND the shopping assistant's API from one place (Python standard library only).

    py -3 assistant/server.py            (START-WEBSITE.bat does this)  ->  http://localhost:5500

Endpoints
  GET  /, /about.html, /contact.html, /css/*, /js/*, /images/*     the website (nothing else in the folder is served)
  POST /api/assistant/chat   {"sid", "text", "state": {"cart": {id: qty}, "saved": [ids], "page"}}
                             -> {"sid", "reply", "products": [ids], "actions": [{tool, args, confirm?}], "suggestions", "card", "kind", "engine"}
  GET  /api/assistant/health

Settings (environment or assistant/.env): ASSISTANT_HOST (default 127.0.0.1), ASSISTANT_PORT (5500),
ASSISTANT_ALLOWED_ORIGINS (comma list of other sites allowed to call the API), GEMINI_API_KEY / OPENROUTER_API_KEY / ANTHROPIC_API_KEY (optional).
"""
import json, mimetypes, os, pathlib, re, secrets, sys, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit, parse_qs

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load_env(path):
    """Minimal .env reader (KEY=value, # comments). Real environment variables always win."""
    if not path.exists(): return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k, v = line.split("=", 1)
        v = v.strip()
        if v[:1] in "\"'" and v[-1:] == v[:1] and len(v) > 1: v = v[1:-1]
        else: v = re.sub(r"\s+#.*$", "", v)
        os.environ.setdefault(k.strip(), v)


load_env(HERE / ".env")
import brain, catalog, llm  # noqa: E402  (after the .env is loaded)

ROOT = catalog.ROOT
# Make the project root importable so the Python ML recommender can be loaded.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VERSION = "1.0"
PAGES = {"/": "index.html", "/index.html": "index.html", "/about.html": "about.html", "/contact.html": "contact.html"}
STATIC_DIRS = {"css", "js", "images"}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".txt": "text/plain; charset=utf-8",
         ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml", ".avif": "image/avif"}
MAX_BODY, MAX_TEXT = 16 * 1024, 500
SID_RX = re.compile(r"[A-Za-z0-9_-]{8,64}")
RATE = {"sid": (int(os.getenv("ASSISTANT_RATE_LIMIT", "14")), 10.0),         # at most N messages per 10 seconds per chat
        "ip": (int(os.getenv("ASSISTANT_RATE_LIMIT_IP", "40")), 10.0)}       # ... and per visitor address
_hits, _hits_lock = {}, threading.Lock()


def allowed_origins():
    return {o.strip().rstrip("/") for o in os.getenv("ASSISTANT_ALLOWED_ORIGINS", "").split(",") if o.strip()}


def rate_ok(kind, key):
    n, win = RATE[kind]
    now = time.time()
    with _hits_lock:
        if len(_hits) > 5000: _hits.clear()
        stamps = [t for t in _hits.get((kind, key), []) if now - t < win]
        ok = len(stamps) < n
        if ok: stamps.append(now)
        _hits[(kind, key)] = stamps
        return ok


def static_path(url_path):
    """Map a URL to a file we are willing to serve, or None. Only the site's pages and css/js/images folders are public:
    assistant/ (code, .env), Project_ULTRA/ and anything else in the folder are never served."""
    path = unquote(url_path)
    if path in PAGES: return ROOT / PAGES[path]
    if path == "/favicon.ico": return ROOT / "images" / "favicon.svg"
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2 or parts[0] not in STATIC_DIRS or any(p.startswith(".") or p in ("..",) for p in parts): return None
    f = (ROOT.joinpath(*parts)).resolve()
    base = (ROOT / parts[0]).resolve()
    if base not in f.parents or not f.is_file() or f.suffix.lower() not in TYPES: return None
    return f


class Handler(BaseHTTPRequestHandler):
    server_version = "MyStore"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):                      # quiet: only errors and API calls
        if os.getenv("ASSISTANT_QUIET"): return
        if args and (str(args[0]).startswith(("POST", "GET /api")) or (len(args) > 1 and str(args[1])[:1] in "45")):
            sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    # ---- helpers
    def _headers(self, status, ctype, length, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()

    def _json(self, status, obj, extra=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._headers(status, "application/json; charset=utf-8", len(body), {"Cache-Control": "no-store", **(extra or {})})
        self.wfile.write(body)

    def _origin_check(self):
        """Same-site requests are always fine; other sites only when listed in ASSISTANT_ALLOWED_ORIGINS. Returns (ok, cors_headers)."""
        origin = (self.headers.get("Origin") or "").rstrip("/")
        if not origin: return True, {}
        host = self.headers.get("Host", "")
        if urlsplit(origin).netloc == host: return True, {}
        if origin in allowed_origins():
            return True, {"Access-Control-Allow-Origin": origin, "Vary": "Origin", "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
                          "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "600"}
        return False, {}

    # ---- verbs
    def do_OPTIONS(self):
        ok, cors = self._origin_check()
        if not ok or not self.path.startswith("/api/"): return self._json(403, {"error": "forbidden"})
        self._headers(204, "text/plain", 0, cors)

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        path = urlsplit(self.path).path
        if path == "/api/recommendations":
            ok, cors = self._origin_check()
            if not ok: return self._json(403, {"error": "forbidden"})
            params = parse_qs(urlsplit(self.path).query)
            product_id = (params.get("product_id") or [""])[0]
            limit = (params.get("limit") or ["4"])[0]
            if not product_id:
                return self._json(400, {"error": "product_id is required"}, cors)
            try:
                from recommender import recommend
                cat = catalog.load()
                results = recommend(cat.products, product_id, limit)
            except ImportError:
                return self._json(503, {"error": "Recommendation dependencies are missing. Run: py -3 -m pip install -r requirements.txt"}, cors)
            except Exception:
                traceback.print_exc()
                return self._json(500, {"error": "Recommendation service could not calculate results."}, cors)
            return self._json(200, {"algorithm": "TF-IDF + cosine similarity (scikit-learn)", "recommendations": results}, cors)
        if path == "/api/assistant/health":
            ok, cors = self._origin_check()
            if not ok: return self._json(403, {"error": "forbidden"})
            cat = catalog.load()
            return self._json(200, {"ok": True, "version": VERSION, "engine": llm.provider(), "cloud": llm.stats(), "products": len(cat.products),
                                    "assistant": brain.stats()}, cors)
        f = static_path(path)
        if not f: return self._json(404, {"error": "not found"})
        data = f.read_bytes()
        self._headers(200, TYPES[f.suffix.lower()], len(data), {"Cache-Control": "no-cache"})
        if not head: self.wfile.write(data)

    def do_POST(self):
        path = urlsplit(self.path).path
        if path != "/api/assistant/chat": return self._json(404, {"error": "not found"})
        ok, cors = self._origin_check()
        if not ok: return self._json(403, {"error": "This website is not allowed to use the assistant."})
        if "application/json" not in (self.headers.get("Content-Type") or ""): return self._json(415, {"error": "Send JSON."}, cors)
        try: length = int(self.headers.get("Content-Length") or 0)
        except ValueError: length = -1
        if length < 0 or length > MAX_BODY: return self._json(413, {"error": "Message too large."}, {**cors, "Connection": "close"})
        try: body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError): return self._json(400, {"error": "Bad request."}, cors)
        if not isinstance(body, dict): return self._json(400, {"error": "Bad request."}, cors)
        text = re.sub(r"\s+", " ", str(body.get("text") or "")).strip()
        if not text: return self._json(400, {"error": "Please type a message."}, cors)
        if len(text) > MAX_TEXT: return self._json(400, {"error": f"Please keep messages under {MAX_TEXT} characters."}, cors)
        sid = body.get("sid") if isinstance(body.get("sid"), str) and SID_RX.fullmatch(body["sid"]) else secrets.token_hex(12)
        if not rate_ok("ip", self.client_address[0]) or not rate_ok("sid", sid):
            return self._json(429, {"error": "You're sending messages very quickly. Give me a second to catch up."}, {**cors, "Retry-After": "5"})
        try:
            out = brain.respond(text, sid, body.get("state"))
        except Exception:
            traceback.print_exc()
            return self._json(500, {"error": "Something went wrong on the server. Please try again."}, cors)
        self._json(200, {"sid": sid, **out}, cors)


def make_server(host=None, port=None):
    mimetypes.init()
    srv = ThreadingHTTPServer((host or os.getenv("ASSISTANT_HOST", "127.0.0.1"), int(port if port is not None else os.getenv("ASSISTANT_PORT", "5500"))), Handler)
    srv.daemon_threads = True
    return srv


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else None
    srv = make_server(port=port)
    cat = catalog.load()
    h, p = srv.server_address[:2]
    print(f"[MyStore] website + assistant on http://{'localhost' if h in ('127.0.0.1', '0.0.0.0') else h}:{p}  products={len(cat.products)}  engine={llm.provider()}")
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()


if __name__ == "__main__":
    main()
