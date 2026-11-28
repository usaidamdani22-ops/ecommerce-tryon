"""AI Virtual Try-On - desktop app (Tkinter).   Chalane ke liye:  python app.py"""
import os, sys, subprocess, threading, queue, webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from PIL import Image, ImageTk

from tryon_core.config import OUTPUT_DIR

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_TYPES = [("Images", "*.jpg *.jpeg *.png *.webp *.bmp"), ("All files", "*.*")]


def open_path(p):
    p = str(p)
    if sys.platform.startswith("win"): os.startfile(p)
    elif sys.platform == "darwin":     subprocess.Popen(["open", p])
    else:                              subprocess.Popen(["xdg-open", p])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AI Virtual Try-On")
        self.geometry("940x820")
        self.person_path = tk.StringVar()
        self.shirt_path = tk.StringVar()
        self.use_cutout = tk.BooleanVar(value=True)
        self.auto_run = tk.BooleanVar(value=True)
        self.gemini_only = tk.BooleanVar(value=False)
        self.camera_idx = tk.IntVar(value=0)
        self.hf_token = tk.StringVar(value=os.environ.get("HF_TOKEN", ""))
        self.decart_key = tk.StringVar(value=os.environ.get("DECART_API_KEY", ""))
        self.garment_desc = tk.StringVar()
        self.max_seconds = tk.IntVar(value=120)
        self.live_proc = None
        self.q = queue.Queue()
        self.thumbs = {}
        self.cap_proc = None
        self._build()
        self.after(100, self._poll)

    # ------------------------------------------------------------ UI
    def _build(self):
        pad = {"padx": 10, "pady": 6}
        top = ttk.Frame(self); top.pack(fill="x", **pad)

        self.person_thumb = tk.Label(top, text="Person photo", width=22, height=11, bg="#eee")
        self.shirt_thumb = tk.Label(top, text="Shirt photo", width=22, height=11, bg="#eee")
        self.person_thumb.grid(row=0, column=0, padx=8); self.shirt_thumb.grid(row=0, column=2, padx=8)

        pf = ttk.Frame(top); pf.grid(row=1, column=0, sticky="ew")
        ttk.Button(pf, text="Person photo upload...", command=lambda: self._pick("person")).pack(fill="x")
        ttk.Button(pf, text="Camera se photo lo", command=self.capture).pack(fill="x", pady=(4, 0))
        sf = ttk.Frame(top); sf.grid(row=1, column=2, sticky="ew")
        ttk.Button(sf, text="Shirt photo upload...", command=lambda: self._pick("shirt")).pack(fill="x")

        opt = ttk.LabelFrame(top, text="Settings"); opt.grid(row=0, column=1, rowspan=2, padx=12, sticky="ns")
        ttk.Checkbutton(opt, text="Shirt ka background hatao", variable=self.use_cutout).pack(anchor="w", padx=8, pady=3)
        ttk.Checkbutton(opt, text="Camera photo ke baad seedha try-on", variable=self.auto_run).pack(anchor="w", padx=8, pady=3)
        ttk.Checkbutton(opt, text="Gemini mode (HF skip, sirf photos taiyar)", variable=self.gemini_only).pack(anchor="w", padx=8, pady=3)
        r2 = ttk.Frame(opt); r2.pack(anchor="w", padx=8, pady=3)
        ttk.Label(r2, text="Camera no.:").pack(side="left")
        ttk.Spinbox(r2, from_=0, to=5, textvariable=self.camera_idx, width=4).pack(side="left", padx=4)
        r3 = ttk.Frame(opt); r3.pack(anchor="w", padx=8, pady=3)
        ttk.Label(r3, text="HF token (optional):").pack(side="left")
        ttk.Entry(r3, textvariable=self.hf_token, width=18, show="*").pack(side="left", padx=4)

        dec = ttk.LabelFrame(self, text="Live AI Try-On (Decart) - camera + movement ke saath real-time fit")
        dec.pack(fill="x", padx=10, pady=(0, 4))
        d1 = ttk.Frame(dec); d1.pack(fill="x", padx=8, pady=3)
        ttk.Label(d1, text="Decart API key:").pack(side="left")
        ttk.Entry(d1, textvariable=self.decart_key, width=26, show="*").pack(side="left", padx=4)
        ttk.Label(d1, text="Max seconds:").pack(side="left", padx=(12, 0))
        ttk.Spinbox(d1, from_=15, to=900, increment=15, textvariable=self.max_seconds, width=5).pack(side="left", padx=4)
        d2 = ttk.Frame(dec); d2.pack(fill="x", padx=8, pady=3)
        ttk.Label(d2, text="Shirt description (English, optional):").pack(side="left")
        ttk.Entry(d2, textvariable=self.garment_desc, width=44).pack(side="left", padx=4)
        ttk.Label(dec, text="Har second par credits/paise katte hain (~$0.02/sec). Session max seconds par khud band ho jata hai.",
                  foreground="#666").pack(anchor="w", padx=8, pady=(0, 4))

        btns = ttk.Frame(self); btns.pack(fill="x", **pad)
        self.photo_btn = ttk.Button(btns, text="Try-On chalao (AI fit)", command=self.run_photo)
        self.photo_btn.pack(side="left", expand=True, fill="x", padx=4, ipady=8)
        ttk.Button(btns, text="Live AI Try-On (Decart)", command=self.run_live).pack(side="left", expand=True, fill="x", padx=4, ipady=8)
        ttk.Button(btns, text="Outputs folder", command=lambda: open_path(OUTPUT_DIR)).pack(side="left", padx=4, ipady=8)

        self.log_box = scrolledtext.ScrolledText(self, height=16, state="disabled", font=("Consolas", 10))
        self.log_box.pack(fill="both", expand=True, **pad)
        self.log("1) Shirt photo upload karo  2) Person photo upload karo YA 'Camera se photo lo'  3) Try-On chalao.\n"
                 "Best result: seedha khade ho, plain/fitted top, haath body se thoda door, achi roshni.")

    def _set_image(self, which, path):
        (self.person_path if which == "person" else self.shirt_path).set(path)
        im = Image.open(path); im.thumbnail((170, 190))
        tkim = ImageTk.PhotoImage(im); self.thumbs[which] = tkim
        lbl = self.person_thumb if which == "person" else self.shirt_thumb
        lbl.config(image=tkim, text="", width=170, height=190)

    def _pick(self, which):
        p = filedialog.askopenfilename(title="Photo chuno", filetypes=IMG_TYPES)
        if p: self._set_image(which, p)

    def log(self, msg):
        self.log_box.config(state="normal"); self.log_box.insert("end", str(msg) + "\n")
        self.log_box.see("end"); self.log_box.config(state="disabled")

    # ------------------------------------------------------------ camera capture
    def capture(self):
        if self.cap_proc and self.cap_proc.poll() is None:
            return messagebox.showinfo("Camera chal raha hai", "Capture window pehle se khula hai.")
        cmd = [sys.executable, os.path.join(ROOT_DIR, "capture_cam.py"), "--camera", str(self.camera_idx.get())]
        self.log("\n=== Camera capture shuru (pehli baar pose model download hoga) ===")
        self.cap_proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, bufsize=1)
        threading.Thread(target=self._cap_reader, daemon=True).start()

    def _cap_reader(self):
        for line in self.cap_proc.stdout:
            line = line.rstrip()
            if line.startswith("CAPTURED:"):
                self.q.put(("captured", line[len("CAPTURED:"):]))
            else:
                self.q.put(("log", line))

    # ------------------------------------------------------------ live AI (Decart)
    def run_live(self):
        if not self.shirt_path.get():
            return messagebox.showwarning("Shirt missing", "Live try-on ke liye pehle shirt ki photo upload karo.")
        if not self.decart_key.get().strip():
            return messagebox.showwarning("API key missing", "Decart API key daalo (platform.decart.ai se free key banao).")
        if self.live_proc and self.live_proc.poll() is None:
            return messagebox.showinfo("Live chal raha hai", "Live window pehle se khula hai.")
        cmd = [sys.executable, os.path.join(ROOT_DIR, "live_decart.py"), "--shirt", self.shirt_path.get(),
               "--camera", str(self.camera_idx.get()), "--max-seconds", str(self.max_seconds.get())]
        if self.garment_desc.get().strip():
            cmd += ["--prompt", self.garment_desc.get().strip()]
        if not self.use_cutout.get():
            cmd.append("--no-cutout")
        env = dict(os.environ, DECART_API_KEY=self.decart_key.get().strip())    # key command line mein nahi jaati
        self.log("\n=== Live AI Try-On shuru (connect hone mein kuch second lagte hain) ===")
        self.live_proc = subprocess.Popen(cmd, cwd=ROOT_DIR, env=env, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._live_reader, daemon=True).start()

    def _live_reader(self):
        for line in self.live_proc.stdout:
            self.q.put(("log", line.rstrip()))
        self.q.put(("log", "Live session band ho gaya."))

    # ------------------------------------------------------------ photo try-on
    def run_photo(self):
        if not self.person_path.get() or not self.shirt_path.get():
            return messagebox.showwarning("Photo missing", "Pehle person (upload ya camera) aur shirt dono ki photo chuno.")
        self.photo_btn.config(state="disabled")
        self.log("\n=== Try-On shuru ===")
        args = (self.person_path.get(), self.shirt_path.get(), self.use_cutout.get(),
                self.hf_token.get().strip() or None, self.gemini_only.get())
        threading.Thread(target=self._photo_worker, args=args, daemon=True).start()

    def _ask_continue(self, issues):
        """Worker thread se call hota hai; main thread mein dialog dikha ke jawab ka intezar karta hai."""
        holder = {"ev": threading.Event(), "ans": False}
        self.q.put(("ask", ("Photo mein ye problems hain:\n\n- " + "\n- ".join(issues) +
                            "\n\nResult kharab aa sakta hai. Phir bhi continue karein?", holder)))
        holder["ev"].wait()
        return holder["ans"]

    def _photo_worker(self, person, shirt, cutout, token, gemini_only=False):
        try:
            from tryon_core.photo_pipeline import run_photo_tryon   # heavy import, thread mein
            res = run_photo_tryon(person, shirt, use_cutout=cutout, hf_token=token,
                                  providers=() if gemini_only else ("IDM-VTON",),
                                  log=lambda m: self.q.put(("log", m)), confirm=self._ask_continue)
            self.q.put(("done", res))
        except Exception as e:
            self.q.put(("error", f"{type(e).__name__}: {e}"))

    def _show_result(self, res):
        win = tk.Toplevel(self); win.title("Try-On Result - " + str(res["out_dir"]))
        maxw, maxh = min(1400, self.winfo_screenwidth() - 80), min(780, self.winfo_screenheight() - 200)
        nb = ttk.Notebook(win); nb.pack(fill="both", expand=True, padx=8, pady=8)
        win._imgs = []
        for title, pil in res["steps"][::-1][:1] + res["steps"][:-1]:     # Final board pehle tab mein
            im = pil.copy(); im.thumbnail((maxw, maxh))
            tkim = ImageTk.PhotoImage(im); win._imgs.append(tkim)
            fr = ttk.Frame(nb); tk.Label(fr, image=tkim).pack(padx=6, pady=6)
            nb.add(fr, text=title)
        if res.get("fallback_zip"):
            from tryon_core.photo_pipeline import GEMINI_PROMPT
            bar = ttk.Frame(win); bar.pack(pady=(0, 6))
            def copy_prompt():
                self.clipboard_clear(); self.clipboard_append(GEMINI_PROMPT); self.update()
                messagebox.showinfo("Copy ho gaya", "Prompt copy ho gaya. Gemini mein paste karo.")
            ttk.Button(bar, text="Gemini prompt copy karo", command=copy_prompt).pack(side="left", padx=6)
            ttk.Button(bar, text="Gemini kholo", command=lambda: webbrowser.open("https://gemini.google.com")).pack(side="left", padx=6)
        ttk.Button(win, text="Folder kholo: " + str(res["out_dir"]), command=lambda: open_path(res["out_dir"])).pack(pady=(0, 10))
        open_path(res["out_dir"])

    # ------------------------------------------------------------ queue
    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log": self.log(payload)
                elif kind == "captured":
                    self.log("Photo mil gayi: " + payload)
                    self._set_image("person", payload)
                    if self.auto_run.get() and self.shirt_path.get():
                        self.run_photo()
                    elif self.auto_run.get():
                        self.log("Shirt photo upload karo, phir 'Try-On chalao' dabao.")
                elif kind == "ask":
                    text, holder = payload
                    holder["ans"] = messagebox.askyesno("Photo quality", text)
                    holder["ev"].set()
                elif kind == "done":
                    self.photo_btn.config(state="normal")
                    if payload is not None: self._show_result(payload)
                elif kind == "error":
                    self.photo_btn.config(state="normal"); self.log("ERROR: " + payload)
                    messagebox.showerror("Error", payload)
        except queue.Empty:
            pass
        self.after(100, self._poll)


if __name__ == "__main__":
    App().mainloop()
