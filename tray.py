"""Sistem tepsisi simgesi: durumu rengiyle gosterir, sag tik menusunden kontrol."""
import logging
import threading

import pystray
from PIL import Image, ImageDraw

log = logging.getLogger("gozkaydir")

STATE_COLORS = {
    "active": (46, 180, 90),       # yesil: calisiyor
    "calibrating": (60, 150, 230), # mavi: kalibrasyon
    "paused": (240, 150, 0),       # turuncu: duraklatildi
    "noface": (220, 70, 60),       # kirmizi: yuz yok
    "error": (170, 0, 0),
    "starting": (140, 140, 140),
    "stopped": (110, 110, 110),
}


def make_icon(state):
    """64x64 goz simgesi; disi duruma gore renkli."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = STATE_COLORS.get(state, (140, 140, 140))
    d.ellipse((2, 2, size - 3, size - 3), fill=color + (255,))
    if state == "paused":  # duraklat isareti: iki beyaz cubuk
        d.rounded_rectangle((20, 18, 28, 46), 2, fill=(255, 255, 255, 255))
        d.rounded_rectangle((36, 18, 44, 46), 2, fill=(255, 255, 255, 255))
        return img
    d.ellipse((10, 20, size - 11, size - 21), fill=(255, 255, 255, 255))   # goz aki
    d.ellipse((24, 22, 40, 42), fill=(30, 30, 30, 255))                   # gozbebegi
    d.ellipse((29, 26, 34, 31), fill=(255, 255, 255, 255))                # isilti
    return img


class Tray:
    def __init__(self, engine, settings, open_settings, quit_app):
        self.engine = engine
        self.s = settings
        self._icons = {}

        def toggle_preview():
            self.s.preview = not self.s.preview
            self.s.save()

        def toggle_mode():
            self.s.mode = "wheel" if self.s.mode == "key" else "key"
            self.s.save()

        Item = pystray.MenuItem
        menu = pystray.Menu(
            Item(lambda item: f"Durum: {engine.state_text}  (#{engine.count})", None, enabled=False),
            pystray.Menu.SEPARATOR,
            Item("Duraklat (F8)", lambda: engine.toggle_pause(), checked=lambda item: engine.paused),
            Item("Yeniden kalibre et (F7)", lambda: engine.recalibrate()),
            Item("Kamera önizlemesi", toggle_preview, checked=lambda item: self.s.preview),
            Item("Fare tekerleği kullan", toggle_mode, checked=lambda item: self.s.mode == "wheel"),
            Item("Ayarlar...", lambda: open_settings(), default=True),
            pystray.Menu.SEPARATOR,
            Item("Çıkış (F10)", lambda: quit_app()),
        )
        self.icon = pystray.Icon("GozKaydir", self._img("starting"), "GozKaydir - Başlatılıyor", menu)
        self._thread = threading.Thread(target=self.icon.run, name="tray", daemon=True)

    def _img(self, state):
        if state not in self._icons:
            self._icons[state] = make_icon(state)
        return self._icons[state]

    def start(self):
        self._thread.start()

    def update(self, state, text):
        try:
            self.icon.icon = self._img(state)
            self.icon.title = f"GozKaydir - {text}"[:120]
            self.icon.update_menu()
        except Exception:
            log.debug("tepsi guncellenemedi", exc_info=True)

    def notify(self, message, title="GozKaydir"):
        try:
            self.icon.notify(message, title)
        except Exception:
            log.debug("bildirim gosterilemedi", exc_info=True)

    def stop(self):
        try:
            self.icon.stop()
        except Exception:
            pass
