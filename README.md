# MyStore: E-commerce with AI Virtual Try-On and a Voice Shopping Assistant

Karachi, Pakistan · Contact: usaid.amdani22@gmail.com

A demo online shop (48 products, cash on delivery, WhatsApp ordering) with three connected features:

| Feature | What it does | Runs on |
|---|---|---|
| **Store** (`store/`) | Product catalogue, cart, wishlist, search, WhatsApp checkout, and an ML "similar products" engine (TF-IDF + cosine similarity, scikit-learn) | `http://localhost:5500` |
| **Shopping assistant "Sam"** (`shopping-assistant/`) | Chat assistant that searches, filters, compares, manages the cart and wishlist, opens try-on, and prepares the WhatsApp order. **Voice assistant:** speak with the mic (English or Urdu), and turn on the speaker icon to hear replies. Understands English, Roman Urdu and Urdu script. Works offline with built-in rules; cloud AI keys are optional | `http://localhost:8001` |
| **Virtual try-on** (`virtual-try-on/`) | "✨ Try on" button on clothing and eyewear products (`tryon: true` in `store/js/config.js`). Upload-photo mode (IDM-VTON on Hugging Face) with optional background removal, and live webcam mode (Decart, needs an API key: see [docs/DECART.md](docs/DECART.md)) | `http://localhost:8000` |

```
 Browser  ──►  Store            :5500   (pages, cart, recommendations API)
    │     ──►  Sam assistant    :8001   (chat API + chat widget)
    └─────►    Virtual try-on   :8000   (widget.js + try-on API)
```

## Quick start

```bash
git clone <this-repo-url>
cd ecommerce-tryon
pip install -r store/requirements.txt     # once (scikit-learn for recommendations)
```

- **Windows:** double-click `start-all.bat`
- **macOS / Linux:** `./start-all.sh`

Then open **http://localhost:5500** (use exactly this address, not `127.0.0.1`).

`start-all` also starts the virtual try-on service (first run installs its packages, a few minutes). Without it the shop and Sam still work and Sam says the try-on is offline.
**Full step-by-step guide: [docs/SETUP.md](docs/SETUP.md)** · **Decart key: [docs/DECART.md](docs/DECART.md)** · **GitHub: [docs/GITHUB.md](docs/GITHUB.md)** · **Demo video plan: [docs/DEMO-VIDEOS.md](docs/DEMO-VIDEOS.md)**

## Repository layout

```
store/               website + store server + ML recommender (port 5500)
shopping-assistant/  Sam: chat server + widget (port 8001)
virtual-try-on/      virtual try-on service, FastAPI (port 8000)
docs/                setup guide, demo video plan
scripts/             sync-catalog (keeps Sam's catalogue equal to the store's)
start-all.bat / .sh  one-command launchers
```

## Demo videos

| Video | Link |
|---|---|
| 1. Full walkthrough | _add link_ |
| 2. Virtual try-on | _add link_ |
| 3. Shopping assistant Sam | _add link_ |
| 4. Setup from scratch | _add link_ |

## Notes on voice and browsers
Voice input uses the browser's speech recognition, which works in **Google Chrome and Microsoft Edge** (needs internet). Spoken replies use the browser's built-in speech synthesis; an Urdu voice depends on what is installed on the device.

## Important notes
- IDM-VTON (photo try-on) is a free community model on Hugging Face; its licence may not allow commercial use and free quota is limited. Check before going live.

- `store/js/config.js` is the single source of truth for products, prices and store details. After editing it, run `scripts/sync-catalog.bat` (or `.sh`). `start-all` does this automatically.
- Never commit a real `.env` file (it is git-ignored). Copy `.env.example` to `.env` only on your own machine.
