// Unit tests for js/store-core.js (cart, wishlist, search, order) and search parity with assistant/catalog.py.
// Run: node --test   (from the mystore folder)
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import vm from "node:vm";
import path from "node:path";
import {fileURLToPath} from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const src = f => readFileSync(path.join(ROOT, f), "utf8");

const plain = x => JSON.parse(JSON.stringify(x));   // values from the vm sandbox have their own Array prototype
const same = (a, b, msg) => assert.deepEqual(plain(a), b, msg);
function memStorage(init = {}) {
  const m = new Map(Object.entries(init));
  return {getItem: k => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k), dump: () => Object.fromEntries(m)};
}
/** Load config.js + synonyms.js + store-core.js the way the browser does (shared global scope). */
function boot(local = {}, opened = []) {
  const ctx = {localStorage: memStorage(local), sessionStorage: memStorage(), open: u => (opened.push(u), {}), console};
  ctx.window = ctx; ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(src("js/config.js") + "\n" + src("js/synonyms.js") + "\n" + src("js/store-core.js"), ctx);
  return ctx;
}

test("cart: add, cap, set quantity, remove, clear — and messages describe what really happened", () => {
  const w = boot(), S = w.MyStore;
  assert.equal(S.add(1).ok, true);
  assert.match(S.add(1, 2).message, /Added 2 × Smart Watch .*now 3/);
  assert.equal(S.cartCount(), 3);
  assert.equal(S.cartTotal(), 3 * 4999);
  assert.equal(S.add(999).ok, false);
  assert.equal(S.add(1, 0).ok, false);
  assert.equal(S.add(1, 2.5).ok, true, "fractions are floored, not rejected");
  assert.equal(S.setQty(1, 120).ok, false);
  assert.equal(S.setQty(1, 99).ok, true);
  assert.equal(S.add(1).ok, false, "cannot exceed the maximum");
  assert.equal(S.setQty(2, 0).ok, false, "not in cart");
  assert.equal(S.setQty(1, 0).ok, true);
  assert.equal(S.remove(1).ok, false);
  S.add(2); S.add(7);
  assert.equal(S.clearCart().ok, true);
  assert.equal(S.clearCart().ok, false);
  assert.equal(JSON.parse(w.localStorage.getItem("cart")).constructor.name, "Object");
});

test("old carts with deleted products or bad quantities no longer break the shop", () => {
  const w = boot({cart: JSON.stringify({1: 2, 999: 4, 2: -1, 3: "x", 5: 1e9})});
  same(w.MyStore.cartLines().map(l => [l.product.id, l.qty]), [[1, 2], [5, 99]]);
  const bad = boot({cart: "{not json", wishlist: "[1,1,404]"});
  assert.equal(bad.MyStore.cartCount(), 0);
  same(bad.MyStore.saved().map(p => p.id), [1]);
});

test("wishlist", () => {
  const S = boot().MyStore;
  assert.equal(S.save(4).ok, true);
  assert.match(S.save(4).message, /already/);
  assert.equal(S.isSaved(4), true);
  same(S.filter({saved: true}).map(p => p.id), [4]);
  assert.equal(S.unsave(4).ok, true);
  assert.equal(S.unsave(4).ok, false);
});

test("search, category, price range and sort", () => {
  const S = boot().MyStore, names = f => plain(S.filter(f).map(p => p.name));
  assert.deepEqual(names({term: "earphones"}), ["Wireless Earbuds"]);
  assert.deepEqual(names({term: "wat"}), ["Smart Watch", "Steel Water Bottle", "Rose Gold Watch"]);
  assert.ok(!names({term: "men"}).includes("Women's Handbag"));
  assert.ok(!names({term: "tee"}).includes("Steel Water Bottle"));
  assert.ok(names({cat: "Electronics", max: 4000}).includes("Wireless Earbuds"));
  assert.ok(names({cat: "Electronics", max: 4000}).every(n => S.products().find(p => p.name === n).price <= 4000));
  const expensive = S.filter({min: 4000, sort: "desc"}).map(p => p.price);
  assert.ok(expensive.length >= 2 && expensive[0] >= expensive[1]);
  same(S.filter({sort: "asc"}).map(p => p.price), plain(S.products().map(p => p.price)).sort((a, b) => a - b));
});

test("order: validation and WhatsApp message", () => {
  const opened = [], w = boot({}, opened), S = w.MyStore;
  assert.match(S.placeOrder({name: "A", phone: "03001234567", address: "X"}).message, /empty/);
  S.add(1, 2);
  assert.match(S.placeOrder({name: "", phone: "", address: ""}).message, /name, phone number and address/);
  assert.match(S.placeOrder({name: "Ali", phone: "12", address: "Street 1"}).message, /valid phone/);
  const r = S.placeOrder({name: "Ali", phone: "+92 300 1234567", address: "Street 1, Lahore"});
  assert.equal(r.ok, true);
  assert.equal(opened.length, 1);
  const msg = decodeURIComponent(opened[0].split("text=")[1]);
  assert.match(opened[0], /^https:\/\/wa\.me\/923701689633\?text=/);
  assert.match(msg, /- Smart Watch x2 = Rs\. 9,998\nTotal: Rs\. 9,998/);
  assert.match(msg, /Payment: Cash on delivery/);
  assert.equal(S.cartCount(), 2, "cart is kept until the customer actually sends the WhatsApp message");
  assert.equal(S.placeOrder({name: "Ali", phone: "03001234567", address: "Street"}, () => null).ok, false, "pop-up blocked is reported");
});

test("escaping", () => {
  assert.equal(boot().MyStore.esc(`<img src=x onerror="a('b')">&`), "&lt;img src=x onerror=&quot;a(&#39;b&#39;)&quot;&gt;&amp;");
});

test("shop search and the assistant's search agree (parity with assistant/catalog.py)", () => {
  const queries = ["earphones", "bag", "shades", "gadgets", "tshirt for men", "men", "tee", "wat", "laptop", "steel bottle", "women", "joota", "red watch", "running", "smart w", "clothes", ""];
  const S = boot().MyStore;
  const js = plain(Object.fromEntries(queries.map(q => [q, S.filter({term: q}).map(p => p.id)])));
  const code = `import json,sys; sys.path.insert(0, r"${path.join(ROOT, "assistant")}"); import catalog; c = catalog.load()
print(json.dumps({q: [p["id"] for p in c.filter(q)] for q in json.loads(sys.argv[1])}))`;
  const env = {...process.env}; delete env.PYTHONHOME; delete env.PYTHONSTARTUP;
  let out;
  for (const exe of [["py", ["-3", "-c", code, JSON.stringify(queries)]], ["python", ["-c", code, JSON.stringify(queries)]], ["python3", ["-c", code, JSON.stringify(queries)]]]) {
    try { out = execFileSync(exe[0], exe[1], {env, encoding: "utf8"}); break; } catch (e) { /* try the next interpreter */ }
  }
  assert.ok(out, "Python is needed for the parity check");
  assert.deepEqual(JSON.parse(out), js);
});


test("catalogue has 48 unique products and try-on is enabled for apparel and eyewear", () => {
  const w = boot(), products = w.MyStore.products();
  assert.equal(products.length, 48);
  assert.equal(new Set(products.map(p => p.id)).size, 48);
  for (const name of ["Men's Black Hoodie", "Women's Floral Blouse", "Round Frame Glasses", "Cat Eye Sunglasses"]) {
    const p = products.find(x => x.name === name); assert.ok(p && p.tryon, `${name} should have try-on enabled`);
  }
});

test("shop requests recommendations from the Python Scikit-learn API", () => {
  const app = src("js/app.js");
  const py = src("recommender.py");
  const server = src("assistant/server.py");
  assert.ok(app.includes("/api/recommendations?product_id="));
  assert.ok(py.includes("TfidfVectorizer"));
  assert.ok(py.includes("cosine_similarity"));
  assert.ok(server.includes('/api/recommendations'));
});
