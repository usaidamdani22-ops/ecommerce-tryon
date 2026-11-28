"""Hermetic tests for the MyStore assistant (no network, no API keys).   py -3 -m unittest discover -s assistant/tests -v"""
import json, os, pathlib, sys, tempfile, threading, unittest, urllib.error, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
for k in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY"): os.environ[k] = ""   # beats assistant/.env (setdefault)
os.environ["ASSISTANT_QUIET"] = "1"

import brain, catalog, llm, nlu, server  # noqa: E402

CAT = catalog.load()
SID = iter(f"test-session-{i:06d}" for i in range(100000))


class Chat:
    """A customer: keeps the cart/wishlist the browser would hold and applies only the actions the browser would run."""
    def __init__(self):
        self.sid, self.cart, self.saved, self.page = next(SID), {}, [], "shop"

    def say(self, text):
        r = brain.respond(text, self.sid, {"cart": dict(self.cart), "saved": list(self.saved), "page": self.page}, CAT)
        for a in r["actions"]:
            t, g = a["tool"], a["args"]
            if t == "add_to_cart": self.cart[g["id"]] = self.cart.get(g["id"], 0) + g["qty"]
            elif t == "set_quantity": self.cart[g["id"]] = g["qty"]; self.cart = {k: v for k, v in self.cart.items() if v}
            elif t == "remove_from_cart": self.cart.pop(g["id"], None)
            elif t == "save_item" and g["id"] not in self.saved: self.saved.append(g["id"])
            elif t == "unsave_item" and g["id"] in self.saved: self.saved.remove(g["id"])
        return r

    @staticmethod
    def tools(r):
        return [a["tool"] for a in r["actions"]]


def pid(name):
    return next(p["id"] for p in CAT.products if p["name"] == name)


class TestCatalog(unittest.TestCase):
    def test_reads_the_real_config(self):
        names = [p["name"] for p in CAT.products]
        self.assertIn("Smart Watch", names)
        self.assertEqual(len(CAT.products), 8)
        self.assertEqual(CAT.categories, ["Electronics", "Fashion", "Accessories", "Home"])
        self.assertEqual(CAT.fmt(4999), "Rs. 4,999")
        self.assertTrue(CAT.get(3)["tryon"])
        self.assertEqual(CAT.whatsapp, "923001234567")

    def test_literal_parser(self):
        v, _ = catalog.parse_literal(r"""{a:1, "b":[1,2,], c:'x\'y', d:true, e:-1.5e2, f:null, /* c */ g:"A\n"} // tail""")
        self.assertEqual(v, {"a": 1, "b": [1, 2], "c": "x'y", "d": True, "e": -150.0, "f": None, "g": "A\n"})
        with self.assertRaises(catalog.JSParseError): catalog.parse_literal("{a: alert(1)}")
        with self.assertRaises(catalog.JSParseError): catalog.parse_literal("{a: 1")
        self.assertIsNone(catalog.read_const("const X = 1;", "PRODUCTS"))

    def test_bad_product_rows_are_skipped(self):
        c = catalog.Catalog('const PRODUCTS=[{id:1,name:"A",cat:"X",price:5},{id:1,name:"dup",cat:"X",price:1},{name:"no id",price:3},{id:2,name:"no price"}];')
        self.assertEqual([p["name"] for p in c.products], ["A"])

    def test_reload_when_config_changes(self):
        d = pathlib.Path(tempfile.mkdtemp())
        cfg, syn = d / "config.js", d / "synonyms.js"
        cfg.write_text('const PRODUCTS=[{id:1,name:"Lamp",cat:"Home",price:10}];', encoding="utf-8"); syn.write_text("", encoding="utf-8")
        self.assertEqual(catalog.load(cfg, syn).products[0]["name"], "Lamp")
        cfg.write_text('const PRODUCTS=[{id:1,name:"Desk Lamp",cat:"Home",price:12}];', encoding="utf-8")
        os.utime(cfg, ns=(os.stat(cfg).st_atime_ns, os.stat(cfg).st_mtime_ns + 10**9))
        self.assertEqual(catalog.load(cfg, syn).products[0]["name"], "Desk Lamp")

    def test_search_vocabulary(self):
        f = lambda q, **k: [p["name"] for p in CAT.filter(q, **k)]
        self.assertEqual(f("earphones"), ["Wireless Earbuds"])
        self.assertEqual(sorted(f("bag")), ["Laptop Backpack", "Women's Handbag"])
        self.assertEqual(f("shades"), ["Sunglasses"])
        self.assertEqual(f("wat"), ["Smart Watch", "Steel Water Bottle"])   # typing a word's start still works
        self.assertNotIn("Women's Handbag", f("men"))                  # old substring bug: "men" matched "Women's"
        self.assertNotIn("Steel Water Bottle", f("tee"))               # old substring bug: "tee" matched "Steel"
        self.assertEqual(f("", cat="Electronics", max_price=4000), ["Wireless Earbuds"])
        self.assertEqual([p["price"] for p in CAT.filter("", sort="asc")], sorted(p["price"] for p in CAT.products))


class TestNLU(unittest.TestCase):
    def test_prices(self):
        self.assertEqual(nlu.price_range("under 3000"), (0, 3000))
        self.assertEqual(nlu.price_range("between rs 1,000 and 4k"), (1000, 4000))
        self.assertEqual(nlu.price_range(nlu.normalise("5000 se kam")), (0, 5000))
        self.assertEqual(nlu.price_range("above 2500"), (2500, 0))

    def test_quantity_not_confused_with_price(self):
        self.assertEqual(nlu.qty_of("add 2 earbuds"), 2)
        self.assertEqual(nlu.qty_of("add three watches"), 3)
        self.assertIsNone(nlu.qty_of("watches under 5000"))
        self.assertIsNone(nlu.qty_of("add the first one under rs 3000"))

    def test_intents(self):
        cases = {"empty my cart": "clear_cart", "save it to my wishlist": "wishlist_add", "show my wishlist": "view_wishlist", "remove the watch from my wishlist": "wishlist_remove",
                 "checkout": "checkout", "how do i pay": "payment_info", "try it on": "try_on", "compare them": "compare", "go to the about page": "navigate",
                 "what's in my cart": "view_cart", "make it 3": "set_qty", "where is my order": "order_status", "sort by price high to low": "sort", "cheaper": "refine"}
        for text, want in cases.items():
            self.assertEqual(nlu.understand(text, CAT)["intent"], want, text)


class TestConversations(unittest.TestCase):
    def test_search_filter_and_sort_drive_the_shop(self):
        c = Chat()
        r = c.say("show me electronics under 4000")
        self.assertEqual(r["products"], [pid("Wireless Earbuds")])
        self.assertEqual(r["actions"], [{"tool": "browse", "args": {"cat": "Electronics", "term": "", "min": 0, "max": 4000.0, "sort": ""}}])
        r = c.say("5000 se kam electronics")
        self.assertEqual(len(r["products"]), 2)
        r = c.say("sort high to low")
        self.assertEqual(r["actions"][0]["args"]["sort"], "desc")

    def test_add_change_remove_by_name_ordinal_and_pronoun(self):
        c = Chat()
        c.say("show me fashion")
        r = c.say("add the second one")
        self.assertEqual(Chat.tools(r), ["add_to_cart"])
        self.assertEqual(r["reply"], "")                                   # the browser reports the real result, not the server
        c.say("add 2 earphones")
        self.assertEqual(c.cart[pid("Wireless Earbuds")], 2)
        c.say("make it 5")
        self.assertEqual(c.cart[pid("Wireless Earbuds")], 5)
        r = c.say("remove the smart watch")
        self.assertEqual(r["kind"], "not_in_cart"); self.assertEqual(r["actions"], [])   # never removes some other line
        c.say("remove the earbuds")
        self.assertNotIn(pid("Wireless Earbuds"), c.cart)

    def test_ambiguous_then_answer(self):
        c = Chat()
        r = c.say("add the bag")
        self.assertEqual(r["kind"], "clarify")
        self.assertEqual(sorted(r["products"]), sorted([pid("Women's Handbag"), pid("Laptop Backpack")]))
        r = c.say("the backpack")
        self.assertEqual(r["actions"], [{"tool": "add_to_cart", "args": {"id": pid("Laptop Backpack"), "qty": 1}}])

    def test_multiple_requests_in_one_message(self):
        c = Chat()
        r = c.say("add the watch and show me home products")
        self.assertEqual(Chat.tools(r), ["add_to_cart", "browse"])
        self.assertEqual(r["products"], [pid("Steel Water Bottle")])

    def test_compare_and_rank(self):
        c = Chat()
        r = c.say("compare the smart watch and the earbuds")
        self.assertEqual(r["card"]["type"], "compare")
        self.assertEqual(r["card"]["ids"], [pid("Smart Watch"), pid("Wireless Earbuds")])
        self.assertIn("Rs. 1,500 cheaper", r["reply"])
        r = c.say("which is cheapest")
        self.assertIn("Wireless Earbuds", r["reply"])

    def test_details_only_state_real_facts(self):
        r = Chat().say("tell me about the handbag")
        self.assertIn("Rs. 2,999", r["reply"]); self.assertIn("21% off", r["reply"])
        self.assertIn("doesn't list more specifications", r["reply"])
        self.assertEqual(r["actions"], [{"tool": "show_product", "args": {"id": pid("Women's Handbag")}}])

    def test_irreversible_actions_need_confirmation(self):
        c = Chat()
        self.assertEqual(c.say("empty my cart")["kind"], "cart_empty")
        self.assertEqual(c.say("checkout")["kind"], "cart_empty")
        c.say("add the sunglasses")
        r = c.say("clear my cart")
        self.assertEqual(r["actions"], [{"tool": "clear_cart", "args": {}, "confirm": True}])
        r = c.say("checkout")
        self.assertEqual(r["actions"], [{"tool": "checkout", "args": {}, "confirm": True}])

    def test_wishlist_and_try_on(self):
        c = Chat()
        c.say("tell me about the sunglasses")
        c.say("save it to my wishlist")
        self.assertEqual(c.saved, [pid("Sunglasses")])
        self.assertEqual(Chat.tools(c.say("show my wishlist")), ["view_saved"])
        r = c.say("try on the sunglasses")
        self.assertEqual(r["actions"], []); self.assertIn("isn't available", r["reply"])
        r = c.say("try on the t-shirt")
        self.assertEqual(r["actions"], [{"tool": "try_on", "args": {"id": pid("Men's Cotton T-Shirt")}}])

    def test_honest_about_missing_features_and_products(self):
        c = Chat()
        for text, needle in [("do you sell laptops computers", "Laptop Backpack"), ("xyzzy", "couldn't find"), ("login to my account", "doesn't have customer accounts"),
                             ("what is your return policy", "hasn't published"), ("where is my order", "WhatsApp"), ("red shoes", "“red”")]:
            self.assertIn(needle, c.say(text)["reply"], text)

    def test_roman_urdu_and_typos(self):
        c = Chat()
        self.assertEqual(c.say("mujhe sasta joota dikhao")["products"], [pid("Running Shoes")])
        self.assertEqual(c.say("sunglases")["products"], [pid("Sunglasses")])

    def test_navigation(self):
        c = Chat()
        self.assertEqual(c.say("take me to the contact page")["actions"], [{"tool": "navigate", "args": {"page": "contact"}}])
        c.page = "contact"
        self.assertIn("already", c.say("go to the contact page")["reply"])

    def test_untrusted_state_is_cleaned(self):
        st = brain.clean_state({"cart": {"999": 3, "1": 1e9, "2": "x", "3": 2}, "saved": [1, 1, 777, "4"], "page": "../etc"}, CAT)
        self.assertEqual(st, {"cart": {3: 2}, "saved": [1, 4], "page": "shop", "tryon": "unknown"})

    def test_every_action_is_whitelisted_with_valid_ids(self):
        c = Chat()
        for text in ["hi", "show all products", "add everything", "add both", "compare all", "add 200 watches", "remove it", "try it on", "save them", "checkout"]:
            for a in c.say(text)["actions"]:
                self.assertIn(a["tool"], brain.ACTIONS)
                if "id" in a["args"]: self.assertIsNotNone(CAT.get(a["args"]["id"]))
                if "qty" in a["args"]: self.assertTrue(0 <= a["args"]["qty"] <= brain.MAX_QTY)


class TestCloudGate(unittest.TestCase):
    def test_grounded_rejects_invented_facts(self):
        base, facts = "I found the Smart Watch for Rs. 4,999.", {"products": [{"name": "Smart Watch", "price": "Rs. 4,999"}]}
        ok = lambda t: brain.grounded(t, base, facts, "watch", CAT)[0]
        self.assertTrue(ok("Good news: the Smart Watch is Rs. 4,999."))
        self.assertFalse(ok("The Smart Watch is only Rs. 3,999 today!"))           # wrong price
        self.assertFalse(ok("Try the Sunglasses too, they're great."))              # product not in the facts
        self.assertFalse(ok("I've added the Smart Watch to your cart."))           # action claim
        self.assertFalse(ok("See https://evil.example for more."))

    def test_semantic_fallback_is_validated(self):
        orig_p, orig_u = llm.providers, llm.understand
        try:
            llm.providers = lambda: ["gemini"]
            llm.understand = lambda *a, **k: {"intent": "add_to_cart", "product_ids": [7, 999], "qty": 2, "_provider": "gemini"}
            os.environ["CLOUD_COMPOSE"] = "0"
            c = Chat()
            r = c.say("I'd fancy those shiny eye protectors please")
            self.assertEqual(r["actions"], [{"tool": "add_to_cart", "args": {"id": 7, "qty": 2}}])
            llm.understand = lambda *a, **k: {"intent": "delete_database", "_provider": "gemini"}
            self.assertEqual(c.say("blorp the flurb")["actions"], [])
        finally:
            llm.providers, llm.understand = orig_p, orig_u
            os.environ.pop("CLOUD_COMPOSE", None)

    def test_compose_falls_back_when_phrasing_is_ungrounded(self):
        orig_p, orig_c = llm.providers, llm.compose
        try:
            llm.providers = lambda: ["gemini"]
            llm.compose = lambda *a, **k: ("The Smart Watch is just Rs. 99!", "gemini")
            r = Chat().say("tell me about the smart watch")
            self.assertIn("Rs. 4,999", r["reply"]); self.assertNotIn("99!", r["reply"])
            llm.compose = lambda *a, **k: ("Sure! The Smart Watch (Electronics) is Rs. 4,999, was Rs. 6,499, so 23% off. Cash on delivery.", "gemini")
            r = Chat().say("tell me about the smart watch")
            self.assertTrue(r["reply"].startswith("Sure!")); self.assertEqual(r["engine"], "gemini")
        finally:
            llm.providers, llm.compose = orig_p, orig_c


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def req(self, path, body=None, headers=None, method=None):
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        h = {"Content-Type": "application/json"} if data is not None else {}
        r = urllib.request.Request(self.base + path, data=data, headers={**h, **(headers or {})}, method=method)
        try:
            with urllib.request.urlopen(r, timeout=10) as res: return res.status, res.read(), dict(res.headers)
        except urllib.error.HTTPError as e:
            with e: return e.code, e.read(), dict(e.headers)

    def test_serves_the_website(self):
        for path in ("/", "/about.html", "/contact.html", "/css/style.css", "/js/assistant.js", "/images/smart-watch.jpg"):
            code, body, h = self.req(path)
            self.assertEqual(code, 200, path)
            self.assertEqual(h.get("X-Content-Type-Options"), "nosniff")
        self.assertIn(b"boot.js", self.req("/")[1])

    def test_never_serves_code_secrets_or_other_folders(self):
        for path in ("/assistant/.env", "/assistant/server.py", "/Project_ULTRA/.env", "/js/../assistant/.env", "/js/%2e%2e/assistant/.env",
                     "/js/..%5c..%5cassistant%5c.env", "/images/../README.txt", "/.env", "/START-WEBSITE.bat", "/js/", "/css/.hidden"):
            self.assertEqual(self.req(path)[0], 404, path)

    def test_chat_api(self):
        code, body, _ = self.req("/api/assistant/chat", {"text": "add 2 earbuds", "state": {"cart": {}, "page": "shop"}})
        self.assertEqual(code, 200)
        d = json.loads(body)
        self.assertRegex(d["sid"], r"^[A-Za-z0-9_-]{8,64}$")
        self.assertEqual(d["actions"], [{"tool": "add_to_cart", "args": {"id": 2, "qty": 2}}])
        code, body, _ = self.req("/api/assistant/health")
        self.assertEqual(json.loads(body)["products"], 8)

    def test_input_validation(self):
        self.assertEqual(self.req("/api/assistant/chat", b"text=hi", {"Content-Type": "application/x-www-form-urlencoded"})[0], 415)
        self.assertEqual(self.req("/api/assistant/chat", b"{not json")[0], 400)
        self.assertEqual(self.req("/api/assistant/chat", {"text": "   "})[0], 400)
        self.assertEqual(self.req("/api/assistant/chat", {"text": "x" * 600})[0], 400)
        self.assertEqual(self.req("/api/assistant/chat", {"text": "hi", "pad": "x" * 20000})[0], 413)
        self.assertEqual(self.req("/api/assistant/chat", ["hi"])[0], 400)
        d = json.loads(self.req("/api/assistant/chat", {"text": "hi", "sid": "../../bad sid"})[1])
        self.assertNotEqual(d["sid"], "../../bad sid")

    def test_other_websites_are_refused_unless_allowed(self):
        self.assertEqual(self.req("/api/assistant/chat", {"text": "hi"}, {"Origin": "https://evil.example"})[0], 403)
        os.environ["ASSISTANT_ALLOWED_ORIGINS"] = "https://shop.example"
        try:
            code, _, h = self.req("/api/assistant/chat", {"text": "hi"}, {"Origin": "https://shop.example"})
            self.assertEqual(code, 200); self.assertEqual(h.get("Access-Control-Allow-Origin"), "https://shop.example")
        finally:
            os.environ.pop("ASSISTANT_ALLOWED_ORIGINS")

    def test_rate_limit(self):
        codes = [self.req("/api/assistant/chat", {"text": "hi", "sid": "rate-limit-test-01"})[0] for _ in range(16)]
        self.assertIn(429, codes)
        self.assertEqual(codes[0], 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
