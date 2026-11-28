# AI Shopping Voice Assistant — same MyStore assistant UI

This package keeps the **original MyStore assistant frontend and backend logic** instead of the simplified sample widget. It is configured to run its API/widget service on port **8001**, leaving MyStore on **5500** and Virtual Try-On on **8000**.

## 1. Start the assistant service

Run `server/run.bat` on Windows. Keep its terminal open. Verify:

- `http://localhost:8001/api/assistant/health`
- `http://localhost:8001/widget/assistant.js`
- `http://localhost:8001/widget/assistant.css`

The health endpoint should report `ok: true` and the product count.

## 2. Connect to the original MyStore website

On MyStore's `index.html`, keep the normal shop scripts in their original order:

```html
<script src="js/config.js"></script>
<script src="js/synonyms.js"></script>
<script src="js/store-core.js"></script>
<script src="js/app.js"></script>
```

The old assistant references can stay removed. Add the stylesheet in `<head>` (keep `css/style.css` too):

```html
<link rel="stylesheet" href="http://localhost:8001/widget/assistant.css">
```

Add this script **after** `js/app.js` and before `</body>`:

```html
<script src="http://localhost:8001/widget/assistant.js" data-api="http://localhost:8001" data-name="Sam"></script>
```

Do not load `js/assistant.js` at the same time; that would create two assistants.

## Important

- Open MyStore using exactly `http://localhost:5500` so the allowed CORS origin matches.
- Keep the MyStore server on 5500 and Virtual Try-On on 8000.
- This reproduces the existing assistant's store actions only on a page that provides the MyStore adapter (`window.MyStore`) and the matching product IDs/images. A different shop needs a separate adapter for its product, cart, wishlist, and try-on APIs.
- `js/config.js` and `js/synonyms.js` now match the updated MyStore catalogue: all 48 products (the original 18 plus 30 additions), with the same product IDs, names, categories, prices and image filenames. Sam reads these files directly, so its search, product details, recommendations/suggestions and cart actions can refer to the expanded catalogue. If you change products/prices in MyStore, copy the same updated files into this package's `js` folder too.
- Optional cloud provider keys belong in `server/.env` (copy from `.env.example`). Built-in rule-based search/actions work without keys.


## Updated catalogue

Sam has been updated to the 48-product MyStore catalogue. Keep `js/config.js` and `js/synonyms.js` in this package synchronized with the website whenever products, prices, IDs or search synonyms change. Product photos should use the exact filenames in `js/config.js` and be placed in the MyStore `images/` folder; the assistant product cards use those catalogue image paths.
