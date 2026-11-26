"""Kalici ayarlar: ayarlar.json (uygulama klasorunde). Ayar penceresinden degisir, aninda uygulanir."""
import json
import logging
import os
import threading
from dataclasses import dataclass, fields

APP_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(APP_DIR, "ayarlar.json")
log = logging.getLogger("gozkaydir")


@dataclass
class Settings:
    mode: str = "key"             # "key": Asagi/Yukari ok tusu (odakli pencere), "wheel": fare tekerlegi
    sensitivity: float = 0.30     # kapali sayilma esigi = acik goz degeri + bu deger (kucuk = daha hassas)
    double_window: float = 0.7    # iki kirpma arasindaki en fazla sure (sn)
    max_blink: float = 0.5        # bundan uzun goz kapama kirpma sayilmaz (sn)
    wink: bool = True             # tek goz kirpma -> onceki video
    wink_hold: float = 0.35       # tek goz kirpma ne kadar tutulmali (sn)
    cooldown: float = 0.8         # iki tetikleme arasi en az sure (sn)
    beep: bool = True             # tetiklemede bip
    preview: bool = True          # kamera onizleme penceresi
    auto_adapt: bool = True       # acik goz seviyesini zamanla kendisi ayarlasin (isik/yorgunluk)
    camera: int = 0
    preview_width: int = 320
    infer_width: int = 480
    calib_seconds: float = 2.0

    # Ayar penceresindeki kaydiricilarin sinirlari: (en az, en cok, adim)
    RANGES = {
        "sensitivity": (0.10, 0.60, 0.01),
        "double_window": (0.30, 1.50, 0.05),
        "max_blink": (0.20, 1.00, 0.05),
        "wink_hold": (0.15, 1.00, 0.05),
        "cooldown": (0.20, 2.00, 0.05),
    }

    def __post_init__(self):
        self._lock = threading.Lock()

    def to_dict(self):
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def save(self):
        with self._lock:
            tmp = SETTINGS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
            os.replace(tmp, SETTINGS_PATH)

    def reset(self):
        for f in fields(self):
            setattr(self, f.name, f.default)

    @classmethod
    def load(cls):
        s = cls()
        if not os.path.exists(SETTINGS_PATH):
            return s
        try:
            with open(SETTINGS_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            log.warning("ayarlar.json okunamadi, varsayilanlar kullaniliyor: %s", e)
            return s
        for f in fields(cls):
            if f.name in data:
                try:
                    setattr(s, f.name, type(f.default)(data[f.name]))
                except (TypeError, ValueError):
                    log.warning("Gecersiz ayar yok sayildi: %s=%r", f.name, data[f.name])
        if s.mode not in ("key", "wheel"):
            s.mode = "key"
        for name, (lo, hi, _) in cls.RANGES.items():
            setattr(s, name, min(hi, max(lo, getattr(s, name))))
        return s
