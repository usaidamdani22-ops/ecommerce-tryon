"""Cloud language model access for the MyStore assistant (ported from Project_ULTRA's llm.py).

Cloud is an accelerator, not a dependency: with no API key the assistant runs fully on its own rules.
Providers are tried free-first (Gemini -> OpenRouter -> Anthropic) with a short circuit breaker after failures.
The model never decides catalogue, price or cart facts: brain.py only lets it (1) pick an intent from a fixed list when the
rules did not understand a message, and (2) rephrase an already-verified answer, behind a grounding check.
"""
import json, os, time, urllib.request, urllib.error

_CIRCUIT_UNTIL = 0.0
_LAST_WARN = 0.0
_STATS = {"calls": 0, "ok": 0, "fail": 0, "ms_total": 0.0, "last_error": "", "last_provider": "", "by_provider": {}}


def providers():
    """Configured providers, free-first."""
    out = []
    if os.getenv("GEMINI_API_KEY"): out.append("gemini")
    if os.getenv("OPENROUTER_API_KEY"): out.append("openrouter")
    if os.getenv("ANTHROPIC_API_KEY"): out.append("anthropic")
    return out


def provider():
    p = providers()
    return p[0] if p else "offline-rules"


def stats():
    n = max(_STATS["ok"], 1)
    return {"providers": providers() or ["offline-rules"], "calls": _STATS["calls"], "ok": _STATS["ok"], "fail": _STATS["fail"], "avg_ms": round(_STATS["ms_total"] / n),
            "last_error": _STATS["last_error"], "last_provider": _STATS["last_provider"], "by_provider": dict(_STATS["by_provider"]),
            "circuit_open": time.time() < _CIRCUIT_UNTIL}


def _post(url, headers, payload, timeout=10):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _text_from_gemini(data):
    return "".join(p.get("text", "") for p in data.get("candidates", [{}])[0].get("content", {}).get("parts", [])).strip()


def _gemini(system, history, user, model, thinking="minimal", timeout=10, max_tokens=500, json_mode=False, temperature=None):
    contents = []
    # The cloud passes do not need a long transcript. Keeping it compact is a major latency win.
    for m in history[-8:]:
        role = "model" if m.get("role") == "assistant" else "user"
        content = m.get("content", "")
        if isinstance(content, str) and content.strip():
            contents.append({"role": role, "parts": [{"text": content[-1200:]}]})
    contents.append({"role": "user", "parts": [{"text": user}]})
    generation = {"maxOutputTokens": max_tokens}
    if json_mode: generation["responseMimeType"] = "application/json"
    if temperature is not None: generation["temperature"] = temperature
    # Gemini 3.x uses thinkingLevel. Minimal/low is intentional: these are classification/phrasing passes, not research.
    if model.startswith("gemini-3"):
        generation["thinkingConfig"] = {"thinkingLevel": thinking}
    elif model.startswith("gemini-2.5"):
        generation["thinkingConfig"] = {"thinkingBudget": 0 if thinking == "minimal" else 512}
    payload = {"system_instruction": {"parts": [{"text": system}]}, "contents": contents, "generationConfig": generation}
    data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                 {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}, payload, timeout)
    return _text_from_gemini(data)


def _openrouter(system, history, user, model, temperature=0.2, timeout=10, max_tokens=500):
    msgs = [{"role": "system", "content": system}]
    for m in history[-8:]:
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
            msgs.append({"role": m["role"], "content": m["content"][-1200:]})
    msgs.append({"role": "user", "content": user})
    data = _post("https://openrouter.ai/api/v1/chat/completions",
                 {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json", "HTTP-Referer": "http://localhost", "X-Title": "MyStore Assistant"},
                 {"model": model, "messages": msgs, "temperature": temperature, "max_tokens": max_tokens}, timeout)
    return data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()


def _anthropic(system, history, user, model, temperature=0.3, timeout=10, max_tokens=500):
    """Claude over plain HTTPS. Anthropic requires alternating roles starting with 'user', so consecutive same-role turns are merged."""
    msgs = []
    for m in history[-8:]:
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip():
            if msgs and msgs[-1]["role"] == m["role"]: msgs[-1]["content"] += "\n" + m["content"][-1200:]
            else: msgs.append({"role": m["role"], "content": m["content"][-1200:]})
    while msgs and msgs[0]["role"] != "user": msgs.pop(0)
    if msgs and msgs[-1]["role"] == "user": msgs[-1]["content"] += "\n\n" + user
    else: msgs.append({"role": "user", "content": user})
    data = _post("https://api.anthropic.com/v1/messages",
                 {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                 {"model": model, "max_tokens": max_tokens, "temperature": temperature, "system": system, "messages": msgs}, timeout)
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


def _transient(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 429, 500, 502, 503, 504)
    return isinstance(exc, (TimeoutError, urllib.error.URLError, ConnectionError))


def _warn_once(exc):
    global _LAST_WARN
    now = time.time()
    if now - _LAST_WARN > 30:
        print(f"[cloud] temporarily unavailable; using local brain ({type(exc).__name__}: {exc})")
        _LAST_WARN = now


def _record(provider_name, started, error=None):
    _STATS["calls"] += 1
    if error is None:
        _STATS["ok"] += 1; _STATS["ms_total"] += (time.perf_counter() - started) * 1000
        _STATS["last_provider"] = provider_name
        _STATS["by_provider"][provider_name] = _STATS["by_provider"].get(provider_name, 0) + 1
    else:
        _STATS["fail"] += 1; _STATS["last_error"] = f"{provider_name}: {type(error).__name__}: {error}"[:200]


def _call(system, history, user, temperature=0.2, purpose="chat"):
    """Synchronous. Returns (text|None, provider-name)."""
    global _CIRCUIT_UNTIL
    if time.time() < _CIRCUIT_UNTIL: return None, "offline-rules"
    order = providers()
    if not order: return None, "offline-rules"
    if purpose == "semantic":
        timeout, max_tokens, thinking = float(os.getenv("CLOUD_TIMEOUT", "8")), 420, os.getenv("GEMINI_SEMANTIC_THINKING", "minimal")
        gem_models = [os.getenv("GEMINI_SEMANTIC_MODEL", "gemini-3.1-flash-lite"), os.getenv("GEMINI_MODEL", "gemini-3.7-flash")]
    elif purpose == "compose":
        timeout, max_tokens, thinking = float(os.getenv("CLOUD_COMPOSE_TIMEOUT", "6")), 260, os.getenv("GEMINI_NATURAL_THINKING", "low")
        gem_models = [os.getenv("GEMINI_NATURAL_MODEL", os.getenv("GEMINI_MODEL", "gemini-3.7-flash")), os.getenv("GEMINI_SEMANTIC_MODEL", "gemini-3.1-flash-lite")]
    else:
        timeout, max_tokens, thinking = float(os.getenv("CLOUD_TIMEOUT", "8")), 420, os.getenv("GEMINI_NATURAL_THINKING", "low")
        gem_models = [os.getenv("GEMINI_NATURAL_MODEL", os.getenv("GEMINI_MODEL", "gemini-3.7-flash"))]
    last = None
    for name in order:
        started = time.perf_counter()
        try:
            if name == "gemini":
                for model in dict.fromkeys(gem_models):
                    try:
                        out = _gemini(system, history, user, model, thinking=thinking, timeout=timeout, max_tokens=max_tokens, json_mode=(purpose == "semantic"),
                                      temperature=(0.55 if purpose == "compose" else None))
                        _record("gemini", started); return out, "gemini"
                    except Exception as e:
                        last = e
                        if not _transient(e): break          # a bad model name / key will not fix itself on a retry
                raise last
            if name == "openrouter":
                out = _openrouter(system, history, user, os.getenv("OPENROUTER_MODEL", "openrouter/free"), temperature, timeout=min(timeout, 8), max_tokens=max_tokens)
                _record("openrouter", started); return out, "openrouter"
            if name == "anthropic":
                out = _anthropic(system, history, user, os.getenv("CLAUDE_MODEL", "claude-haiku-4-5-20251001"), temperature, timeout=min(timeout, 10), max_tokens=max_tokens)
                _record("anthropic", started); return out, "anthropic"
        except Exception as e:
            last = e; _record(name, started, e)              # cross-provider fallback is immediate; never sit through repeated 503 waits
    _CIRCUIT_UNTIL = time.time() + float(os.getenv("CLOUD_COOLDOWN", "20"))
    _warn_once(last)
    return None, "offline-rules"


def _json(raw):
    if not raw: return None
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"): raw = raw[4:]
    try: return json.loads(raw)
    except Exception:
        a = raw.find("{"); b = raw.rfind("}")
        if a >= 0 and b > a:
            try: return json.loads(raw[a:b + 1])
            except Exception: return None
    return None


def understand(system, history, user, context):
    """Structured interpretation as JSON (synchronous; the HTTP server already runs each request in its own thread)."""
    prompt = ("Interpret the customer's latest message using the supplied context. Return ONLY valid JSON as described in the instructions.\n"
              f"CONTEXT:\n{context}\nCUSTOMER:\n{user}")
    raw, p = _call(system, history, prompt, 0.1, "semantic")
    data = _json(raw)
    if not isinstance(data, dict): data = {}
    data["_provider"] = p
    return data


def compose(system, history, prompt):
    """Phrase an already-verified result. Returns (text|None, provider). The caller gates the text before showing it."""
    raw, p = _call(system, history, prompt, 0.55, "compose")
    return (raw.strip() if raw else None), p
