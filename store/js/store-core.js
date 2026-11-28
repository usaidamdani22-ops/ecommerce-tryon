/* MyStore core: cart, wishlist, search and order logic shared by every page, the shop UI and the assistant.
   Needs js/config.js (PRODUCTS, CURRENCY, WHATSAPP, STORE) and js/synonyms.js loaded first. No page layout code here. */
(function (root) {
  "use strict";
  const MAX_QTY = 99;
  const KEYS = {cart: "cart", saved: "wishlist", details: "order-details"};
  const list = () => (typeof PRODUCTS !== "undefined" && Array.isArray(PRODUCTS) ? PRODUCTS : []);
  const cur = () => (typeof CURRENCY !== "undefined" ? CURRENCY : "Rs. ");
  const fmt = n => cur() + Number(n || 0).toLocaleString("en-US");
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const find = id => list().find(p => String(p.id) === String(id)) || null;
  const categories = () => [...new Set(list().map(p => p.cat))];

  /* ---------- storage (every access guarded: private mode / blocked storage must never break the shop) ---------- */
  const store = name => { try { return root[name] || null; } catch (e) { return null; } };
  const read = (kind, key, fallback) => { try { const v = store(kind) && store(kind).getItem(key); return v ? JSON.parse(v) : fallback; } catch (e) { return fallback; } };
  const write = (kind, key, value) => { try { store(kind) && store(kind).setItem(key, JSON.stringify(value)); } catch (e) {} };

  const toQty = q => { const n = Math.floor(Number(q)); return Number.isFinite(n) ? n : NaN; };
  /* Drop products that no longer exist in config.js and bad quantities (an old cart used to crash the page). */
  function cleanCart(raw) {
    const out = {};
    if (raw && typeof raw === "object") for (const id of Object.keys(raw)) {
      const q = toQty(raw[id]);
      if (find(id) && q > 0) out[find(id).id] = Math.min(q, MAX_QTY);
    }
    return out;
  }
  const cleanSaved = raw => Array.isArray(raw) ? [...new Set(raw.map(String))].filter(find).map(id => find(id).id) : [];

  let cart = cleanCart(read("localStorage", KEYS.cart, {}));
  let saved = cleanSaved(read("localStorage", KEYS.saved, []));
  const listeners = new Set();
  const emit = what => listeners.forEach(fn => { try { fn(what); } catch (e) { console.error(e); } });
  const persist = what => { if (what === "cart") write("localStorage", KEYS.cart, cart); else write("localStorage", KEYS.saved, saved); emit(what); };

  /* ---------- search (same rules as assistant/catalog.py; keep the two in step) ---------- */
  const stem = w => (w.length > 4 && /(ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w);
  const tokens = text => (String(text || "").toLowerCase().replace(/['’]s\b/g, "").match(/[a-z0-9]+(?:-[a-z0-9]+)*/g) || []).map(stem);
  let canon = null, stop = null;
  function vocab() {
    if (canon) return;
    canon = {}; stop = new Set((typeof SEARCH_STOPWORDS !== "undefined" ? SEARCH_STOPWORDS : []).map(stem));
    const syn = typeof SYNONYMS !== "undefined" ? SYNONYMS : {};
    for (const key of Object.keys(syn)) for (const k of tokens(key)) {
      (canon[k] = canon[k] || new Set()).add(k);
      for (const alt of syn[key]) for (const a of tokens(alt)) (canon[a] = canon[a] || new Set()).add(k);
    }
  }
  const productTokens = p => new Set(tokens(`${p.name} ${p.cat}`));
  const queryTokens = text => { vocab(); return tokens(text).filter(t => t.length > 1 && !stop.has(t)); };
  const tokenHits = (t, toks) => toks.has(t) || [...(canon[t] || [])].some(c => toks.has(c));
  /* A product matches when a word in its name starts with the typed text (so "wat" finds the watch while typing,
     but "men" no longer finds "Women's Handbag"), or when every search word matches its name, category or synonyms. */
  const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function matches(p, text) {
    const term = String(text || "").toLowerCase().trim();
    if (!term || new RegExp("(?:^|[^a-z0-9])" + reEsc(term)).test(p.name.toLowerCase())) return true;
    const q = queryTokens(term);
    if (!q.length) return true;
    const toks = productTokens(p);
    return q.every(t => tokenHits(t, toks));
  }
  function filter(f) {
    f = f || {};
    const min = Number(f.min) || 0, max = Number(f.max) || 0;
    let out = list().filter(p => (!f.cat || f.cat === "All" || p.cat === f.cat) && (!f.saved || saved.includes(p.id)) &&
      (!min || p.price >= min) && (!max || p.price <= max) && matches(p, f.term));
    if (f.sort === "asc" || f.sort === "desc") out = [...out].sort((a, b) => f.sort === "asc" ? a.price - b.price : b.price - a.price);
    return out;
  }

  /* ---------- cart ---------- */
  const fail = message => ({ok: false, message});
  function add(id, qty) {
    const p = find(id); if (!p) return fail("That product is not in the store.");
    const q = qty == null ? 1 : toQty(qty);
    if (!(q >= 1 && q <= MAX_QTY)) return fail(`Quantity must be between 1 and ${MAX_QTY}.`);
    const before = cart[p.id] || 0, next = Math.min(before + q, MAX_QTY);
    if (next === before) return fail(`You already have the maximum (${MAX_QTY}) of ${p.name} in your cart.`);
    cart[p.id] = next; persist("cart");
    return {ok: true, product: p, qty: next, added: next - before, message: `Added ${next - before} × ${p.name} to your cart (now ${next}).`};
  }
  function setQty(id, qty) {
    const p = find(id); if (!p) return fail("That product is not in the store.");
    const q = toQty(qty);
    if (!(q >= 0 && q <= MAX_QTY)) return fail(`Quantity must be between 0 and ${MAX_QTY}.`);
    if (!cart[p.id] && q === 0) return fail(`${p.name} is not in your cart.`);
    if (q === 0) { delete cart[p.id]; persist("cart"); return {ok: true, product: p, qty: 0, message: `Removed ${p.name} from your cart.`}; }
    cart[p.id] = q; persist("cart");
    return {ok: true, product: p, qty: q, message: `${p.name} quantity is now ${q}.`};
  }
  function remove(id) {
    const p = find(id); if (!p) return fail("That product is not in the store.");
    if (!cart[p.id]) return fail(`${p.name} is not in your cart.`);
    delete cart[p.id]; persist("cart");
    return {ok: true, product: p, message: `Removed ${p.name} from your cart.`};
  }
  function clearCart() {
    if (!Object.keys(cart).length) return fail("Your cart is already empty.");
    cart = {}; persist("cart");
    return {ok: true, message: "Your cart is now empty."};
  }
  const cartLines = () => Object.keys(cart).map(id => ({product: find(id), qty: cart[id]})).filter(l => l.product).map(l => ({...l, subtotal: l.product.price * l.qty}));
  const cartCount = () => cartLines().reduce((n, l) => n + l.qty, 0);
  const cartTotal = () => cartLines().reduce((n, l) => n + l.subtotal, 0);

  /* ---------- wishlist ---------- */
  function save(id) {
    const p = find(id); if (!p) return fail("That product is not in the store.");
    if (saved.includes(p.id)) return {ok: true, product: p, message: `${p.name} is already in your saved items.`};
    saved.push(p.id); persist("saved");
    return {ok: true, product: p, message: `Saved ${p.name} to your wishlist.`};
  }
  function unsave(id) {
    const p = find(id); if (!p) return fail("That product is not in the store.");
    if (!saved.includes(p.id)) return fail(`${p.name} is not in your saved items.`);
    saved = saved.filter(x => x !== p.id); persist("saved");
    return {ok: true, product: p, message: `Removed ${p.name} from your wishlist.`};
  }

  /* ---------- order (cash on delivery via WhatsApp) ---------- */
  const getDetails = () => Object.assign({name: "", phone: "", address: ""}, read("sessionStorage", KEYS.details, {}));
  const setDetails = d => { const cur = getDetails(); for (const k of ["name", "phone", "address"]) if (d && typeof d[k] === "string") cur[k] = d[k].slice(0, 300); write("sessionStorage", KEYS.details, cur); };
  function validateDetails(d) {
    const name = String(d && d.name || "").trim(), phone = String(d && d.phone || "").trim(), address = String(d && d.address || "").trim();
    if (!name || !phone || !address) return "Please enter your name, phone number and address.";
    const digits = phone.replace(/\D/g, "").length;
    if (!/^[+\d][\d\s()-]*$/.test(phone) || digits < 10 || digits > 15) return "Please enter a valid phone number (10 to 15 digits).";
    return "";
  }
  function orderMessage(d) {
    const lines = cartLines().map(l => `- ${l.product.name} x${l.qty} = ${fmt(l.subtotal)}`);
    return `New order\n${lines.join("\n")}\nTotal: ${fmt(cartTotal())}\n\nName: ${d.name.trim()}\nPhone: ${d.phone.trim()}\nAddress: ${d.address.trim()}\nPayment: Cash on delivery`;
  }
  /* Opens WhatsApp with the order text. The order is only sent when the customer presses send in WhatsApp. */
  function placeOrder(d, opener) {
    if (!cartLines().length) return fail("Your cart is empty.");
    const err = validateDetails(d); if (err) return fail(err);
    setDetails(d);
    const url = `https://wa.me/${typeof WHATSAPP !== "undefined" ? WHATSAPP : ""}?text=${encodeURIComponent(orderMessage(d))}`;
    const win = (opener || (u => root.open(u, "_blank")))(url);
    if (win === null) return fail("Your browser blocked the WhatsApp window. Please allow pop-ups for this site and try again.");
    return {ok: true, url, message: "WhatsApp is open with your order. Press send there to place it; payment is cash on delivery."};
  }

  /* other tabs (or the assistant on another page) changed the cart: reload it */
  if (root.addEventListener) root.addEventListener("storage", e => {
    if (e.key === KEYS.cart) { cart = cleanCart(read("localStorage", KEYS.cart, {})); emit("cart"); }
    if (e.key === KEYS.saved) { saved = cleanSaved(read("localStorage", KEYS.saved, [])); emit("saved"); }
  });
  /* missing product photo: show the file name the owner still needs to add (images/IMAGES-LIST.txt) */
  if (typeof document !== "undefined") document.addEventListener("error", e => {
    const t = e.target;
    if (!t || t.tagName !== "IMG" || !t.dataset || !t.dataset.fallback || t.dataset.failed) return;
    t.dataset.failed = "1";
    const d = document.createElement("div"); d.className = t.dataset.fallback; d.textContent = t.dataset.file || t.alt; t.replaceWith(d);
  }, true);

  root.MyStore = {
    MAX_QTY, fmt, esc, find, categories, products: list, filter, matches, tokens: queryTokens,
    add, setQty, remove, clearCart, cartLines, cartCount, cartTotal, qtyOf: id => cart[(find(id) || {}).id] || 0,
    save, unsave, isSaved: id => saved.includes((find(id) || {}).id), saved: () => saved.map(find).filter(Boolean),
    getDetails, setDetails, validateDetails, orderMessage, placeOrder,
    on: fn => { listeners.add(fn); return () => listeners.delete(fn); },
    store: () => (typeof STORE !== "undefined" ? STORE : {}), whatsapp: () => (typeof WHATSAPP !== "undefined" ? WHATSAPP : ""),
    ui: null /* set by js/app.js on the shop page */
  };
})(typeof window !== "undefined" ? window : globalThis);
