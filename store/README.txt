NOTE: The shopping assistant (Sam) now runs from ../shopping-assistant on port 8001. See ../docs/SETUP.md for the full guide.

HOW TO START THE WEBSITE (VS Code terminal)
1. VS Code mein "mystore" folder kholein.
2. Terminal > New Terminal kholein (PowerShell).
3. Scikit-learn dependency install karein (sirf pehli dafa):

     py -3 -m pip install -r requirements.txt

4. Python server start karein:

     $env:PYTHONHOME=""
     py -3 assistant\\server.py

5. Browser mein kholein: http://localhost:5500
   Website, Sam aur Python recommendation API isi server par chalenge.
6. Band karne ke liye terminal mein Ctrl + C dabayein.

Note: Command Prompt mein `$env:PYTHONHOME=""` ki jagah `set PYTHONHOME=` likhein.
Asaan tareeqa: START-WEBSITE.bat par double-click karein. It checks for Scikit-learn and attempts to install it if needed.

MY STORE - setup
1. images/ folder mein product photos daalein (images/IMAGES-LIST.txt dekhein).
2. js/config.js mein WHATSAPP number, STORE details aur PRODUCTS badlein.
3. START-WEBSITE.bat par double-click karein: website + chatbot (Sam) http://localhost:5500 par khul jayenge.
   (Python 3.9+ aur requirements.txt ki dependency chahiye.) Online karne ke liye poora folder hosting par upload karein.
Naya product: js/config.js mein PRODUCTS ki ek line copy karke badal dein. Chatbot khud naya product pehchan leta hai.

CHATBOT (Sam)
- Har page par neeche daayein (right) taraf chat button. Click = chhota side panel, ⤢ = full screen, × ya Esc = band.
- Sam shop ke asli functions chalata hai: search, category, price range, sort, product details, compare, cart (add /
  quantity / remove / empty), wishlist (Saved), virtual try-on, pages par le jana, aur WhatsApp order tayyar karna.
- Cart khaali karna aur order bhejna hamesha aapke click (confirm) ke baad hi hota hai. Order WhatsApp par "send" dabane se jata hai.
- Customer Roman Urdu bhi likh sakta hai ("mujhe sasta joota dikhao", "5000 se kam electronics").
- Customer ke words jo product names mein nahi (jaise "earphones", "shades"): js/synonyms.js mein add karein.
- Optional AI phrasing: assistant/.env.example ko assistant/.env mein copy karke GEMINI_API_KEY likhein. Key ke baghair bhi sab kaam karta hai.
- Chatbot ke liye website ko START-WEBSITE.bat (assistant/server.py) se chalana zaruri hai. Sirf HTML hosting par shop chalegi,
  lekin chatbot "offline" dikhayega; tab assistant/server.py kisi Python server par chalayein, js/config.js mein ASSISTANT.api
  mein uska address likhein aur assistant/.env mein ASSISTANT_ALLOWED_ORIGINS mein shop ka address.
- Virtual try-on alag service hai (http://localhost:8000/widget.js). Woh band ho to Sam saaf bata deta hai.

Files
  index.html / about.html / contact.html   pages
  js/config.js         store settings + products (yahi badlein)
  js/synonyms.js       search words (shop search + Sam dono)
  js/store-core.js     cart, wishlist, search, order logic (har page)
  js/app.js            shop page
  js/assistant.js      chat widget + Sam ke allowed actions
  css/style.css, css/assistant.css
  assistant/           Sam ka server (Python, sirf standard library): server.py, brain.py, nlu.py, catalog.py, llm.py
  tests/               automated tests
  Project_ULTRA/       purana source; website ab is par depend nahi karti (chahein to hata sakte hain)

Tests (developer)
  py -3 -m unittest discover -s assistant/tests      Python: catalogue, language, actions, safety, server
  node --test                                        JavaScript: cart / wishlist / search / order + search parity
  cd tests && npm install && npm run e2e             real browser (Chrome/Edge): chatbot + shop end-to-end

AI/ML PRODUCT RECOMMENDATIONS
- Click a product image or product name to open its details. Below the selected product, the shop displays four related products.
- Recommendation engine Python file `recommender.py` mein hai. It uses Scikit-learn `TfidfVectorizer` and `cosine_similarity` for content-based product recommendations.
- Product name, category, tags and description are the model input. When a customer opens a product, the website calls `/api/recommendations` and displays the top four similar products in the same product-details dialog.
- This is a content-based ML/NLP recommendation algorithm; it is not a neural network and does not learn from customer clicks, purchases or ratings.
- Add accurate `tags` and `desc` values to products in `js/config.js` to improve recommendation quality.
- Install dependency with `py -3 -m pip install -r requirements.txt`. `START-WEBSITE.bat` also checks and attempts to install it automatically.
- The catalogue contains 48 products. Product names, prices, categories, IDs and existing product photos are retained; product image paths were aligned to the actual image filenames in `images/` where the config filename did not match.
- Try-on buttons are enabled for clothing items and eyewear entries. Actual try-on results still depend on what the separately running try-on service at localhost:8000 supports.
- The existing external service URLs for Virtual Try-On (localhost:8000) and Sam (localhost:8001) have been left unchanged. Keep those two services running separately as before; this ZIP contains the MyStore website and the Sam Python website/API code, not the separate 8000/8001 widget service deployments.
