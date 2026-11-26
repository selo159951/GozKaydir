"""Ayar penceresi (tkinter, ek paket yok). Degisiklikler aninda uygulanir ve ayarlar.json'a kaydedilir."""
import tkinter as tk
from tkinter import ttk

from config import Settings

SLIDERS = [
    # (alan, baslik, aciklama, birim)
    ("sensitivity", "Kırpma hassasiyeti",
     "Küçük değer = daha hassas (yanlış tetikleme artar). Büyük = gözü daha sıkı kapatman gerekir.", ""),
    ("double_window", "Çift kırpma aralığı",
     "İki kırpma arasında en fazla bu kadar süre olabilir.", " sn"),
    ("max_blink", "En uzun kırpma",
     "Bundan uzun göz kapama kırpma sayılmaz (dinlenme, esneme).", " sn"),
    ("wink_hold", "Tek göz kırpma süresi",
     "Önceki videoya dönmek için tek gözü bu kadar kapalı tut.", " sn"),
    ("cooldown", "Bekleme süresi",
     "İki kaydırma arasında en az bu kadar süre geçer.", " sn"),
]

CHECKS = [
    ("wink", "Tek göz kırpınca önceki videoya dön"),
    ("auto_adapt", "Otomatik uyum (ışık/yorgunluk değişince kendini ayarlasın)"),
    ("beep", "Kaydırınca bip sesi"),
    ("preview", "Kamera önizlemesini göster"),
]


class SettingsWindow:
    def __init__(self, root, settings: Settings, engine):
        self.root = root
        self.s = settings
        self.engine = engine
        self.win = None
        self.vars = {}
        self._save_job = None

    # --- dışarıdan
    def open(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return
        self._build()

    def refresh(self):
        """Ayarlar başka yerden (tepsi menüsü, önizleme kapatma) değişince pencereyi güncelle."""
        if self.win is None or not self.win.winfo_exists():
            return
        for name, var in self.vars.items():
            val = getattr(self.s, name)
            if var.get() != val:
                var.set(val)

    # --- iç
    def _build(self):
        w = self.win = tk.Toplevel(self.root)
        w.title("GozKaydir - Ayarlar")
        w.resizable(False, False)
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", self._close)
        frm = ttk.Frame(w, padding=14)
        frm.grid(sticky="nsew")
        row = 0

        ttk.Label(frm, text="Kaydırma yöntemi", font=("Segoe UI", 10, "bold")).grid(row=row, column=0, sticky="w")
        row += 1
        mode = self.vars["mode"] = tk.StringVar(value=self.s.mode)
        ttk.Radiobutton(frm, text="Aşağı/Yukarı ok tuşu (tarayıcı penceresi odakta olmalı)", value="key",
                        variable=mode, command=self._changed).grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1
        ttk.Radiobutton(frm, text="Fare tekerleği (fare imleci videonun üstünde olmalı)", value="wheel",
                        variable=mode, command=self._changed).grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1
        ttk.Separator(frm).grid(row=row, column=0, columnspan=3, sticky="ew", pady=10)
        row += 1

        for name, title, help_text, unit in SLIDERS:
            lo, hi, step = Settings.RANGES[name]
            var = self.vars[name] = tk.DoubleVar(value=getattr(self.s, name))
            ttk.Label(frm, text=title, font=("Segoe UI", 10, "bold")).grid(row=row, column=0, sticky="w")
            val_lbl = ttk.Label(frm, width=8, anchor="e")
            val_lbl.grid(row=row, column=2, sticky="e")

            def on_move(_=None, var=var, lbl=val_lbl, step=step, unit=unit):
                v = round(round(var.get() / step) * step, 2)
                if abs(var.get() - v) > 1e-9:
                    var.set(v)
                lbl.config(text=f"{v:.2f}{unit}")
                self._changed()

            scale = ttk.Scale(frm, from_=lo, to=hi, variable=var, length=300, command=on_move)
            scale.grid(row=row, column=1, sticky="ew", padx=8)
            val_lbl.config(text=f"{var.get():.2f}{unit}")
            var.trace_add("write", lambda *_, var=var, lbl=val_lbl, unit=unit:
                          lbl.config(text=f"{var.get():.2f}{unit}"))
            row += 1
            ttk.Label(frm, text=help_text, foreground="#666", wraplength=470).grid(
                row=row, column=0, columnspan=3, sticky="w", pady=(0, 8))
            row += 1

        ttk.Separator(frm).grid(row=row, column=0, columnspan=3, sticky="ew", pady=6)
        row += 1
        for name, title in CHECKS:
            var = self.vars[name] = tk.BooleanVar(value=getattr(self.s, name))
            ttk.Checkbutton(frm, text=title, variable=var, command=self._changed).grid(
                row=row, column=0, columnspan=3, sticky="w")
            row += 1

        ttk.Separator(frm).grid(row=row, column=0, columnspan=3, sticky="ew", pady=10)
        row += 1
        self.status = ttk.Label(frm, foreground="#444")
        self.status.grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1
        btns = ttk.Frame(frm)
        btns.grid(row=row, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Yeniden kalibre et", command=self.engine.recalibrate).pack(side="left", padx=4)
        ttk.Button(btns, text="Varsayılanlar", command=self._defaults).pack(side="left", padx=4)
        ttk.Button(btns, text="Kapat", command=self._close).pack(side="left", padx=4)
        self._tick()

    def _changed(self):
        for name, var in self.vars.items():
            setattr(self.s, name, var.get())
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(400, self._save)  # kaydırırken diski yorma

    def _save(self):
        self._save_job = None
        self.s.save()

    def _defaults(self):
        self.s.reset()
        self.s.save()
        self.refresh()

    def _tick(self):
        """Canlı durum satırı: motor durumu ve açık-göz tabanı."""
        if self.win is None or not self.win.winfo_exists():
            return
        g = self.engine.gesture
        self.status.config(text=f"Durum: {self.engine.state_text}   |   Kaydırma sayısı: {self.engine.count}   |   "
                                f"Açık göz tabanı: L={g.base[0]:.2f} R={g.base[1]:.2f}   "
                                f"Eşik: L={g.close_th[0]:.2f} R={g.close_th[1]:.2f}")
        self.win.after(300, self._tick)

    def _close(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
            self._save()
        self.win.destroy()
        self.win = None
