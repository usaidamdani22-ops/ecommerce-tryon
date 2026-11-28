# 👕 AI Virtual Try-On (VS Code / Python)

Is app mein 2 cheezein hain:
1. **Live AI Try-On (Decart)** — camera chalu, movement ke saath real-time shirt fit (cloud AI, local GPU nahi chahiye).
2. **Camera se photo lo / photo upload → AI try-on** — ek photo par AI shirt ko asli tarah fit karke dikhata hai.

## 1) Setup (sirf pehli baar)

**Python 3.10 – 3.12 recommended.** Windows, Command Prompt mein:

```
cd /d D:\virtual_tryon
mkdir D:\tmp
set TMP=D:\tmp
set TEMP=D:\tmp
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install --no-cache-dir -r requirements.txt
```
> `opencv-python-headless` install **mat** karna (camera window nahi khulegi). Linux par: `sudo apt install python3-tk`

## 2) Chalana
```
cd /d D:\virtual_tryon
.venv\Scripts\activate
python app.py
```
(VS Code mein `F5` bhi chalta hai.)

**GUI mein:**
1. **Shirt photo upload** karo.
2. **Person photo upload** karo, ya **Camera se photo lo** dabao.
3. **Try-On chalao (AI fit)**. Result window mein har step ka tab hota hai (pose check, crop, shirt cutout, try-on results, final board). Sab `outputs\photo_<date_time>\` mein save hota hai.

**Gemini mode (bina card/quota, free):** GUI mein *Gemini mode* tick karo. App camera photo + shirt tayyar karke folder mein `person_final.jpg` aur `garment_final.jpg` bana deta hai. Phir result window mein **Gemini kholo** aur **Gemini prompt copy karo** dabao, dono photos upload karo (pehle person, phir shirt) aur prompt paste karo.

**Terminal se:**
```
python photo_cli.py --person me.jpg --shirt shirt.jpg
python photo_cli.py --capture --shirt shirt.jpg
python capture_cam.py
```

## 2b) Live AI Try-On (Decart) - real-time, movement ke saath
1. **platform.decart.ai** par sign up karo → **API Keys** mein key banao (`dct_...`). Naye accounts ko free credits milte hain.
2. App mein: shirt photo upload → **Decart API key** daalo → (optional) shirt ka English description, jaise `navy blue hoodie with white logo` → **Live AI Try-On (Decart)** dabao.
3. Terminal se: 
```
set DECART_API_KEY=dct_xxxx
python live_decart.py --shirt shirt.jpg --prompt "navy blue hoodie with white logo" --max-seconds 120
```
- Keys: `S` snapshot | `M` mirror | `P` chhota camera preview | `Q` band.
- **Paise/credits:** ~$0.02 per second (`--fast` = 2x, kam delay). Window mein elapsed time aur andaza dikhta hai. `--max-seconds` par session khud band ho jata hai.
- Shirt ki photo saaf aur plain background par ho, kam az kam 512x512 (app khud background hata ke reference banata hai).
- Aapki live video Decart ke cloud par jaati hai (local GPU ki zaroorat nahi, lekin achha internet chahiye, ~2-3 Mbps).
- Python 3.10+ chahiye. API key code mein save nahi hoti.

## 3) Camera capture kaise kaam karta hai (accuracy ke liye)
- Window mein **3:4 guide box** dikhta hai (jo hissa try-on ke liye crop hoga). Box ke andar sir se hips tak khade ho.
- Live check: poori body dikh rahi hai, seedha camera ki taraf, kandhe seedhe, haath kamar ke saamne nahi, roshni theek, na bahut paas na door. Problem ho to screen par likha aata hai.
- Sab sahi ho kar 1.5 second ruko → 3-2-1 countdown → **8 photos** leke **sabse sharp** photo chuni jati hai. Hil gaye to countdown cancel.
- Preview mirror hota hai, lekin save hone wali photo asli (unflipped) hoti hai.
- Keys: `SPACE` abhi photo | `A` auto on/off | `ENTER` photo use karo | `R` dobara | `Q` band.
- Camera 1080p try hota hai, na mile to 720p.

## 4) Behtar result ke tips
- Plain/fitted top pehne ho (dheeli hoodie ya bhaari kapde par kapda mask karna mushkil hota hai).
- Haath body se thoda door, plain background, achi roshni.
- Shirt photo flat aur saaf ho (kam az kam 768×768).
- Photo mein issue ho to app **HF quota kharch karne se pehle puchta hai**.

## 5) C: drive full ho to
Sab bhaari files `data_cache\` mein jaati hain, isliye project D: par rakho. Dusre folder ke liye `set TRYON_CACHE_DIR=D:\tryon_cache`. Purani files hatao: `rmdir /s /q "%USERPROFILE%\.rembg"` aur `pip cache purge`.

## 6) Internet / models
- Pehli baar download: MediaPipe pose model (`models\`), U²-Net (`data_cache\rembg\`).
- Try-on **free Hugging Face Spaces** par chalta hai (IDM-VTON). Free quota limited hai: bina token ~2 min/din GPU, free token ke saath thoda zyada. Optional token GUI mein ya `HF_TOKEN` env variable mein.
- Dono fail hon to `gemini_inputs.zip` ban jata hai (Gemini app mein upload karne ke liye).
- IDM-VTON ka licence non-commercial hai.
- Photo try-on mein person + shirt images HF Spaces ko bheji jaati hain. Camera capture sirf aapke PC par hota hai.

## Folder structure
```
app.py                  GUI (Tkinter)
live_decart.py          live AI try-on (Decart)
tryon_core/decart_live.py   Decart realtime session
capture_cam.py          guided camera capture
photo_cli.py            terminal se try-on
tryon_core/capture.py   capture logic (guidance, countdown, burst)
tryon_core/photo_pipeline.py   quality check, crop, shirt cutout, HF models, board
tryon_core/garment.py   shirt cutout (rembg)
tryon_core/pose.py, utils.py, config.py, __init__.py
```
