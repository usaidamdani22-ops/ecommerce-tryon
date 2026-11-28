"""The store's real catalogue, read straight from js/config.js and js/synonyms.js (the files the shop owner edits).

Nothing here is invented: products, prices, categories, store details and the search vocabulary all come from those files,
and the search rules are the same as js/store-core.js (tests/test_parity.py checks the two agree).
The files are re-read automatically when they change, so the assistant never talks about a product the shop no longer has.
"""
import pathlib, re, threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG_JS, SYNONYMS_JS = ROOT / "js" / "config.js", ROOT / "js" / "synonyms.js"


# ------------------------------------------------------------------ a small, safe parser for JavaScript literals
class JSParseError(ValueError):
    pass


_TOKEN = re.compile(r"""\s+|//[^\n]*|/\*.*?\*/|(?P<str>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')|(?P<num>-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|(?P<id>[A-Za-z_$][\w$]*)|(?P<p>[{}\[\]:,])""", re.S)
_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _unquote(s):
    body, out, i = s[1:-1], [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            if n == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2:i + 6]): out.append(chr(int(body[i + 2:i + 6], 16))); i += 6; continue
            out.append(_ESC.get(n, n)); i += 2; continue
        out.append(c); i += 1
    return "".join(out)


def parse_literal(src, pos=0):
    """Parse one JS object/array/string/number/boolean literal starting at `pos`. Returns (value, end). Never executes anything."""
    i = [pos]

    def nxt():
        while True:
            m = _TOKEN.match(src, i[0])
            if not m: raise JSParseError(f"unexpected character at {i[0]}" if i[0] < len(src) else "unexpected end of literal")
            i[0] = m.end()
            if m.lastgroup: return m.lastgroup, m.group(m.lastgroup)

    def peek():
        save = i[0]
        try: return nxt()
        except JSParseError: return None, None
        finally: i[0] = save

    def value(depth=0):
        if depth > 20: raise JSParseError("literal nested too deeply")
        kind, v = nxt()
        if kind == "str": return _unquote(v)
        if kind == "num": return float(v) if any(c in v for c in ".eE") else int(v)
        if kind == "id":
            if v in ("true", "false"): return v == "true"
            if v in ("null", "undefined"): return None
            raise JSParseError(f"identifiers are not allowed in data ({v})")
        if v == "[":
            out = []
            while peek() != ("p", "]"):
                out.append(value(depth + 1))
                if peek() == ("p", ","): nxt()
                elif peek() != ("p", "]"): raise JSParseError("expected , or ] in array")
            nxt(); return out
        if v == "{":
            out = {}
            while peek() != ("p", "}"):
                kk, key = nxt()
                if kk == "str": key = _unquote(key)
                elif kk not in ("id", "num"): raise JSParseError("bad object key")
                if nxt() != ("p", ":"): raise JSParseError("expected : after key")
                out[str(key)] = value(depth + 1)
                if peek() == ("p", ","): nxt()
                elif peek() != ("p", "}"): raise JSParseError("expected , or } in object")
            nxt(); return out
        raise JSParseError(f"unexpected token {v!r}")

    return value(), i[0]


def read_const(src, name):
    m = re.search(rf"\b(?:const|let|var)\s+{re.escape(name)}\s*=\s*", src)
    if not m: return None
    return parse_literal(src, m.end())[0]


# ------------------------------------------------------------------ search rules (mirror of js/store-core.js)
def stem(w):
    if len(w) > 4 and re.search(r"(ches|shes|sses|xes)$", w): return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"): return w[:-1]
    return w


def tokens(text):
    t = re.sub(r"['’]s\b", "", str(text or "").lower())
    return [stem(w) for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", t)]


class Catalog:
    def __init__(self, config_src, synonyms_src=""):
        products = read_const(config_src, "PRODUCTS") or []
        if not isinstance(products, list): raise JSParseError("PRODUCTS must be a list")
        self.products, seen = [], set()
        for p in products:
            if not isinstance(p, dict) or p.get("id") is None or not p.get("name") or not isinstance(p.get("price"), (int, float)): continue
            if str(p["id"]) in seen: continue
            seen.add(str(p["id"]))
            self.products.append({"id": p["id"], "name": str(p["name"]), "cat": str(p.get("cat") or "Other"), "price": p["price"],
                                  "old": p["old"] if isinstance(p.get("old"), (int, float)) else None, "img": str(p.get("img") or ""),
                                  "tryon": bool(p.get("tryon")), "gender": str(p.get("gender") or ""), "desc": str(p.get("desc") or ""), "tags": str(p.get("tags") or "")})
        self.currency = read_const(config_src, "CURRENCY") or "Rs. "
        self.store = read_const(config_src, "STORE") or {}
        self.whatsapp = str(read_const(config_src, "WHATSAPP") or "")
        self.assistant = read_const(config_src, "ASSISTANT") or {}
        syn = (read_const(synonyms_src, "SYNONYMS") or {}) if synonyms_src else {}
        self.stop = {stem(w) for w in ((read_const(synonyms_src, "SEARCH_STOPWORDS") or []) if synonyms_src else [])}
        self.canon = {}
        for key, alts in syn.items():
            for k in tokens(key):
                self.canon.setdefault(k, set()).add(k)
                for alt in alts or []:
                    for a in tokens(alt): self.canon.setdefault(a, set()).add(k)
        self.categories = list(dict.fromkeys(p["cat"] for p in self.products))
        self._ptoks = {p["id"]: set(tokens(f"{p['name']} {p['cat']}")) for p in self.products}
        self.vocab = set().union(*self._ptoks.values()) if self.products else set()
        self.vocab |= set(self.canon)

    # ---- lookups
    def get(self, pid):
        return next((p for p in self.products if str(p["id"]) == str(pid)), None)

    def fmt(self, n):
        n = float(n or 0)
        return f"{self.currency}{n:,.0f}" if n == int(n) else f"{self.currency}{n:,.2f}"

    def discount(self, p):
        return round((1 - p["price"] / p["old"]) * 100) if p.get("old") and p["old"] > p["price"] else 0

    def category_of(self, word):
        """'gadgets' -> 'Electronics' (via synonyms), 'fashion' -> 'Fashion'."""
        for t in tokens(word):
            for c in self.categories:
                ct = set(tokens(c))
                if t in ct or ct & self.canon.get(t, set()): return c
        return ""

    def query_tokens(self, text):
        return [t for t in tokens(text) if len(t) > 1 and t not in self.stop]

    def hits(self, t, toks):
        return t in toks or bool(self.canon.get(t, set()) & toks)

    def known(self, t):
        return any(self.hits(t, toks) for toks in self._ptoks.values())

    def matches(self, p, text):
        """Exactly js/store-core.js matches(): a word in the name starts with the typed text, or every search word matches the product."""
        term = str(text or "").lower().strip()
        if not term or re.search(r"(?:^|[^a-z0-9])" + re.escape(term), p["name"].lower()): return True
        q = self.query_tokens(term)
        return not q or all(self.hits(t, self._ptoks[p["id"]]) for t in q)

    def filter(self, term="", cat="", min_price=0, max_price=0, sort=""):
        out = [p for p in self.products if (not cat or cat == "All" or p["cat"] == cat) and (not min_price or p["price"] >= min_price)
               and (not max_price or p["price"] <= max_price) and self.matches(p, term)]
        if sort in ("asc", "desc"): out.sort(key=lambda p: p["price"], reverse=(sort == "desc"))
        return out

    def canonical(self, w):
        """The word as the catalogue spells it ("her" -> "women", "tee" -> "t-shirt"), so the shop's search box shows something sensible."""
        if any(w in t for t in self._ptoks.values()): return w
        c = self.canon.get(w, set())
        return next(iter(c)) if len(c) == 1 else w

    def score(self, p, words):
        toks = self._ptoks[p["id"]]
        return sum(self.hits(w, toks) for w in words)


_LOCK = threading.Lock()
_CACHE = {"key": None, "cat": None}


def load(config_path=None, synonyms_path=None):
    """The current catalogue; re-parsed only when js/config.js or js/synonyms.js changed on disk."""
    cp, sp = pathlib.Path(config_path or CONFIG_JS), pathlib.Path(synonyms_path or SYNONYMS_JS)
    key = (str(cp), cp.stat().st_mtime_ns, str(sp), sp.stat().st_mtime_ns if sp.exists() else 0)
    with _LOCK:
        if _CACHE["key"] != key:
            _CACHE["cat"] = Catalog(cp.read_text(encoding="utf-8"), sp.read_text(encoding="utf-8") if sp.exists() else "")
            _CACHE["key"] = key
        return _CACHE["cat"]
