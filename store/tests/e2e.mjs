// Browser end-to-end tests: the real website + real assistant server + installed Chrome/Edge (playwright-core).
// Run from the mystore folder:  cd tests && npm install && npm run e2e      (screenshots go to tests/screenshots/)
import {chromium} from "playwright-core";
import {spawn} from "node:child_process";
import {existsSync, mkdirSync} from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SHOTS = path.join(ROOT, "tests", "screenshots");
const PORT = 5599, BASE = `http://127.0.0.1:${PORT}`;
const BROWSERS = ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
let passed = 0, failed = 0;
const check = (name, ok, info = "") => { ok ? passed++ : failed++; console.log(`${ok ? "PASS" : "FAIL"} ${name}${ok ? "" : "  -> " + info}`); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* ---------- server ---------- */
const env = {...process.env, ASSISTANT_PORT: String(PORT), ASSISTANT_QUIET: "1", ASSISTANT_RATE_LIMIT: "200", ASSISTANT_RATE_LIMIT_IP: "400", GEMINI_API_KEY: "", OPENROUTER_API_KEY: "", ANTHROPIC_API_KEY: ""};
delete env.PYTHONHOME; delete env.PYTHONSTARTUP;
const py = process.platform === "win32" ? ["py", ["-3", "assistant/server.py"]] : ["python3", ["assistant/server.py"]];
const srv = spawn(py[0], py[1], {cwd: ROOT, env, stdio: ["ignore", "pipe", "pipe"]});
srv.stderr.on("data", d => process.stderr.write("[server] " + d));
for (let i = 0; i < 50; i++) { try { if ((await fetch(BASE + "/api/assistant/health")).ok) break; } catch { /* starting */ } await sleep(200); }

const exe = BROWSERS.find(existsSync);
if (!exe) { console.error("No Chrome/Edge found."); process.exit(2); }
const browser = await chromium.launch({executablePath: exe, headless: true});
mkdirSync(SHOTS, {recursive: true});

/* A stand-in for the external try-on widget (localhost:8000/widget.js): records which garment's Try on button was pressed. */
const WIDGET = `document.addEventListener("click", e => { const b = e.target.closest("[data-tryon-garment]"); if (b) window.__tryon = b.dataset.tryonGarment; });`;
async function newPage(opts = {}) {
  const ctx = await browser.newContext({viewport: opts.viewport || {width: 1366, height: 860}, colorScheme: opts.dark ? "dark" : "light", hasTouch: !!opts.mobile, isMobile: !!opts.mobile});
  await ctx.route("http://localhost:8000/**", r => opts.widget ? r.fulfill({contentType: "text/javascript", body: WIDGET}) : r.abort());
  const page = await ctx.newPage();
  page.errors = [];
  page.on("pageerror", e => page.errors.push(e.message));
  page.on("console", m => { if (m.type() === "error" && !/localhost:8000|ERR_FAILED|net::|status of 404/.test(m.text())) page.errors.push(m.text()); });
  page.on("response", r => { if (r.status() >= 400 && !r.url().endsWith("/images/backpack.jpg") && !r.url().startsWith("http://localhost:8000")) page.errors.push(`${r.status()} ${r.url()}`); });
  await page.addInitScript(() => { window.__opened = []; window.open = u => { window.__opened.push(u); return {}; }; });
  return page;
}
const botCount = p => p.locator(".sa-m.sa-bot:not(.sa-typing)").count();
async function ask(p, text) {
  const before = await botCount(p);
  await p.fill("#sa-in", text);
  await p.press("#sa-in", "Enter");
  await p.waitForFunction(n => document.querySelectorAll(".sa-m.sa-bot:not(.sa-typing)").length > n && !document.querySelector(".sa-busy"), before, {timeout: 10000});
  await sleep(120);
  return (await p.locator(".sa-m.sa-bot").allInnerTexts()).slice(before).join("\n");
}
const cnt = p => p.textContent("#cnt").then(Number);

try {
  /* ================= desktop: compact panel, expand, real store actions ================= */
  const p = await newPage({widget: true});
  await p.goto(BASE + "/");
  check("shop renders all 8 products", await p.locator("#grid .p").count() === 8);
  check("floating assistant button on the shop page", await p.locator(".sa-launch").isVisible());
  check("panel starts closed", await p.locator("#sa-panel").isHidden());
  await p.click(".sa-launch");
  await sleep(400);
  const box = await p.locator("#sa-panel").boundingBox();
  check("click opens a compact side panel (not full screen)", box.width <= 420 && box.height < 860 && box.x > 900, JSON.stringify(box));
  check("launcher reports expanded state", await p.getAttribute(".sa-launch", "aria-expanded") === "true");
  check("focus moves to the message box", await p.evaluate(() => document.activeElement.id) === "sa-in");
  check("greeting shown", (await p.textContent(".sa-log")).includes("I'm Sam"));
  await p.screenshot({path: path.join(SHOTS, "1-compact.png")});

  let t = await ask(p, "show me electronics under 4000");
  check("search reply from the real catalogue", /Wireless Earbuds.*3,499/.test(t), t);
  check("shop grid filtered by the assistant", await p.locator("#grid .p").count() === 1);
  check("price filter chip visible and synced", (await p.textContent("#chips")).includes("Up to Rs. 4,000"));
  check("category chip synced", await p.locator('#chips .chip.on[data-c="Electronics"]').count() === 1);

  t = await ask(p, "add 2 of them");
  check("add to cart via chat updates the real cart", await cnt(p) === 2, `cnt=${await cnt(p)} reply=${t}`);
  check("success message comes from the real result", /Added 2 × Wireless Earbuds/.test(t), t);
  check("cart persisted", await p.evaluate(() => localStorage.getItem("cart")) === '{"2":2}');

  const msgs = await p.locator(".sa-m").count();
  await p.click('[data-sa="full"]');
  let fb = await p.locator("#sa-panel").boundingBox();
  check("expand switches to full screen", fb.width === 1366 && fb.height === 860, JSON.stringify(fb));
  check("conversation kept after expanding", await p.locator(".sa-m").count() === msgs);
  await p.screenshot({path: path.join(SHOTS, "2-full.png")});
  await p.keyboard.press("Escape");
  fb = await p.locator("#sa-panel").boundingBox();
  check("Esc collapses back to the side panel", fb.width <= 420, JSON.stringify(fb));
  check("conversation kept after collapsing", await p.locator(".sa-m").count() === msgs);

  t = await ask(p, "compare the smart watch and the earbuds");
  check("compare renders a table", await p.locator(".sa-tbl table").count() === 1 && /1,500 cheaper/.test(t), t);

  t = await ask(p, "make it 3");
  check("change quantity by voice/text", await cnt(p) === 3, t);
  t = await ask(p, "remove the smart watch");
  check("removing an item not in the cart is refused honestly", /not in your cart/.test(t) && await cnt(p) === 3, t);

  t = await ask(p, "save the sunglasses to my wishlist");
  check("wishlist save updates the shop", await p.textContent("#savedcnt") === "1", t);

  t = await ask(p, "empty my cart");
  check("clearing the cart asks for confirmation first", await cnt(p) === 3 && await p.locator(".sa-danger").count() === 1, t);
  await p.click(".sa-danger");
  check("confirmed clear empties the cart", await cnt(p) === 0);
  check("a confirmation can't be used twice", await p.locator(".sa-danger").count() === 0);

  await ask(p, "add the t-shirt");
  await ask(p, "add the sunglasses");
  t = await ask(p, "checkout");
  check("checkout shows an order form, nothing sent yet", await p.locator(".sa-order").count() === 1 && (await p.evaluate(() => window.__opened.length)) === 0, t);
  await p.click(".sa-order .sa-go");
  check("order form validates details", (await p.textContent(".sa-order .sa-err")).includes("name, phone"));
  await p.fill('.sa-order [name="name"]', "Ali Khan");
  await p.fill('.sa-order [name="phone"]', "0300 1234567");
  await p.fill('.sa-order [name="address"]', "House 1, Street 2, Lahore");
  await p.click(".sa-order .sa-go");
  const url = await p.evaluate(() => window.__opened[0] || "");
  const text = decodeURIComponent(url.split("text=")[1] || "");
  check("confirmed order opens WhatsApp with the real cart", url.startsWith("https://wa.me/923001234567") && /Men's Cotton T-Shirt x1/.test(text) && /Sunglasses x1/.test(text) && /Total: Rs\. 3,098/.test(text), text);
  check("order details synced to the cart drawer form", await p.inputValue("#nm") === "Ali Khan");
  check("assistant doesn't claim the order was placed", (await p.textContent(".sa-log")).includes("Press send there"));

  t = await ask(p, "try on the t-shirt");
  check("try-on: a button to open the real try-on", await p.locator('[data-do="tryon"]').count() === 1, t);
  await p.click('[data-do="tryon"]');
  check("try-on presses the shop's own Try on button", await p.evaluate(() => window.__tryon) === "images/mens-tshirt.jpg");
  check("panel steps aside for the try-on", await p.locator("#sa-panel").isHidden());
  await p.click(".sa-launch");
  t = await ask(p, "try on the sunglasses");
  check("try-on refused for unsupported products", /isn't available/.test(t), t);

  // double send protection
  await p.fill("#sa-in", "what's in my cart");
  await Promise.all([p.press("#sa-in", "Enter"), p.click(".sa-send")]);
  await sleep(800);
  const userMsgs = await p.locator(".sa-m.sa-user").allInnerTexts();
  check("double submit sends only once", userMsgs.filter(x => x === "what's in my cart").length === 1, String(userMsgs.length));

  check("no JavaScript errors on the shop page", p.errors.length === 0, p.errors.join(" | "));

  /* ================= navigation keeps the conversation; actions work on other pages ================= */
  const before = await p.locator(".sa-m").count();
  t = await ask(p, "take me to the about page");
  await p.waitForURL("**/about.html");
  await p.waitForSelector("#sa-panel:not([hidden])");
  check("assistant opens itself on the next page with the same conversation", await p.locator(".sa-m").count() >= before);
  t = await ask(p, "add the smart watch");
  check("cart actions work from the About page", JSON.parse(await p.evaluate(() => localStorage.getItem("cart")))["1"] === 1, t);
  t = await ask(p, "show me bags");
  check("about page offers to open results in the shop", await p.locator('[data-do="goto"]').count() >= 1, t);
  await p.locator('[data-do="goto"]').last().click();
  await p.waitForURL(BASE + "/index.html");
  await p.waitForFunction(() => document.querySelectorAll("#grid .p").length === 2);
  check("shop opens with the assistant's filter applied", (await p.inputValue("#q")) === "bag");
  check("cart count on the shop includes the item added on About", await cnt(p) === 3);
  check("no JavaScript errors after navigating", p.errors.length === 0, p.errors.join(" | "));
  await p.context().close();

  /* ================= try-on service offline: honest message ================= */
  const q = await newPage({widget: false});
  await q.goto(BASE + "/");
  await q.waitForFunction(() => window.TRYON_STATUS === "offline");
  await q.click(".sa-launch");
  t = await ask(q, "try on the t-shirt");
  check("try-on offline is reported, not faked", /isn't running/.test(t), t);
  await q.route("**/api/assistant/chat", r => r.abort());
  t = await ask(q, "hello");
  check("server unreachable is reported clearly", /can't reach the assistant server/.test(t), t);
  await q.context().close();

  /* ================= mobile ================= */
  const m = await newPage({viewport: {width: 390, height: 844}, mobile: true, dark: true});
  await m.goto(BASE + "/");
  await m.click(".sa-launch");
  await sleep(400);                                        // let the open animation finish before measuring
  const mb = await m.locator("#sa-panel").boundingBox();
  check("mobile: compact panel is a bottom sheet, not full screen", mb.width === 390 && mb.height < 844 * 0.85 && mb.y > 100, JSON.stringify(mb));
  await ask(m, "what's on sale");
  check("mobile: product cards fit the screen", await m.evaluate(() => [...document.querySelectorAll(".sa-p")].every(e => e.getBoundingClientRect().right <= innerWidth)));
  await m.screenshot({path: path.join(SHOTS, "3-mobile-dark.png")});
  await m.click('[data-sa="full"]');
  const mf = await m.locator("#sa-panel").boundingBox();
  check("mobile: expand goes full screen", mf.width === 390 && mf.height === 844, JSON.stringify(mf));
  check("mobile: page never scrolls sideways", await m.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await m.click('[data-sa="close"]');
  check("close button closes the assistant", await m.locator("#sa-panel").isHidden());
  check("focus returns to the launcher", await m.evaluate(() => document.activeElement.classList.contains("sa-launch")));
  check("no JavaScript errors on mobile", m.errors.length === 0, m.errors.join(" | "));
  await m.context().close();

  /* ================= original shop features still work without the assistant ================= */
  const s = await newPage();
  await s.goto(BASE + "/");
  await s.click('#grid [data-id="1"]');
  await s.click('#grid [data-id="1"]');
  check("Add to cart button", await cnt(s) === 2);
  await s.click("#open");
  check("cart drawer opens", await s.locator("#drawer.on").count() === 1);
  await s.click('[data-p="1"]');
  check("cart + button", await cnt(s) === 3);
  await s.click('[data-m="1"]');
  check("cart − button", await cnt(s) === 2);
  await s.keyboard.press("Escape");
  check("Esc closes the cart drawer", await s.locator("#drawer.on").count() === 0);
  await s.fill("#q", "wat");
  check("typing in search filters", await s.locator("#grid .p").count() === 2);
  await s.fill("#q", "");
  await s.click('[data-c="Fashion"]');
  check("category chips", await s.locator("#grid .p").count() === 3);
  await s.selectOption("#sort", "asc");
  check("sort low to high", (await s.locator("#grid .p h3").allInnerTexts())[0] === "Men's Cotton T-Shirt");
  await s.click('#grid [data-view="4"]');
  check("product details dialog", await s.locator("#qv[open]").count() === 1 && (await s.textContent("#qv")).includes("21% off"));
  await s.keyboard.press("Escape");
  await s.click('#grid [data-fav="4"]');
  check("wishlist heart", await s.textContent("#savedcnt") === "1");
  await s.goto(BASE + "/contact.html");
  check("contact page details", (await s.textContent("#info")).includes("+92 300 1234567") && (await s.getAttribute("#wa", "href")) === "https://wa.me/923001234567");
  check("assistant available on the contact page", await s.locator(".sa-launch").isVisible());
  check("no JavaScript errors in the classic shop flow", s.errors.length === 0, s.errors.join(" | "));
  await s.context().close();
} catch (e) {
  failed++; console.error("FAIL (exception)", e);
} finally {
  await browser.close();
  srv.kill();
}
console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
