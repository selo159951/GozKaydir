"""
GozKaydir - Kamera ile göz kırpma algılayarak Shorts / Reels / TikTok kaydırma (Windows)

Hareketler:
  * Peş peşe 2 kez göz kırp       -> sonraki video (Aşağı ok / fare tekerleği)
  * Tek göz kırp (wink) ~0.35 sn  -> önceki video  (Yukarı ok)

Kısayollar (her yerde çalışır):
  F7  = yeniden kalibrasyon   F8 = duraklat / devam   F10 = çıkış

Sistem tepsisindeki göz simgesi durumu gösterir (yeşil = aktif, turuncu = duraklatıldı,
kırmızı = yüz yok, mavi = kalibrasyon). Sağ tık: menü, çift tık: ayarlar.
"""
import os

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")

import argparse
import ctypes
import logging
import queue
import sys
from logging.handlers import RotatingFileHandler

from config import APP_DIR, Settings

LOG_PATH = os.path.join(APP_DIR, "goz_kaydir.log")
log = logging.getLogger("gozkaydir")
BELOW_NORMAL_PRIORITY_CLASS = 0x4000
ERROR_ALREADY_EXISTS = 183


def setup_logging():
    log.setLevel(logging.INFO)
    fh = RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=1, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    log.addHandler(fh)
    if sys.stdout is not None:  # pythonw ile çalışırken konsol yok
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%H:%M:%S"))
        log.addHandler(sh)


def single_instance():
    """İkinci kopya kamerayı kapmaya çalışmasın."""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\GozKaydir_tek_kopya")
    return handle, ctypes.windll.kernel32.GetLastError() != ERROR_ALREADY_EXISTS


def parse_args():
    p = argparse.ArgumentParser(description="Göz kırpma ile Shorts/Reels/TikTok kaydırma")
    p.add_argument("--camera", type=int, help="kamera numarası (ayarlar.json'daki değeri geçersiz kılar)")
    p.add_argument("--mode", choices=["key", "wheel"], help="key: ok tuşu, wheel: fare tekerleği")
    p.add_argument("--no-tray", dest="tray", action="store_false", help="tepsi simgesi olmadan çalış")
    return p.parse_args()


def main():
    args = parse_args()
    setup_logging()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # ayar penceresi bulanık görünmesin
    except Exception:
        pass

    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()

    _mutex, first = single_instance()
    if not first:
        messagebox.showinfo("GozKaydir", "GozKaydir zaten çalışıyor.\nSağ alttaki tepsi simgesine bakın.")
        return

    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(),
                                            BELOW_NORMAL_PRIORITY_CLASS)

    import cv2
    from engine import Engine
    from settings_window import SettingsWindow

    cv2.setNumThreads(1)
    settings = Settings.load()
    if args.camera is not None:
        settings.camera = args.camera
    if args.mode:
        settings.mode = args.mode
    settings.save()

    ui = queue.Queue()  # diğer thread'lerden ana (tk) thread'e iş gönderme
    tray = None
    state = {"error_shown": False, "quitting": False}

    def on_state(st, text):
        if tray:
            tray.update(st, text)
        ui.put(lambda: sw.refresh())
        if st == "error":
            ui.put(lambda: show_error(text))

    def quit_app():
        if state["quitting"]:
            return
        state["quitting"] = True
        log.info("Kapatılıyor")
        engine.stop()
        if tray:
            tray.stop()
        root.quit()

    def show_error(text):
        if state["error_shown"]:
            return
        state["error_shown"] = True
        messagebox.showerror("GozKaydir", f"{text}\n\nAyrıntı: {LOG_PATH}")
        quit_app()

    engine = Engine(settings, on_state=on_state, on_quit=lambda: ui.put(quit_app))
    sw = SettingsWindow(root, settings, engine)

    if args.tray:
        from tray import Tray
        tray = Tray(engine, settings, open_settings=lambda: ui.put(sw.open),
                    quit_app=lambda: ui.put(quit_app))
        tray.start()

    def poll():
        while True:
            try:
                fn = ui.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                log.exception("Arayüz işlemi hatası")
        if not state["quitting"]:
            root.after(100, poll)

    log.info("GozKaydir başlıyor (mod: %s). Kalibrasyon: ilk %.0f sn gözler AÇIK, kameraya bakın.",
             settings.mode, settings.calib_seconds)
    engine.start()
    if tray:
        root.after(1500, lambda: tray.notify(
            "Çalışıyor. Çift kırp: sonraki video, tek göz kırp: önceki video.\n"
            "Sağ alttaki göz simgesine sağ tıklayarak ayarlara ulaşabilirsin."))
    root.after(100, poll)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        if not state["quitting"]:
            state["quitting"] = True
            engine.stop()
            if tray:
                tray.stop()
        log.info("Çıkıldı.")


if __name__ == "__main__":
    main()
