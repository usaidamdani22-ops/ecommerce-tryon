/* Sam, the MyStore shopping assistant (moved here from Project_ULTRA and connected to this shop).
   A floating button opens a compact side panel; the expand button switches to full screen. The conversation is kept
   while switching modes and while moving between pages (sessionStorage).
   The server (assistant/server.py) understands the message and returns typed actions. This file runs ONLY the actions
   listed in TOOLS, validates every argument, calls the real shop functions (js/store-core.js, js/app.js) and reports
   what actually happened. Clearing the cart and sending an order always wait for the customer's click. */
(function () {
  "use strict";
  const S = window.MyStore;
  if (!S || document.getElementById("sa-panel")) return;
  const CFG = typeof ASSISTANT !== "undefined" && ASSISTANT ? ASSISTANT : {};
  const SCRIPT = document.currentScript;
  const NAME = String((SCRIPT && SCRIPT.dataset.name) || CFG.name || "Sam").slice(0, 30);
  const API_BASE = String((SCRIPT && SCRIPT.dataset.api) || CFG.api || "").replace(/\/+$/, "");
  const API = API_BASE + "/api/assistant/chat";
  const PAGE = /about\.html$/i.test(location.pathname) ? "about" : /contact\.html$/i.test(location.pathname) ? "contact" : "shop";
  const PAGE_URL = {shop: "index.html", about: "about.html", contact: "contact.html"};
  const onShop = () => PAGE === "shop" && !!S.ui;
  const esc = S.esc, fmt = S.fmt;
  const KEY = "sa.state", MAX_LOG = 80;

  /* ---------------- persisted state ---------------- */
  const load = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } };
  const st = Object.assign({open: false, full: false, sid: "", log: [], pending: [], unread: false, speak: false, lang: "en-PK"}, load());
  if (!Array.isArray(st.log)) st.log = [];
  const persist = () => { try { sessionStorage.setItem(KEY, JSON.stringify({...st, log: st.log.slice(-MAX_LOG)})); } catch (e) {} };

  /* ---------------- DOM ---------------- */
  const icon = {
    chat: '<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path fill="currentColor" d="M12 3C6.5 3 2 6.9 2 11.6c0 2.5 1.3 4.8 3.4 6.3L4.6 21a.6.6 0 0 0 .9.6l3.7-2.2c.9.2 1.8.3 2.8.3 5.5 0 10-3.9 10-8.6S17.5 3 12 3Zm-4.5 9.9a1.3 1.3 0 1 1 0-2.6 1.3 1.3 0 0 1 0 2.6Zm4.5 0a1.3 1.3 0 1 1 0-2.6 1.3 1.3 0 0 1 0 2.6Zm4.5 0a1.3 1.3 0 1 1 0-2.6 1.3 1.3 0 0 1 0 2.6Z"/></svg>',
    expand: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/></svg>',
    collapse: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M20 4l-7 7m0-5v5h5M4 20l7-7m0 5v-5H6"/></svg>',
    speaker: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M4 9v6h4l5 4V5L8 9H4Zm12.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4Zm-2.5-8.7v2.1a7 7 0 0 1 0 13.2v2.1a9 9 0 0 0 0-17.4Z"/></svg>',
    close: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M6 6l12 12M18 6 6 18"/></svg>',
    send: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M3.4 20.4 21 12 3.4 3.6l.1 6.5L15 12 3.5 13.9z"/></svg>',
    mic: '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-2.1a7 7 0 0 0 6-6.9h-2Z"/></svg>'
  };
  const launch = document.createElement("button");
  launch.className = "sa-launch"; launch.type = "button";
  launch.setAttribute("aria-controls", "sa-panel"); launch.setAttribute("aria-expanded", "false");
  launch.setAttribute("aria-label", `Chat with ${NAME}, the shopping assistant`);
  launch.innerHTML = icon.chat + '<span class="sa-dot" hidden></span>';
  const panel = document.createElement("section");
  panel.id = "sa-panel"; panel.className = "sa-panel"; panel.hidden = true;
  panel.setAttribute("role", "dialog"); panel.setAttribute("aria-labelledby", "sa-title"); panel.setAttribute("aria-modal", "false");
  panel.innerHTML = `<header class="sa-head"><div class="sa-av" aria-hidden="true">${esc(NAME[0] || "S")}</div><div class="sa-id"><h2 id="sa-title">${esc(NAME)}</h2><p id="sa-status">Shopping assistant</p></div>
    <button type="button" class="sa-ib" data-sa="speak" aria-pressed="false" aria-label="Read replies aloud" title="Read replies aloud">${icon.speaker}</button>
    <button type="button" class="sa-ib" data-sa="full" aria-pressed="false" aria-label="Expand to full screen" title="Expand">${icon.expand}</button>
    <button type="button" class="sa-ib" data-sa="close" aria-label="Close assistant" title="Close">${icon.close}</button></header>
    <div class="sa-body"><div class="sa-log" role="log" aria-live="polite" aria-label="Conversation"></div></div>
    <div class="sa-sugs" aria-label="Suggestions"></div>
    <form class="sa-form" novalidate><button type="button" class="sa-lang" data-sa="lang" aria-label="Voice language" title="Voice language">EN</button><button type="button" class="sa-ib sa-mic" data-sa="mic" aria-label="Speak your message" title="Speak" hidden>${icon.mic}</button>
    <label class="sa-sr" for="sa-in">Message ${esc(NAME)}</label><textarea id="sa-in" rows="1" maxlength="500" placeholder="Ask ${esc(NAME)} anything…" autocomplete="off"></textarea>
    <button type="submit" class="sa-send" aria-label="Send">${icon.send}</button></form>`;
  document.body.append(launch, panel);
  const $ = s => panel.querySelector(s), log = $(".sa-log"), input = $("#sa-in"), sugs = $(".sa-sugs"), status = $("#sa-status");

  /* ---------------- open / close / expand (the conversation itself is never re-created) ---------------- */
  let lastFocus = null;
  function setOpen(open, focus = true) {
    st.open = open; panel.hidden = !open; launch.setAttribute("aria-expanded", String(open));
    launch.classList.toggle("on", open); document.body.classList.toggle("sa-is-open", open);
    if (open) { st.unread = false; launch.querySelector(".sa-dot").hidden = true; lastFocus = document.activeElement; if (!st.log.length) greet(); scrollLog(); if (focus) setTimeout(() => input.focus(), 30); }
    else { setFull(false, false); if (focus) (lastFocus && document.contains(lastFocus) && lastFocus !== document.body ? lastFocus : launch).focus(); }
    persist();
  }
  function setFull(full, keep = true) {
    st.full = full && st.open; panel.classList.toggle("sa-full", st.full); document.documentElement.classList.toggle("sa-lock", st.full);
    panel.setAttribute("aria-modal", String(st.full));
    const b = $('[data-sa="full"]'); b.setAttribute("aria-pressed", String(st.full));
    b.setAttribute("aria-label", st.full ? "Collapse to side panel" : "Expand to full screen"); b.title = st.full ? "Collapse" : "Expand"; b.innerHTML = st.full ? icon.collapse : icon.expand;
    if (keep) { persist(); scrollLog(); input.focus(); }
  }
  launch.addEventListener("click", () => setOpen(!st.open));
  panel.addEventListener("keydown", e => {
    if (e.key === "Escape") { e.stopPropagation(); st.full ? setFull(false) : setOpen(false); }
    if (e.key === "Tab" && st.full) {                          /* full screen is modal: keep focus inside */
      const f = [...panel.querySelectorAll("button:not([disabled]):not([hidden]),textarea,input,a[href]")].filter(x => x.offsetParent !== null);
      if (!f.length) return;
      if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    }
  });

  /* ---------------- rendering ---------------- */
  const scrollLog = () => requestAnimationFrame(() => { log.scrollTop = log.scrollHeight; });
  const pimg = p => `<img src="images/${esc(p.img)}" alt="" loading="lazy" data-fallback="sa-ph" data-file="${esc(p.name)}">`;
  function productCard(p) {
    const off = p.old > p.price ? Math.round((1 - p.price / p.old) * 100) : 0, saved = S.isSaved(p.id);
    return `<li class="sa-p">${pimg(p)}<div class="sa-pi"><b>${esc(p.name)}</b><span class="sa-pp">${fmt(p.price)}${p.old ? ` <s>${fmt(p.old)}</s>` : ""}${off ? ` <em>${off}% off</em>` : ""}</span>
      <span class="sa-pa"><button type="button" data-do="add" data-id="${p.id}">Add to cart</button><button type="button" data-do="ask" data-q="Tell me about the ${esc(p.name)}">Details</button>
      <button type="button" class="sa-heart${saved ? " on" : ""}" data-do="save" data-id="${p.id}" aria-pressed="${saved}" aria-label="${saved ? "Remove from" : "Save to"} wishlist: ${esc(p.name)}">${saved ? "♥" : "♡"}</button></span></div></li>`;
  }
  const productList = ids => { const ps = (ids || []).map(S.find).filter(Boolean); return ps.length ? `<ul class="sa-plist">${ps.map(productCard).join("")}</ul>` : ""; };
  function cardHTML(c, done) {
    if (!c) return "";
    if (c.type === "compare") {
      const ps = c.ids.map(S.find);
      if (ps.some(p => !p)) return "";
      return `<div class="sa-tbl" tabindex="0" role="region" aria-label="Comparison"><table><thead><tr><th scope="col"><span class="sa-sr">Detail</span></th>${ps.map(p => `<th scope="col">${esc(p.name)}</th>`).join("")}</tr></thead><tbody>${c.rows.map(r => `<tr><th scope="row">${esc(r.label)}</th>${r.values.map((v, i) => `<td${r.best === i ? ' class="sa-best"' : ""}>${esc(v)}${r.best === i ? " ✓" : ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    }
    if (c.type === "cart") {                                 /* a snapshot: older messages keep showing what the cart was then */
      if (!Array.isArray(c.lines) || !c.lines.length) return "";
      return `<ul class="sa-cart">${c.lines.map(l => `<li><span>${esc(l.name)} × ${Number(l.qty)}</span><b>${fmt(l.subtotal)}</b></li>`).join("")}<li class="sa-tot"><span>Total</span><b>${fmt(c.total)}</b></li></ul>
        <div class="sa-row">${onShop() ? '<button type="button" class="sa-btn" data-do="opencart">Open cart</button>' : '<button type="button" class="sa-btn" data-do="goto" data-page="shop" data-tool="view_cart">Go to the shop</button>'}<button type="button" class="sa-btn sa-pri" data-do="ask" data-q="Checkout">Checkout</button></div>`;
    }
    if (c.type === "confirm") {
      return `<div class="sa-row">${done ? `<span class="sa-meta">${esc(done)}</span>` : `<button type="button" class="sa-btn sa-danger" data-do="confirm" data-ref="${esc(c.ref)}">${esc(c.yes)}</button><button type="button" class="sa-btn" data-do="cancel" data-ref="${esc(c.ref)}">${esc(c.no)}</button>`}</div>`;
    }
    if (c.type === "order") {
      if (done) return `<p class="sa-meta">${esc(done)}</p>`;
      const d = onShop() ? S.ui.getDetails() : S.getDetails(), lines = S.cartLines();
      return `<form class="sa-order" data-ref="${esc(c.ref)}" novalidate><ul class="sa-cart">${lines.map(l => `<li><span>${esc(l.product.name)} × ${l.qty}</span><b>${fmt(l.subtotal)}</b></li>`).join("")}<li class="sa-tot"><span>Total</span><b>${fmt(S.cartTotal())}</b></li></ul>
        <label>Full name<input name="name" autocomplete="name" value="${esc(d.name)}" required></label><label>Phone number<input name="phone" type="tel" autocomplete="tel" value="${esc(d.phone)}" required></label>
        <label>Delivery address<textarea name="address" rows="2" autocomplete="street-address" required>${esc(d.address)}</textarea></label>
        <p class="sa-meta">Payment: cash on delivery. This opens WhatsApp with your order filled in; it is sent when you press send there.</p><p class="sa-err" role="alert" hidden></p>
        <div class="sa-row"><button type="submit" class="sa-btn sa-go">Send order on WhatsApp</button><button type="button" class="sa-btn" data-do="cancel" data-ref="${esc(c.ref)}">Not yet</button></div></form>`;
    }
    if (c.type === "button") return done ? `<p class="sa-meta">${esc(done)}</p>` : `<div class="sa-row"><button type="button" class="sa-btn sa-pri" data-do="${esc(c.do)}" data-ref="${esc(c.ref)}" ${c.page ? `data-page="${esc(c.page)}"` : ""} ${c.tool ? `data-tool="${esc(c.tool)}" data-args='${esc(JSON.stringify(c.args || {}))}'` : ""}>${esc(c.label)}</button></div>`;
    return "";
  }
  function msgHTML(m) {
    const cls = `sa-m sa-${m.who}${m.tone ? " sa-" + m.tone : ""}`;
    const text = m.text ? `<p>${esc(m.text).replace(/\n/g, "<br>")}</p>` : "";
    return `<div class="${cls}" data-mid="${esc(m.id)}">${text}${productList(m.products)}${(m.cards || []).map(c => cardHTML(c, c.done)).join("")}</div>`;
  }
  /* ---------------- spoken replies (browser speech synthesis) + voice language ---------------- */
  const LANGS = [{code: "en-PK", label: "EN"}, {code: "ur-PK", label: "اردو"}];
  const TTS = "speechSynthesis" in window ? window.speechSynthesis : null;
  function speak(text) {
    if (!TTS || !st.speak || !text) return;
    TTS.cancel();
    const clean = String(text).replace(/[*_`#>]/g, " ").replace(/\s+/g, " ").trim().slice(0, 400);
    if (!clean) return;
    const u = new SpeechSynthesisUtterance(clean); u.lang = st.lang === "ur-PK" ? "ur-PK" : "en-US"; u.rate = 1;
    const v = TTS.getVoices().find(x => x.lang && x.lang.toLowerCase().startsWith(u.lang.slice(0, 2).toLowerCase()));
    if (v) u.voice = v;
    TTS.speak(u);
  }
  function syncVoiceUI() {
    const sp = panel.querySelector('[data-sa="speak"]'), lg = panel.querySelector('[data-sa="lang"]');
    if (sp) { sp.setAttribute("aria-pressed", String(!!st.speak)); sp.classList.toggle("sa-on", !!st.speak); if (!TTS) sp.hidden = true; }
    if (lg) lg.textContent = (LANGS.find(l => l.code === st.lang) || LANGS[0]).label;
  }
  function add(m) {
    if (m && m.who === "bot" && m.text && !m.tone) speak(m.text);
    m.id = m.id || Math.random().toString(36).slice(2, 10);
    st.log.push(m); if (st.log.length > MAX_LOG) st.log.splice(0, st.log.length - MAX_LOG);
    log.insertAdjacentHTML("beforeend", msgHTML(m)); persist(); scrollLog();
    if (!st.open && m.who === "bot") { st.unread = true; launch.querySelector(".sa-dot").hidden = false; }
    return m;
  }
  const rerender = m => { const el = log.querySelector(`[data-mid="${m.id}"]`); if (el) el.outerHTML = msgHTML(m); persist(); };
  const findCard = ref => { for (const m of st.log) for (const c of m.cards || []) if (c.ref === ref) return [m, c]; return [null, null]; };
  function setSugs(list) {
    sugs.innerHTML = (list || []).slice(0, 4).map(s => `<button type="button" class="sa-chip" data-do="ask" data-q="${esc(s)}">${esc(s)}</button>`).join("");
    st.sugs = list || []; persist();
  }
  function greet() {
    add({who: "bot", text: `Hi! I'm ${NAME}. I can find and compare products, filter the shop, manage your cart and wishlist, start virtual try-on and get your order ready. What can I help you with?`});
    setSugs(["What's on sale?", "Show electronics under 5000", "What's in my cart?", "How do I pay?"]);
  }

  /* ---------------- the store actions the assistant may run ---------------- */
  const pid = v => { const p = S.find(v); if (!p) throw new Error("That product is no longer in the store."); return p; };
  const qty = (v, lo) => { const n = Number(v); if (!Number.isInteger(n) || n < lo || n > S.MAX_QTY) throw new Error(`Quantity must be between ${lo} and ${S.MAX_QTY}.`); return n; };
  const num = v => { const n = Number(v); return Number.isFinite(n) && n >= 0 ? n : 0; };
  const ref = () => Math.random().toString(36).slice(2, 10);
  const shopLink = (label, tool, args) => ({type: "button", do: "goto", page: "shop", tool, args, label, ref: ref()});
  const filtersText = f => [f.cat && f.cat !== "All" ? f.cat : "", f.term ? `“${f.term}”` : "", f.min && f.max ? `${fmt(f.min)}–${fmt(f.max)}` : f.max ? `up to ${fmt(f.max)}` : f.min ? `from ${fmt(f.min)}` : "",
    f.sort === "asc" ? "cheapest first" : f.sort === "desc" ? "most expensive first" : "", f.saved ? "saved items" : ""].filter(Boolean).join(" · ");
  const TOOLS = {
    browse(a) {
      const f = {};
      if (a.cat !== undefined) { const c = String(a.cat || "All"); if (c !== "All" && !S.categories().includes(c)) throw new Error(`There is no “${c}” category.`); f.cat = c; }
      if (a.term !== undefined) f.term = String(a.term || "").slice(0, 80);
      if (a.min !== undefined) f.min = num(a.min);
      if (a.max !== undefined) f.max = num(a.max);
      if (a.sort !== undefined) f.sort = ["asc", "desc"].includes(a.sort) ? a.sort : "";
      if (a.saved !== undefined) f.saved = !!a.saved;
      if (!onShop()) return {ok: true, card: shopLink("Show these in the shop", "browse", f)};
      const r = S.ui.applyFilters(f);
      if (!r.ok) return r;
      const all = S.ui.getFilters(), desc = filtersText(all);
      return {ok: true, meta: `Shop updated${desc ? ": " + desc : " to show all products"} (${r.count} ${r.count === 1 ? "product" : "products"}).`};
    },
    show_product(a) {
      const p = pid(a.id);
      if (!onShop()) return {ok: true, card: shopLink(`See the ${p.name} in the shop`, "show_product", {id: p.id})};
      return S.ui.showProduct(p.id) ? {ok: true, meta: `Highlighted the ${p.name} in the shop.`} : {ok: false, message: `I couldn't find the ${p.name} on the page.`};
    },
    add_to_cart(a) { const p = pid(a.id); const r = S.add(p.id, qty(a.qty == null ? 1 : a.qty, 1)); return r; },
    set_quantity(a) { const p = pid(a.id); return S.setQty(p.id, qty(a.qty, 0)); },
    remove_from_cart(a) { return S.remove(pid(a.id).id); },
    clear_cart() {
      const n = S.cartCount();
      if (!n) return {ok: false, message: "Your cart is already empty."};
      return {ok: true, card: {type: "confirm", ref: ref(), action: "clear_cart", yes: `Yes, remove all ${n} items`, no: "Keep them"}};
    },
    view_cart() {
      if (!S.cartCount()) return {ok: true, message: "Your cart is empty. Ask me for something and I'll add it."};
      const lines = S.cartLines().map(l => ({name: l.product.name, qty: l.qty, subtotal: l.subtotal}));
      return {ok: true, message: `You have ${S.cartCount()} ${S.cartCount() === 1 ? "item" : "items"} in your cart:`, card: {type: "cart", lines, total: S.cartTotal()}};
    },
    close_cart() { if (onShop() && S.ui.isCartOpen()) { S.ui.closeCart(); return {ok: true, meta: "Closed the cart."}; } return {ok: true, meta: "The cart isn't open."}; },
    save_item(a) { return S.save(pid(a.id).id); },
    unsave_item(a) { return S.unsave(pid(a.id).id); },
    view_saved() {
      const ps = S.saved();
      if (!ps.length) return {ok: true, message: "Your wishlist is empty. Tap ♡ on any product (here or in the shop) to save it."};
      return {ok: true, message: `You have ${ps.length} saved ${ps.length === 1 ? "item" : "items"}:`, products: ps.map(p => p.id),
        card: onShop() ? {type: "button", do: "run", tool: "browse", args: {saved: true, cat: "All", term: "", min: 0, max: 0}, label: "Show only saved items in the shop", ref: ref()} : shopLink("Open saved items in the shop", "browse", {saved: true})};
    },
    try_on(a) {
      const p = pid(a.id);
      if (!p.tryon) return {ok: false, message: `Virtual try-on isn't available for the ${p.name}.`};
      if (window.TRYON_STATUS === "offline") return {ok: false, message: "The virtual try-on service isn't running right now (it loads from localhost:8000), so I can't open it. Everything else in the shop still works."};
      if (!onShop()) return {ok: true, message: `Try-on opens from the ${p.name} in the shop.`, card: shopLink(`Go to the shop to try on the ${p.name}`, "try_on", {id: p.id})};
      S.ui.showProduct(p.id);
      return {ok: true, message: `Ready to try on the ${p.name}.`, card: {type: "button", do: "tryon", tool: "try_on", args: {id: p.id}, label: `✨ Open try-on for the ${p.name}`, ref: ref()}};
    },
    checkout() {
      if (!S.cartCount()) return {ok: false, message: "Your cart is empty. Add something first and then I can help you order."};
      return {ok: true, message: "Here's your order. Check your details, then send it:", card: {type: "order", ref: ref()}};
    },
    navigate(a) {
      const page = ["shop", "about", "contact"].includes(a.page) ? a.page : null;
      if (!page) throw new Error("I can't open that page.");
      if (page === PAGE) return {ok: true, meta: "You're already on this page."};
      return {ok: true, meta: `Opening the ${page === "shop" ? "shop" : page} page…`, go: PAGE_URL[page]};
    }
  };
  const CONFIRM_FIRST = new Set(["clear_cart", "checkout"]);   /* these only ever render a card; the change needs a click */
  function run(tool, args) {
    if (!Object.prototype.hasOwnProperty.call(TOOLS, tool)) return {ok: false, message: "I can't do that here."};
    try { return TOOLS[tool](args && typeof args === "object" && !Array.isArray(args) ? args : {}) || {ok: false, message: "That didn't work."}; }
    catch (e) { return {ok: false, message: e.message || "That didn't work."}; }
  }
  function report(results) {
    const lines = [], cards = [], products = [];
    let go = null;
    for (const r of results) {
      if (r.message) lines.push(r.ok ? r.message : "⚠ " + r.message);
      if (r.meta) lines.push(r.meta);
      if (r.card) cards.push(r.card);
      if (r.products) products.push(...r.products);
      if (r.go) go = r.go;
    }
    const tone = results.some(r => !r.ok) ? "warn" : results.every(r => r.meta && !r.message && !r.card) ? "note" : "";
    if (lines.length || cards.length || products.length) add({who: "bot", tone, text: lines.join("\n"), cards, products});
    if (go) { persist(); setTimeout(() => { location.href = go; }, 350); }
  }

  /* ---------------- talking to the server ---------------- */
  let busy = false, lastSent = {text: "", t: 0};
  const state = () => ({cart: Object.fromEntries(S.cartLines().map(l => [l.product.id, l.qty])), saved: S.saved().map(p => p.id), page: PAGE, tryon: window.TRYON_STATUS || "unknown"});
  function setBusy(on) {
    busy = on; panel.classList.toggle("sa-busy", on); $(".sa-send").disabled = on; status.textContent = on ? `${NAME} is typing…` : "Shopping assistant";
    const t = log.querySelector(".sa-typing");
    if (on && !t) { log.insertAdjacentHTML("beforeend", '<div class="sa-m sa-bot sa-typing" aria-label="Typing"><i></i><i></i><i></i></div>'); scrollLog(); }
    if (!on && t) t.remove();
  }
  async function ask(text) {
    text = String(text || "").replace(/\s+/g, " ").trim().slice(0, 500);
    if (!text || busy) return;
    if (text === lastSent.text && Date.now() - lastSent.t < 1500) return;   /* double click / double Enter */
    lastSent = {text, t: Date.now()};
    add({who: "user", text}); setSugs([]); setBusy(true);
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 20000);
    let data = null, err = "";
    try {
      const res = await fetch(API, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({sid: st.sid, text, state: state()}), signal: ctl.signal});
      data = await res.json().catch(() => null);
      if (!res.ok || !data) err = (data && data.error) || `The assistant had a problem (${res.status}). Please try again.`;
    } catch (e) {
      err = e.name === "AbortError" ? "The assistant took too long to answer. Please try again."
        : location.protocol === "file:" ? "The assistant needs the website server. Close this page and open the site with START-WEBSITE.bat."
        : "I can't reach the assistant server right now. Check that START-WEBSITE.bat is running, then try again.";
    } finally { clearTimeout(timer); setBusy(false); }
    if (err) { add({who: "bot", tone: "warn", text: err}); setSugs(["Try again: " + text.slice(0, 60)]); st.retry = text; persist(); return; }
    if (typeof data.sid === "string") st.sid = data.sid;
    const acts = Array.isArray(data.actions) ? data.actions.slice(0, 8) : [];
    const card = data.card && data.card.type === "compare" && Array.isArray(data.card.ids) && Array.isArray(data.card.rows) ? data.card : null;
    const products = Array.isArray(data.products) ? data.products.filter(S.find).slice(0, 8) : [];
    /* clear_cart is announced by the server with its own sentence; the confirm card carries the question */
    if (data.reply || products.length || card) add({who: "bot", text: String(data.reply || "").slice(0, 1500), products, cards: card ? [card] : []});
    report(acts.map(a => run(String(a && a.tool), a && a.args)));
    setSugs(Array.isArray(data.suggestions) ? data.suggestions.map(String) : []);
  }

  /* ---------------- clicks inside the panel ---------------- */
  panel.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b || !panel.contains(b)) return;
    const d = b.dataset;
    if (d.sa === "close") return setOpen(false);
    if (d.sa === "full") return setFull(!st.full);
    if (d.sa === "speak") { st.speak = !st.speak; if (!st.speak && TTS) TTS.cancel(); persist(); syncVoiceUI(); status.textContent = st.speak ? "Voice replies on" : "Voice replies off"; if (st.speak) speak("Voice replies are on."); return; }
    if (d.sa === "lang") { const i = LANGS.findIndex(l => l.code === st.lang); st.lang = LANGS[(i + 1) % LANGS.length].code; persist(); syncVoiceUI(); status.textContent = "Voice language: " + (st.lang === "ur-PK" ? "Urdu" : "English"); return; }
    if (d.sa === "mic") return listen();
    if (!d.do) return;
    if (d.do === "ask") { const q = d.q.startsWith("Try again: ") && st.retry ? st.retry : d.q; lastSent.text = ""; return ask(q); }
    if (d.do === "add") return report([run("add_to_cart", {id: Number(d.id), qty: 1})]);
    if (d.do === "save") { const id = Number(d.id); report([run(S.isSaved(id) ? "unsave_item" : "save_item", {id})]); return; }
    if (d.do === "opencart") { if (onShop()) { S.ui.openCart(); if (innerWidth < 900) setOpen(false, false); } return; }
    const [m, c] = d.ref ? findCard(d.ref) : [null, null];
    if (d.ref && (!c || c.done)) return;                     /* each confirmation works once */
    if (d.do === "cancel") { c.done = "Cancelled — nothing was changed."; rerender(m); return; }
    if (d.do === "confirm" && c.action === "clear_cart") { const r = S.clearCart(); c.done = r.ok ? "Done." : r.message; rerender(m); report([r]); return; }
    if (d.do === "goto") {
      const args = d.args ? JSON.parse(d.args) : {};
      if (d.tool && TOOLS[d.tool] && !CONFIRM_FIRST.has(d.tool)) st.pending = [{tool: d.tool, args}];
      if (c) { c.done = "Opening the shop…"; rerender(m); }
      persist(); location.href = PAGE_URL[d.page] || "index.html"; return;
    }
    if (d.do === "run") { c.done = "Done."; rerender(m); report([run(d.tool, d.args ? JSON.parse(d.args) : {})]); return; }
    if (d.do === "tryon") {
      const p = S.find(JSON.parse(d.args || "{}").id), btn = p && onShop() ? S.ui.tryOnButton(p.id) : null;
      if (!btn) { report([{ok: false, message: "I couldn't find the Try on button for that product on this page."}]); return; }
      c.done = window.TRYON_STATUS === "ready" ? `Opened the virtual try-on for the ${p.name}.` : `Pressed the Try on button for the ${p.name}. If nothing opens, the try-on service may be offline.`;
      rerender(m); setOpen(false, false); btn.click(); return;
    }
  });
  panel.addEventListener("submit", e => {
    e.preventDefault();
    const f = e.target;
    if (f.classList.contains("sa-form")) { const v = input.value; input.value = ""; autosize(); ask(v); return; }
    if (f.classList.contains("sa-order")) {
      const [m, c] = findCard(f.dataset.ref); if (!c || c.done) return;
      const val = n => f.elements.namedItem(n).value;
      const det = {name: val("name"), phone: val("phone"), address: val("address")};
      const errEl = f.querySelector(".sa-err"), bad = S.validateDetails(det);
      if (bad) { errEl.textContent = bad; errEl.hidden = false; return; }
      if (onShop()) S.ui.fillDetails(det); else S.setDetails(det);
      const r = S.placeOrder(det);                       /* opens WhatsApp from this click, so pop-up blockers allow it */
      if (!r.ok) { errEl.textContent = r.message; errEl.hidden = false; return; }
      c.done = r.message; rerender(m);
    }
  });
  const autosize = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 140) + "px"; };
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $(".sa-form").requestSubmit(); } });

  /* ---------------- voice input (from Project_ULTRA; Chrome / Edge) ---------------- */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null;
  $('[data-sa="mic"]').hidden = false;
  function listen() {
    if (!SR) { add({who: "bot", tone: "warn", text: "Voice input needs Google Chrome or Microsoft Edge. You can type your message instead."}); return; }
    if (rec) { rec.stop(); return; }
    if (TTS) TTS.cancel(); rec = new SR(); rec.lang = st.lang || "en-PK"; rec.interimResults = true; rec.maxAlternatives = 1;
    const mic = $('[data-sa="mic"]'); mic.classList.add("on"); status.textContent = "Listening…";
    rec.onresult = e => { const r = e.results[e.results.length - 1]; input.value = r[0].transcript; autosize(); if (r.isFinal) { const v = input.value; input.value = ""; autosize(); ask(v); } };
    rec.onerror = e => { if (e.error === "no-speech") status.textContent = "I did not hear anything. Tap the mic and try again."; if (e.error === "not-allowed") add({who: "bot", tone: "warn", text: "Microphone access was blocked. You can type your message instead."}); };
    rec.onend = () => { rec = null; mic.classList.remove("on"); if (!busy) status.textContent = "Shopping assistant"; };
    try { rec.start(); } catch (e) { rec = null; mic.classList.remove("on"); }
  }

  /* ---------------- keep chat cards in step with the shop ---------------- */
  S.on(() => {
    for (const el of log.querySelectorAll(".sa-heart")) {
      const on = S.isSaved(Number(el.dataset.id));
      el.classList.toggle("on", on); el.textContent = on ? "♥" : "♡"; el.setAttribute("aria-pressed", String(on));
    }
  });

  /* ---------------- start ---------------- */
  syncVoiceUI(); if (TTS) TTS.getVoices();
  log.innerHTML = st.log.map(msgHTML).join("");
  setSugs(st.sugs || []);
  if (st.open) { setOpen(true, false); if (st.full) setFull(true, false); }
  if (st.unread && !st.open) launch.querySelector(".sa-dot").hidden = false;
  const pending = Array.isArray(st.pending) ? st.pending.filter(a => a && TOOLS[a.tool] && !CONFIRM_FIRST.has(a.tool)) : [];
  st.pending = []; persist();
  if (pending.length && onShop()) setTimeout(() => report(pending.map(a => run(a.tool, a.args))), 150);
  window.MyStoreAssistant = {open: () => setOpen(true), close: () => setOpen(false), expand: () => { setOpen(true); setFull(true); }, ask, tools: Object.keys(TOOLS)};
})();
