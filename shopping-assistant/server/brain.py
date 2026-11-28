"""The assistant's planner: turns what the customer said into (a) a verified reply and (b) typed store actions.

Ported from Project_ULTRA's brain.py/dialogue.py and re-targeted at MyStore's real catalogue and features.
Rules that keep it honest:
  * Facts (products, prices, discounts, store details) come only from js/config.js via catalog.py.
  * Actions are requests from a fixed list (see ACTIONS). The browser validates and runs them against the real shop,
    and the success/failure message the customer sees is written from the actual result — this module never says
    "added" or "ordered" on its own.
  * Clearing the cart and sending an order always need the customer's click to confirm (the browser enforces it too).
  * A cloud model (optional) may only choose an intent from a fixed list, or rephrase a verified answer behind grounded().
"""
import difflib, json, os, re, threading, time

import catalog as catalog_mod
import llm
import nlu

ACTIONS = {"browse", "show_product", "add_to_cart", "set_quantity", "remove_from_cart", "clear_cart", "view_cart", "close_cart",
           "save_item", "unsave_item", "view_saved", "try_on", "checkout", "navigate"}
CONFIRM = {"clear_cart", "checkout"}
MAX_QTY = 99
SESSION_TTL, MAX_SESSIONS = 6 * 3600, 500
_SESSIONS, _SLOCK = {}, threading.Lock()
_STATS = {"turns": 0, "composed": 0, "rejected": 0, "semantic": 0, "last_reject": ""}


# --------------------------------------------------------------------------------------------- sessions
def session(sid):
    now = time.time()
    with _SLOCK:
        for k in [k for k, v in _SESSIONS.items() if now - v["t"] > SESSION_TTL]: del _SESSIONS[k]
        if sid not in _SESSIONS and len(_SESSIONS) >= MAX_SESSIONS: del _SESSIONS[min(_SESSIONS, key=lambda k: _SESSIONS[k]["t"])]
        s = _SESSIONS.setdefault(sid, {"shown": [], "focus": None, "pending": None, "query": None, "history": [], "lock": threading.Lock()})
        s["t"] = now
        return s


def clean_state(raw, cat):
    """The browser's view of the cart/wishlist/page. Untrusted: unknown products and bad numbers are dropped."""
    raw = raw if isinstance(raw, dict) else {}
    cart = {}
    if isinstance(raw.get("cart"), dict):
        for k, v in list(raw["cart"].items())[:200]:
            p = cat.get(k)
            if p and isinstance(v, (int, float)) and 0 < v <= MAX_QTY: cart[p["id"]] = int(v)
    saved = [cat.get(i)["id"] for i in (raw.get("saved") if isinstance(raw.get("saved"), list) else [])[:200] if cat.get(i)]
    page = raw.get("page") if raw.get("page") in ("shop", "about", "contact") else "shop"
    return {"cart": cart, "saved": list(dict.fromkeys(saved)), "page": page, "tryon": raw.get("tryon") if raw.get("tryon") in ("ready", "offline", "unknown") else "unknown"}


# --------------------------------------------------------------------------------------------- reply helpers
def Res(kind, reply="", products=(), actions=(), suggestions=(), card=None, facts=None):
    return {"kind": kind, "reply": reply, "products": list(products), "actions": list(actions), "suggestions": list(suggestions), "card": card, "facts": facts or {}}


def act(tool, **args):
    return {"tool": tool, "args": args, **({"confirm": True} if tool in CONFIRM else {})}


def names(ps):
    ps = [p["name"] for p in ps]
    return ps[0] if len(ps) == 1 else ", ".join(ps[:-1]) + " and " + ps[-1] if ps else ""


def price_phrase(cat, lo, hi):
    if lo and hi: return f" between {cat.fmt(lo)} and {cat.fmt(hi)}"
    if hi: return f" up to {cat.fmt(hi)}"
    if lo: return f" from {cat.fmt(lo)}"
    return ""


def describe(cat, p, state=None):
    bits = [f"{p['name']} ({p['cat']}) costs {cat.fmt(p['price'])}"]
    if cat.discount(p): bits[0] += f", down from {cat.fmt(p['old'])} ({cat.discount(p)}% off)"
    bits[0] += "."
    if p["desc"]: bits.append(p["desc"])
    bits.append("Virtual try-on is available for it." if p["tryon"] else "")
    if state and state["cart"].get(p["id"]): bits.append(f"You have {state['cart'][p['id']]} in your cart.")
    if state and p["id"] in state["saved"]: bits.append("It's in your saved items.")
    bits.append("Payment is cash on delivery.")
    return " ".join(b for b in bits if b)


def STARTERS(cat):
    s = ["What's on sale?", f"Show {cat.categories[0].lower()}" if cat.categories else "Show all products", "What's in my cart?", "How do I pay?"]
    return s


def facts_of(cat, ps):
    return [{"name": p["name"], "category": p["cat"], "price": cat.fmt(p["price"]), "was": cat.fmt(p["old"]) if p.get("old") else None,
             "discount_percent": cat.discount(p), "try_on": p["tryon"]} for p in ps]


# --------------------------------------------------------------------------------------------- handlers
def h_search(cat, s, nu, state, mode="search"):
    lo, hi, srt, category, words = nu["min"], nu["max"], nu["sort"], nu["category"], list(nu["words"])
    shown = [cat.get(i) for i in s["shown"] if cat.get(i)]
    q = s.get("query") or {}
    if mode == "recommend": words = [w for w in words if not ({w} | cat.canon.get(w, set())) & {"men", "women"}]
    modifier = nu["min"] or nu["max"] or nu["sort"] or re.search(r"\b(?:cheaper|less expensive|lower price|pricier|more expensive|premium)\b", nu["clean"])
    refinement = mode == "search" and not category and not words and q and modifier and len(nu["clean"].split()) <= 8
    if refinement:                                                         # "under 3000" / "cheaper ones" / "sorted high to low" after a search
        category, words = q.get("cat", ""), q.get("words", [])
        lo, hi = lo or (q.get("min", 0) if not hi else 0), hi or (q.get("max", 0) if not lo else 0)
        srt = srt or q.get("sort", "")
    cheaper = bool(re.search(r"\bcheaper\b|\bless expensive\b|\blower price\b", nu["clean"]) and shown and not nu["max"])
    if cheaper:
        hi = min(p["price"] for p in shown) - 1
        if lo and lo > hi: lo = 0
    if re.search(r"\b(?:pricier|more expensive|premium)\b", nu["clean"]) and shown and not nu["min"]:
        lo = max(p["price"] for p in shown) + 1
        if hi and hi < lo: hi = 0
    words = list(dict.fromkeys(cat.canonical(w) for w in words))
    term = " ".join(words)
    items = cat.filter(term, category, lo, hi, srt if srt in ("asc", "desc") else "")
    partial = False
    if not items and len(words) > 1:                                       # nothing has every word: show what matches some of them
        items = [p for p in cat.filter("", category, lo, hi, srt if srt in ("asc", "desc") else "") if cat.score(p, words)]
        items.sort(key=lambda p: -cat.score(p, words)); partial = bool(items)
    if mode == "recommend":
        items = sorted(items, key=lambda p: (-cat.discount(p), p["price"]))
    label = (category.lower() if category else "") or (f"“{term}”" if term else "")
    pphrase = price_phrase(cat, lo, hi)
    ignored = [w for w in nu["unknown"] if len(w) > 2][:3]
    note = f" I couldn't find anything for “{', '.join(ignored)}” in this store, so I left that out." if ignored and (items or words or category) else ""
    filters = {"cat": category or "All", "term": term if not partial else "", "min": lo or 0, "max": hi or 0, "sort": srt if srt in ("asc", "desc") else ""}
    s["query"] = {"cat": category, "words": words, "min": lo, "max": hi, "sort": filters["sort"]}
    if not items:
        if ignored and not (words or category or lo or hi):
            return Res("no_match", f"Sorry, this store doesn't sell anything matching “{' '.join(ignored)}”. We have {', '.join(c.lower() for c in cat.categories)}.",
                       suggestions=[f"Show {c.lower()}" for c in cat.categories[:3]] + ["What's on sale?"])
        if cheaper:
            low = min(shown, key=lambda p: p["price"])
            return Res("no_match", f"There's nothing cheaper{(' in ' + label) if label else ''}: the {low['name']} at {cat.fmt(low['price'])} is already the lowest price.",
                       products=[low["id"]], suggestions=["Show all products", "What's on sale?"], facts={"products": facts_of(cat, [low])})
        near = cat.filter(term, category, 0, 0, "asc")
        if near and (lo or hi):
            a, b = near[0], near[-1]
            why = f"The closest {'is' if len(near) == 1 else 'are'} below: prices there run from {cat.fmt(a['price'])} to {cat.fmt(b['price'])}." if len(near) > 1 else f"{a['name']} is {cat.fmt(a['price'])}."
            s["shown"] = [p["id"] for p in near[:8]]
            return Res("no_match", f"Nothing {('in ' + label + ' ') if label else ''}is{pphrase}. {why}{note}", products=s["shown"], suggestions=["Show all products", "What's on sale?"],
                       facts={"products": facts_of(cat, near[:8])})
        return Res("no_match", f"I couldn't find {label or 'anything'}{pphrase}.{note} Try another word, or ask me what's on sale.", suggestions=["Show all products"] + STARTERS(cat)[:2])
    s["shown"] = [p["id"] for p in items[:8]]
    if len(items) == 1: s["focus"] = items[0]["id"]
    n = len(items)
    what = f"{label}{pphrase}" if (label or pphrase) else "products"
    if mode == "recommend":
        disc = [p for p in items if cat.discount(p)]
        lead = ("There's no best-seller data in this store, so here are picks by current discount" if disc else "Here are some picks") + (f" ({what})" if what != "products" else "") + ":"
        if disc: lead += f" the {disc[0]['name']} is {cat.discount(disc[0])}% off at {cat.fmt(disc[0]['price'])}."
    elif partial:
        lead = f"Nothing matches all of “{term}”, but these match part of it:"
    else:
        order = " (cheapest first)" if filters["sort"] == "asc" else " (most expensive first)" if filters["sort"] == "desc" else ""
        lead = f"Here {'is' if n == 1 else 'are'} {n} {('match' if n == 1 else 'matches') if label else ('product' if n == 1 else 'products')}{(' for ' + what) if label or pphrase else ''}{order}."
        if n == 1: lead = f"I found the {items[0]['name']} for {cat.fmt(items[0]['price'])}{(' (' + str(cat.discount(items[0])) + '% off)') if cat.discount(items[0]) else ''}."
    sug = ["Cheapest first", "Add the first one to my cart", "Compare the first two"] if n > 1 else [f"Add the {items[0]['name']} to my cart", "Tell me more about it", "Save it to my wishlist"]
    return Res(mode, lead + note, products=s["shown"], actions=[act("browse", **filters)], suggestions=sug, facts={"products": facts_of(cat, items[:8]), "filters": filters})


def _which(cat, s, cands, verb, qty=None):
    s["shown"] = [p["id"] for p in cands[:8]]
    s["pending"] = {"intent": verb, "qty": qty}
    return Res("clarify", f"Which one do you mean: {names(cands[:4])}?", products=s["shown"], suggestions=[f"The {p['name']}" for p in cands[:3]])


def _refs(cat, s, nu, pool=None, kind="shown", multi=False):
    return nlu.resolve_refs(nu["clean"], s["shown"] if pool is None else pool, s["focus"], cat, kind, multi)


def h_add(cat, s, nu, state, override=None):
    refs, amb = (override, False) if override else _refs(cat, s, nu, multi=True)
    qty = nu["qty"] or 1
    if not refs:
        s["pending"] = {"intent": "add", "qty": nu["qty"]}
        if nu["unknown"] and not nu["words"]:
            return Res("clarify", f"I couldn't find “{' '.join(nu['unknown'][:3])}” in this store. Which product would you like to add?", products=[p["id"] for p in cat.products[:8]])
        return Res("clarify", "Which product would you like to add? Name it or pick one below.", products=(s["shown"] or [p["id"] for p in cat.products])[:8])
    if amb: return _which(cat, s, refs, "add", nu["qty"])
    if not 1 <= qty <= MAX_QTY: return Res("error", f"I can add between 1 and {MAX_QTY} of an item.")
    s["pending"] = None; s["focus"] = refs[-1]["id"]
    return Res("add_to_cart", "", actions=[act("add_to_cart", id=p["id"], qty=qty) for p in refs[:8]], suggestions=["Checkout", "What's in my cart?", "Show similar items"],
               facts={"products": facts_of(cat, refs)})


def h_set_qty(cat, s, nu, state):
    lines = list(state["cart"])
    if not lines: return Res("cart_empty", "Your cart is empty, so there's nothing to change yet.", suggestions=STARTERS(cat)[:2])
    refs, amb = _refs(cat, s, nu, lines, "cart")
    if refs and not any(p["id"] in state["cart"] for p in refs):
        return Res("not_in_cart", f"The {names(refs[:3])} {'is' if len(refs) == 1 else 'are'} not in your cart.", suggestions=["What's in my cart?"])
    refs = [p for p in refs if p["id"] in state["cart"]]
    if not refs and len(lines) == 1: refs = [cat.get(lines[0])]
    if amb or len(refs) > 1: return _which(cat, s, refs or [cat.get(i) for i in lines], "set_qty", nu["qty"])
    if not refs: return _which(cat, s, [cat.get(i) for i in lines], "set_qty", nu["qty"])
    if nu["qty"] is None: return Res("clarify", f"How many {refs[0]['name']} would you like?")
    if not 0 <= nu["qty"] <= MAX_QTY: return Res("error", f"The quantity has to be between 0 and {MAX_QTY}.")
    s["focus"] = refs[0]["id"]
    return Res("set_qty", "", actions=[act("set_quantity", id=refs[0]["id"], qty=nu["qty"])], suggestions=["What's in my cart?", "Checkout"])


def h_remove(cat, s, nu, state):
    lines = list(state["cart"])
    if not lines: return Res("cart_empty", "Your cart is already empty.")
    mentioned, amb = _refs(cat, s, nu, lines, "cart", multi=True)
    refs = [p for p in mentioned if p["id"] in state["cart"]]
    if mentioned and not refs:
        return Res("not_in_cart", f"The {names(mentioned[:3])} {'is' if len(mentioned) == 1 else 'are'} not in your cart.", suggestions=["What's in my cart?"])
    if not refs and len(lines) == 1 and re.search(r"\b(?:it|this|that|the item)\b", nu["clean"]): refs = [cat.get(lines[0])]
    if amb and len(refs) > 1: return _which(cat, s, refs, "remove")
    if not refs: return _which(cat, s, [cat.get(i) for i in lines], "remove")
    return Res("remove", "", actions=[act("remove_from_cart", id=p["id"]) for p in refs], suggestions=["What's in my cart?", "Checkout"])


def h_saved(cat, s, nu, state, kind):
    if kind == "view_wishlist": return Res(kind, "", actions=[act("view_saved")])
    if kind == "wishlist_remove":
        if not state["saved"]: return Res(kind, "Your wishlist is empty.")
        refs, amb = _refs(cat, s, nu, state["saved"], "cart")
        if not refs and len(state["saved"]) == 1: refs = [cat.get(state["saved"][0])]
        if amb or not refs: return _which(cat, s, refs or [cat.get(i) for i in state["saved"]], "unsave")
        return Res(kind, "", actions=[act("unsave_item", id=p["id"]) for p in refs])
    refs, amb = _refs(cat, s, nu, multi=True)
    if amb: return _which(cat, s, refs, "save")
    if not refs:
        s["pending"] = {"intent": "save"}
        return Res("clarify", "Which product should I save to your wishlist?", products=(s["shown"] or [p["id"] for p in cat.products])[:8])
    s["focus"] = refs[-1]["id"]; s["pending"] = None
    return Res(kind, "", actions=[act("save_item", id=p["id"]) for p in refs], suggestions=["Show my wishlist", "Add it to my cart"])


def h_details(cat, s, nu, state):
    refs, amb = _refs(cat, s, nu)
    if not refs and s["focus"] is not None and not nu["words"]: refs = [cat.get(s["focus"])]
    if amb: return _which(cat, s, refs, "details")
    if not refs:
        return Res("clarify", "Which product would you like to know about?", products=(s["shown"] or [p["id"] for p in cat.products])[:8])
    p = refs[0]; s["focus"] = p["id"]; s["shown"] = [p["id"]]
    sug = [f"Add the {p['name']} to my cart", "Show similar items", "Save it to my wishlist"] + (["Try it on"] if p["tryon"] else [])
    text = describe(cat, p, state) + ("" if p["desc"] else " The store doesn't list more specifications for it.")
    return Res("details", text, products=[p["id"]], actions=[act("show_product", id=p["id"])], suggestions=sug, facts={"products": facts_of(cat, [p])})


def h_compare(cat, s, nu, state):
    refs, _ = _refs(cat, s, nu, multi=True)
    if len(refs) < 2:
        pool = [cat.get(i) for i in s["shown"] if cat.get(i)]
        idx = [i for w, i in nlu.ORD.items() if re.search(rf"\b{w}\b", nu["clean"])]
        if pool and idx: refs = [pool[i] for i in dict.fromkeys(idx) if -len(pool) <= i < len(pool)]
        elif len(refs) == 1 and len(pool) >= 2: refs = [refs[0]] + [p for p in pool if p["id"] != refs[0]["id"]][:1]
        elif len(pool) >= 2 and not refs: refs = pool[:2]
    refs = list({p["id"]: p for p in refs}.values())[:4]
    if len(refs) < 2: return Res("clarify", "Which products should I compare? For example: “compare the smart watch and the earbuds”.", products=(s["shown"] or [p["id"] for p in cat.products])[:8])
    s["shown"] = [p["id"] for p in refs]
    cheap, dear = min(refs, key=lambda p: p["price"]), max(refs, key=lambda p: p["price"])
    rows = [{"label": "Price", "values": [cat.fmt(p["price"]) for p in refs], "best": refs.index(cheap) if cheap["price"] != dear["price"] else None},
            {"label": "Was", "values": [cat.fmt(p["old"]) if p.get("old") else "—" for p in refs], "best": None},
            {"label": "Discount", "values": [f"{cat.discount(p)}%" if cat.discount(p) else "—" for p in refs], "best": None},
            {"label": "Category", "values": [p["cat"] for p in refs], "best": None},
            {"label": "Try-on", "values": ["Yes" if p["tryon"] else "No" for p in refs], "best": None}]
    if cheap["price"] == dear["price"]: summary = "They cost the same."
    elif len(refs) == 2: summary = f"The {cheap['name']} is {cat.fmt(dear['price'] - cheap['price'])} cheaper than the {dear['name']}."
    else: summary = f"The {cheap['name']} is the lowest price at {cat.fmt(cheap['price'])}."
    if len({p["cat"] for p in refs}) > 1: summary += " They're different kinds of product, so it depends on what you need."
    return Res("compare", summary, products=[], card={"type": "compare", "ids": [p["id"] for p in refs], "rows": rows}, suggestions=[f"Add the {cheap['name']} to my cart", "Tell me more about the first one"],
               facts={"products": facts_of(cat, refs)})


def h_rank(cat, s, nu, state):
    pool = [cat.get(i) for i in s["shown"] if cat.get(i)] or list(cat.products)
    t = nu["clean"]
    if re.search(r"discount|value", t):
        disc = [p for p in pool if cat.discount(p)]
        if not disc: return Res("info", "None of those are discounted right now.")
        p = max(disc, key=cat.discount); why = f"has the biggest discount: {cat.discount(p)}% off, {cat.fmt(p['price'])} instead of {cat.fmt(p['old'])}"
    elif re.search(r"expensive|priciest|pricier", t): p = max(pool, key=lambda x: x["price"]); why = f"is the most expensive at {cat.fmt(p['price'])}"
    else: p = min(pool, key=lambda x: x["price"]); why = f"is the cheapest at {cat.fmt(p['price'])}"
    s["focus"] = p["id"]
    scope = "Of these" if s["shown"] else "In the whole store"
    return Res("info", f"{scope}, the {p['name']} {why}.", products=[p["id"]], suggestions=[f"Add the {p['name']} to my cart", "Tell me more about it"], facts={"products": facts_of(cat, [p])})


def h_similar(cat, s, nu, state):
    refs, _ = _refs(cat, s, nu)
    base = refs[0] if refs else (cat.get(s["focus"]) if s["focus"] is not None else None)
    if not base: return Res("clarify", "Similar to which product? Pick one first and I'll find others like it.", products=[p["id"] for p in cat.products[:8]])
    same = [p for p in cat.products if p["cat"] == base["cat"] and p["id"] != base["id"]]
    others = sorted((p for p in cat.products if p["id"] != base["id"] and p not in same), key=lambda p: abs(p["price"] - base["price"]))
    items = same or others[:4]
    s["shown"] = [p["id"] for p in items[:8]]
    lead = f"Other {base['cat'].lower()} like the {base['name']}:" if same else f"There's nothing else in {base['cat']}, so here are products at a similar price to the {base['name']}:"
    return Res("similar", lead, products=s["shown"], suggestions=["Compare the first two", "Add the first one to my cart"], facts={"products": facts_of(cat, items)})


def h_tryon(cat, s, nu, state):
    capable = [p for p in cat.products if p["tryon"]]
    if not capable: return Res("try_on", "Virtual try-on isn't set up for any product in this store yet.")
    refs, amb = _refs(cat, s, nu)
    if not refs and s["focus"] is not None and not nu["words"]: refs = [cat.get(s["focus"])]
    if amb:
        cap = [p for p in refs if p["tryon"]]
        refs = cap if len(cap) == 1 else refs
        if len(refs) > 1: return _which(cat, s, refs, "try_on")
    if not refs:
        if len(capable) == 1: refs = capable
        else: return Res("clarify", f"Try-on works for: {names(capable)}. Which one would you like to try?", products=[p["id"] for p in capable])
    p = refs[0]
    if not p["tryon"]:
        return Res("try_on", f"Virtual try-on isn't available for the {p['name']}. It works for: {names(capable)}.", products=[x["id"] for x in capable], suggestions=[f"Try on the {capable[0]['name']}"])
    s["focus"] = p["id"]
    return Res("try_on", "", actions=[act("try_on", id=p["id"])])


def h_checkout(cat, s, nu, state):
    if not state["cart"]: return Res("cart_empty", "Your cart is empty. Add something first and then I can help you order.", suggestions=STARTERS(cat)[:2])
    return Res("checkout", "", actions=[act("checkout")])


def store_reply(cat, kind, state):
    st, wa, name = cat.store or {}, cat.whatsapp, cat.store.get("name", "the store") if isinstance(cat.store, dict) else "the store"
    phone, email, addr = st.get("phone", ""), st.get("email", ""), st.get("address", "")
    wa_txt = f"WhatsApp: +{wa}" if wa else ""
    contact = ", ".join(x for x in (f"phone {phone}" if phone else "", f"email {email}" if email else "", wa_txt) if x)
    if kind == "contact_info":
        return Res(kind, f"You can reach {name} by {contact}." + (f" Address: {addr}." if addr else "") + " The Contact page has a WhatsApp chat button too.",
                   suggestions=["Open the contact page", "How do I pay?"])
    if kind == "payment_info":
        return Res(kind, "Payment is cash on delivery: you pay when your order arrives. You place the order on WhatsApp from the cart, and I can prepare it for you.",
                   suggestions=["Checkout", "What's in my cart?"])
    if kind == "delivery_info":
        return Res(kind, f"We deliver to your door with quick dispatch on every order, and you pay on delivery. For delivery time to your city, ask the store ({contact}).")
    if kind == "returns_info":
        return Res(kind, f"The store hasn't published a return or refund policy on this website, so I can't promise one. Please ask the store directly ({contact}).",
                   suggestions=["Open the contact page"])
    if kind == "order_status":
        return Res(kind, f"Orders are placed and confirmed on WhatsApp, so I can't see or change order status from here. Message the store ({contact}) with your name and order details.")
    if kind == "account":
        return Res(kind, "This store doesn't have customer accounts, so there's nothing to sign in to. Your cart and wishlist are saved in this browser, and orders go through WhatsApp.",
                   suggestions=["What's in my cart?", "Show my wishlist"])
    return None


def chit(cat, kind, state):
    bot = (cat.assistant or {}).get("name") or "Sam"
    shop = (cat.store or {}).get("name") or "the store"
    if kind == "greet": return Res(kind, f"Hi! I'm {bot}, {shop}'s shopping assistant. I can find and compare products, filter the shop, manage your cart and wishlist, start try-on and help you order. What are you looking for?", suggestions=STARTERS(cat))
    if kind == "help":
        return Res(kind, "Here's what I can do on this site: search and filter products by category or price (“electronics under 4000”), sort them, show details and compare items, "
                   "add, change or remove cart items, save items to your wishlist, open virtual try-on for supported clothes, take you to any page, and prepare your WhatsApp order (cash on delivery).",
                   suggestions=STARTERS(cat))
    if kind == "identity": return Res(kind, f"I'm {bot}, an automated shopping assistant for {shop}. I work with the store's real products and your real cart.", suggestions=STARTERS(cat)[:2])
    if kind == "smalltalk": return Res(kind, "I'm doing well, thanks! What can I help you find today?", suggestions=STARTERS(cat))
    if kind == "thanks": return Res(kind, "You're welcome! Anything else I can help with?", suggestions=["What's in my cart?", "Checkout"])
    if kind == "bye": return Res(kind, "Thanks for visiting! Your cart is saved in this browser whenever you come back.")
    return None


# --------------------------------------------------------------------------------------------- cloud (optional)
SEMANTIC_SYSTEM = """You map a shopper's message to ONE store action. Reply with JSON only:
{"intent": one of [search, recommend, details, compare, similar, add_to_cart, set_qty, remove, clear_cart, view_cart, checkout, wishlist_add, wishlist_remove, view_wishlist,
try_on, navigate, contact_info, payment_info, delivery_info, returns_info, order_status, account, help, greet, thanks, unknown],
 "product_ids": [ids from the catalogue only], "qty": integer or null, "category": a catalogue category or "", "query": product words or "",
 "min_price": number or 0, "max_price": number or 0, "sort": "asc"|"desc"|"", "page": "shop"|"about"|"contact"|""}
Use only ids and categories that appear in the catalogue. If unsure, intent = "unknown". Never invent products."""
COMPOSE_SYSTEM = """You are {bot}, the friendly shopping assistant of an online store. Rephrase the VERIFIED REPLY for the customer in 1-3 short sentences.
Keep every fact, price and question exactly. Do not add products, prices, discounts, policies, links or promises. Do not say you added, removed, saved or ordered anything.
Match the customer's language (English or Roman Urdu). Plain text only."""
COMPOSE_KINDS = {"search", "recommend", "details", "compare", "similar", "info", "no_match", "greet", "help", "identity", "smalltalk", "thanks", "bye",
                 "contact_info", "payment_info", "delivery_info", "returns_info", "order_status", "account"}


def compose_enabled():
    return os.getenv("CLOUD_COMPOSE", "1").strip()[:1] != "0" and bool(llm.providers())


def _nums(s):
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s or "")}


def grounded(text, baseline, facts, user_text, cat, last_reply=""):
    """Gate for model-written prose (adapted from Project_ULTRA). Anything that could mislead the customer is rejected."""
    if not text or not text.strip(): return False, "empty"
    if len(text) > 600 or len(text.split()) > 100: return False, "too long"
    if re.search(r"https?://|www\.|\S+@\S+\.\w+", text) and not re.search(r"\S+@\S+\.\w+", baseline): return False, "link"
    if re.search(r"\bas an ai\b|\blanguage model\b", text, re.I): return False, "boilerplate"
    if "```" in text or re.search(r"^\s*(?:[-*•]|\d+[.)])\s", text, re.M): return False, "list/markdown"
    if re.search(r"\b(?:i(?:'ve| have)?|we(?:'ve| have)?)\s+(?:just\s+)?(?:added|removed|placed|ordered|cleared|saved|updated|changed)\b|\badded to (?:your )?cart\b|\border (?:is |has been )?(?:placed|confirmed)\b", text, re.I): return False, "claims an action"
    allowed = _nums(baseline) | _nums(json.dumps(facts, ensure_ascii=False)) | _nums(user_text)
    for v in _nums(text):
        if v >= 10 and not any(abs(v - a) < 0.51 for a in allowed): return False, f"number {v:g} not in the facts"
    pool, low = (baseline + " " + json.dumps(facts, ensure_ascii=False) + " " + user_text).lower(), text.lower()
    for p in cat.products:
        if p["name"].lower() in low and p["name"].lower() not in pool: return False, f"unmentioned product {p['name']}"
    if baseline.rstrip().endswith("?") and "?" not in text: return False, "dropped the question"
    if last_reply and difflib.SequenceMatcher(None, low, last_reply.lower()).ratio() > 0.92: return False, "repeats the last reply"
    return True, ""


def semantic(cat, s, text, state):
    """Ask the cloud model to classify a message the rules could not. Everything it returns is validated here."""
    ctx = {"catalogue": [{"id": p["id"], "name": p["name"], "category": p["cat"], "price": p["price"]} for p in cat.products[:200]],
           "categories": cat.categories, "last_shown_ids": s["shown"], "focus_id": s["focus"], "cart": state["cart"], "page": state["page"]}
    data = llm.understand(SEMANTIC_SYSTEM, s["history"][-6:], text, json.dumps(ctx, ensure_ascii=False))
    intent = data.get("intent") if data.get("intent") in nlu.PRI or data.get("intent") == "unknown" else "unknown"
    if intent == "unknown": return None
    _STATS["semantic"] += 1
    num = lambda v: float(v) if isinstance(v, (int, float)) and 0 <= v < 1e9 else 0.0
    ids = [cat.get(i)["id"] for i in (data.get("product_ids") or [])[:4] if isinstance(i, (int, str)) and cat.get(i)]
    q = str(data.get("query") or "")[:80]
    qty = data.get("qty") if isinstance(data.get("qty"), int) and 0 <= data["qty"] <= MAX_QTY else None
    return {"text": text, "clean": nlu.normalise(text, cat), "intent": intent, "confidence": 0.5, "scores": {}, "tone": "neutral",
            "category": data.get("category") if data.get("category") in cat.categories else "", "min": num(data.get("min_price")), "max": num(data.get("max_price")),
            "sort": data.get("sort") if data.get("sort") in ("asc", "desc") else "", "words": [w for w in cat.query_tokens(q) if cat.known(w)], "unknown": [],
            "qty": qty, "page": data.get("page") if data.get("page") in ("shop", "about", "contact") else "", "ids": ids, "engine": data.get("_provider")}


def compose(cat, s, text, res):
    bot = (cat.assistant or {}).get("name") or "Sam"
    prompt = f"CUSTOMER SAID: {text}\nVERIFIED REPLY: {res['reply']}\nFACTS: {json.dumps(res['facts'], ensure_ascii=False)}"
    out, used = llm.compose(COMPOSE_SYSTEM.format(bot=bot), s["history"][-6:], prompt)
    if not out: return None, used
    last = next((m["content"] for m in reversed(s["history"]) if m["role"] == "assistant"), "")
    ok, why = grounded(out.strip().strip('"'), res["reply"], res["facts"], text, cat, last)
    if not ok:
        _STATS["rejected"] += 1; _STATS["last_reject"] = why
        return None, used
    _STATS["composed"] += 1
    return out.strip().strip('"'), used


# --------------------------------------------------------------------------------------------- routing
def plan_one(cat, s, nu, state):
    kind = nu["intent"]
    ids = [cat.get(i) for i in nu.get("ids") or []]
    pend = s.get("pending")
    if kind == "cancel":
        s["pending"] = None
        return Res("cancel", "Okay, cancelled." if pend else "No problem. What would you like to do?", suggestions=STARTERS(cat)[:2])
    # an answer to "which one do you mean?" — "the watch", "the second one", "2nd"
    if pend and kind in ("search", "unknown", "details", "yes", "add_to_cart") and (nu["words"] or re.search(r"\b(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th|it|this|that)\b", nu["clean"])):
        refs, amb = _refs(cat, s, nu)
        if refs and not amb:
            s["pending"] = None
            want = pend.get("intent")
            if want == "add": return h_add(cat, s, {**nu, "qty": nu["qty"] or pend.get("qty")}, state, override=refs)
            if want == "set_qty": return h_set_qty(cat, s, {**nu, "qty": nu["qty"] if nu["qty"] is not None else pend.get("qty")}, state)
            if want == "remove": return Res("remove", "", actions=[act("remove_from_cart", id=p["id"]) for p in refs if p["id"] in state["cart"]]) if any(p["id"] in state["cart"] for p in refs) else Res("not_in_cart", f"The {names(refs)} is not in your cart.")
            if want == "save": return Res("wishlist_add", "", actions=[act("save_item", id=p["id"]) for p in refs])
            if want == "unsave": return Res("wishlist_remove", "", actions=[act("unsave_item", id=p["id"]) for p in refs])
            s["focus"] = refs[0]["id"]
            if want == "try_on": return h_tryon(cat, s, {**nu, "words": [], "clean": "it"}, state)
            if want == "details": return h_details(cat, s, {**nu, "words": [], "clean": "it"}, state)
    if kind not in ("unknown", "yes"): s["pending"] = None
    if ids and kind in ("add_to_cart",): return h_add(cat, s, nu, state, override=ids)
    if ids and kind in ("details", "compare", "try_on", "wishlist_add", "similar", "remove", "set_qty"): s["shown"], s["focus"] = [p["id"] for p in ids], ids[0]["id"]
    if kind == "add_to_cart": return h_add(cat, s, nu, state)
    if kind == "set_qty": return h_set_qty(cat, s, nu, state)
    if kind == "remove": return h_remove(cat, s, nu, state)
    if kind == "clear_cart":
        if not state["cart"]: return Res("cart_empty", "Your cart is already empty.")
        return Res("clear_cart", f"This will remove all {sum(state['cart'].values())} items from your cart. Please confirm.", actions=[act("clear_cart")])
    if kind == "view_cart": return Res("view_cart", "", actions=[act("view_cart")])
    if kind == "close_cart": return Res("close_cart", "", actions=[act("close_cart")])
    if kind in ("wishlist_add", "wishlist_remove", "view_wishlist"): return h_saved(cat, s, nu, state, kind)
    if kind == "checkout": return h_checkout(cat, s, nu, state)
    if kind == "try_on": return h_tryon(cat, s, nu, state)
    if kind == "compare": return h_compare(cat, s, nu, state)
    if kind == "info_rank": return h_rank(cat, s, nu, state)
    if kind == "details": return h_details(cat, s, nu, state)
    if kind == "similar": return h_similar(cat, s, nu, state)
    if kind == "recommend": return h_search(cat, s, nu, state, mode="recommend")
    if kind == "refine":
        if not s.get("query") and not s["shown"]: return Res("clarify", "Happy to adjust. What are you looking for first?", suggestions=STARTERS(cat)[:2])
        return h_search(cat, s, nu, state)
    if kind == "clear_filters":
        s["query"] = None; s["shown"] = [p["id"] for p in cat.products[:8]]
        return Res("browse", f"Showing all {len(cat.products)} products.", products=s["shown"], actions=[act("browse", cat="All", term="", min=0, max=0, sort="", saved=False)])
    if kind == "sort" and not (nu["category"] or nu["words"] or nu["min"] or nu["max"]):
        srt = nu["sort"] if nu["sort"] in ("asc", "desc") else ""
        if s.get("query"): return h_search(cat, s, {**nu, "sort": srt or "featured"}, state)
        label = "cheapest first" if srt == "asc" else "most expensive first" if srt == "desc" else "in the featured order"
        return Res("browse", f"Sorting the shop {label}.", actions=[act("browse", sort=srt)], suggestions=["Show electronics", "What's on sale?"])
    if kind == "navigate":
        page = nu["page"] or "shop"
        if page == state["page"]: return Res("navigate", f"You're already on the {page} page.")
        return Res("navigate", "", actions=[act("navigate", page=page)])
    r = store_reply(cat, kind, state) or chit(cat, kind, state)
    if r: return r
    if kind == "yes": return Res("yes", "Great — what would you like to do next?", suggestions=STARTERS(cat))
    if kind == "unknown" and s["shown"] and re.search(r"\b(?:first|second|third|fourth|fifth|last|1st|2nd|3rd|4th|5th)\b", nu["clean"]):
        return h_details(cat, s, nu, state)                        # "the second one" after a list = tell me about it
    if kind in ("search", "sort") or nu["words"] or nu["category"] or nu["min"] or nu["max"]: return h_search(cat, s, nu, state)
    if nu["unknown"]:
        return Res("no_match", f"Sorry, I couldn't find “{' '.join(nu['unknown'][:3])}” in this store. We sell {', '.join(c.lower() for c in cat.categories)}.",
                   suggestions=[f"Show {c.lower()}" for c in cat.categories[:3]] + ["Help"])
    return Res("unknown", "I'm not sure what you mean. I can search products, show details, compare items, manage your cart and wishlist, start try-on and prepare your order.",
               suggestions=STARTERS(cat))


def respond(text, sid, raw_state, cat=None):
    """One customer message -> {reply, products, actions, suggestions, card, kind, engine}. Never raises for bad input."""
    cat = cat or catalog_mod.load()
    s = session(sid)
    with s["lock"]:                                               # one turn at a time per customer, even with two tabs open
        state = clean_state(raw_state, cat)
        s["shown"] = [i for i in s["shown"] if cat.get(i)]           # the owner may have removed products since
        if s["focus"] is not None and not cat.get(s["focus"]): s["focus"] = None
        parts = nlu.split(nlu.normalise(text, cat))[:4]
        out = Res("empty"); engine = "rules"
        for part in parts:
            nu = nlu.understand(part, cat)
            if (nu["intent"] == "unknown" or (nu["intent"] == "search" and nu["unknown"] and not nu["words"] and not nu["category"])) and llm.providers():
                sem = semantic(cat, s, part, state)
                if sem: nu, engine = sem, sem.get("engine") or engine
            r = plan_one(cat, s, nu, state)
            out = r if out["kind"] == "empty" else {**out, "kind": out["kind"] + "+" + r["kind"], "reply": " ".join(x for x in (out["reply"], r["reply"]) if x),
                                                     "products": r["products"] or out["products"], "actions": out["actions"] + r["actions"],
                                                     "suggestions": r["suggestions"] or out["suggestions"], "card": r["card"] or out["card"], "facts": {**out["facts"], **r["facts"]}}
        if out["reply"] and "+" not in out["kind"] and out["kind"] in COMPOSE_KINDS and compose_enabled():
            nicer, used = compose(cat, s, text, out)
            if nicer: out["reply"], engine = nicer, used
        s["history"] = (s["history"] + [{"role": "user", "content": text[:400]}, {"role": "assistant", "content": out["reply"] or out["kind"]}])[-12:]
        _STATS["turns"] += 1
        out["products"] = [i for i in dict.fromkeys(out["products"]) if cat.get(i)][:8]
        out["suggestions"] = list(dict.fromkeys(out["suggestions"]))[:4]
        out.pop("facts", None)
        return {**out, "engine": engine}


def stats():
    return {**_STATS, "sessions": len(_SESSIONS), "compose": compose_enabled()}
