# Demo video plan

Record 4 short screen recordings (1080p, with your voice or captions) and link them in the main `README.md`.
Do **not** commit the video files to Git (GitHub blocks files over 100 MB): upload to YouTube (unlisted) or Google Drive and paste the links.

## Before recording (2 minutes)
- [ ] All three services running (`start-all`), shop open at http://localhost:5500, checks in `SETUP.md` 5b pass
- [ ] Browser: clean window, zoom 100%, bookmarks bar hidden, no personal tabs or notifications
- [ ] Camera allowed for localhost (if try-on uses the webcam), good front lighting, plain background
- [ ] Cart and wishlist empty; test every sentence you will type to Sam once beforehand
- [ ] Use full product names in chat (e.g. "Aviator Sunglasses"), since short names like "Sunglasses" match several products and Sam will ask which one

## How to record
- **Windows:** Xbox Game Bar (`Win + Alt + R`) or OBS Studio (free). **macOS:** `Cmd + Shift + 5`.
- Record the browser window only; keep each video under 3 minutes.

## Video 1 — Full walkthrough (about 2.5 min)
1. Home page, scroll through categories and prices (15 s)
2. Search "hoodie", open a product, show the 4 similar products from the recommendation engine (25 s)
3. Press **✨ Try on**, show the result (40 s)
4. Ask Sam: "add it to my cart", open the cart (25 s)
5. Fill name, phone, address, press **Place order on WhatsApp**, show the prepared message (30 s)

## Video 2 — Virtual try-on (about 2 min)
1. Show a product with the ✨ Try on button and one without (accessory like a wallet has none) (15 s)
2. Try a men's item, then a women's item (gender-specific) (45 s)
3. Try sunglasses (eyewear) (30 s)
4. Say what to do if it shows offline: start the service on port 8000 (10 s)

## Video 3 — Shopping assistant Sam, with voice (about 2.5 min)
Start by tapping the 🔊 icon (spoken replies on) and the mic: say "show running shoes under 5000". Switch the EN / اردو button to show Urdu voice. Use Chrome or Edge.
Type these in order (rehearse first):
1. "show running shoes under 5000"
2. "compare the Smart Watch and the Rose Gold Watch"
3. "add the Smart Watch to my cart" → "make it 2"
4. "mujhe sasta joota dikhao" (Roman Urdu)
5. "contact number kya hai"
6. "try on the Aviator Sunglasses"
7. "checkout" → show that it asks for confirmation

## Video 4 — Setup from scratch (about 3 min)
Follow `SETUP.md` on a clean machine or folder: clone → `pip install -r store/requirements.txt` → `start-all` → open http://localhost:5500 → show the checklist in 5b turning green. Mention that the try-on installs its packages on first start (a few minutes).

## Checklist before sharing
- [ ] No API keys, passwords or personal phone numbers visible on screen (the store config contains a WhatsApp number)
- [ ] Links added to `README.md`
