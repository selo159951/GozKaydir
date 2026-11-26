"""Algilama motoru: kamera + MediaPipe goz kirpma + hareket (cift kirpma / wink) + tus gonderme.
Kendi thread'inde calisir; arayuz (tepsi, ayar penceresi) sadece komut verir ve durumu okur."""
import ctypes
import logging
import os
import statistics
import threading
import time
import urllib.request
from collections import deque

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from config import APP_DIR

log = logging.getLogger("gozkaydir")

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_PATH = os.path.join(APP_DIR, "face_landmarker.task")
PREVIEW_WINDOW = "GozKaydir"

# --------------------------------------------------------------------------- Win32
user32 = ctypes.windll.user32
VK_UP, VK_DOWN = 0x26, 0x28
VK_F7, VK_F8, VK_F10 = 0x76, 0x77, 0x79
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002
MOUSEEVENTF_WHEEL = 0x0800


def press_key(vk):
    scan = user32.MapVirtualKeyW(vk, 0)
    user32.keybd_event(vk, scan, KEYEVENTF_EXTENDEDKEY, 0)
    user32.keybd_event(vk, scan, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)


def scroll_wheel(notches):
    # Negatif = asagi. Tekerlek olayi imlecin altindaki pencereye gider.
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, int(-120 * notches), 0)


class HotKeys:
    """Global kisayollar (GetAsyncKeyState ile, ek kutuphane yok)."""

    def __init__(self, keys):
        self._prev = {k: False for k in keys}

    def pressed(self, vk):
        down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
        was = self._prev[vk]
        self._prev[vk] = down
        return down and not was


def beep(freq):
    import winsound
    threading.Thread(target=winsound.Beep, args=(freq, 70), daemon=True).start()


# --------------------------------------------------------------------------- Kamera
class Camera:
    """Ayri thread'de okur; ana dongu her zaman EN SON kareyi alir (gecikme birikmez)."""

    def __init__(self, index, width, height, fps):
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
        if not self.cap.isOpened():
            raise RuntimeError(f"Kamera {index} acilamadi. Baska bir uygulama kullaniyor olabilir.")
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._cond = threading.Condition()
        self._frame = None
        self._seq = 0
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        fails = 0
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                fails += 1
                if fails > 100:
                    break
                time.sleep(0.01)
                continue
            fails = 0
            with self._cond:
                self._frame = frame
                self._seq += 1
                self._cond.notify_all()
        with self._cond:
            self.running = False
            self._cond.notify_all()

    def read(self, last_seq, timeout=1.0):
        with self._cond:
            self._cond.wait_for(lambda: self._seq != last_seq or not self.running, timeout)
            return self._seq, self._frame

    def release(self):
        self.running = False
        time.sleep(0.05)
        self.cap.release()


# --------------------------------------------------------------------------- Model
def load_model_bytes():
    if not os.path.exists(MODEL_PATH):
        log.info("Yuz modeli indiriliyor (~3.7 MB, sadece ilk calistirmada)...")
        tmp = MODEL_PATH + ".tmp"
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, MODEL_PATH)
    # Dosya yolu yerine bayt veriyoruz: MediaPipe Turkce/ozel karakterli yollarda hata verebiliyor.
    with open(MODEL_PATH, "rb") as f:
        return f.read()


class EyeDetector:
    """MediaPipe FaceLandmarker blendshape'leri: eyeBlinkLeft / eyeBlinkRight (0..1)."""

    def __init__(self, model_bytes, infer_width):
        opts = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_buffer=model_bytes),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=False,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.lm = vision.FaceLandmarker.create_from_options(opts)
        self.infer_width = infer_width
        self._last_ts = -1
        self._idx = None  # blendshape indeksleri (ilk sonuctan bulunur)

    def scores(self, bgr):
        h, w = bgr.shape[:2]
        if w > self.infer_width:  # kucuk kare = daha az CPU, model zaten ~256px'e indiriyor
            bgr = cv2.resize(bgr, (self.infer_width, int(h * self.infer_width / w)),
                             interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        ts = int(time.monotonic() * 1000)
        if ts <= self._last_ts:
            ts = self._last_ts + 1
        self._last_ts = ts
        res = self.lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
        if not res.face_blendshapes:
            return None
        cats = res.face_blendshapes[0]
        if self._idx is None:
            names = [c.category_name for c in cats]
            self._idx = (names.index("eyeBlinkLeft"), names.index("eyeBlinkRight"))
        return cats[self._idx[0]].score, cats[self._idx[1]].score

    def close(self):
        self.lm.close()


# --------------------------------------------------------------------------- Hareket
class Gesture:
    """Histerezisli goz durumu. Pes pese 2 kisa kirpma -> asagi, tek goz kirpma (wink) -> yukari.
    Tek dogal kirpma ve uzun goz kapama yok sayilir.

    Otomatik uyum: gozler acikken olculen degerlerin ortancasi ile 'acik goz' tabani yavasca
    guncellenir; isik veya yorgunlukla kayan seviye icin F7'ye basmak gerekmez."""

    ADAPT_EVERY = 1.0      # sn: tabani bu siklikla guncelle
    ADAPT_WINDOW = 300     # son ~10 sn'lik acik-goz ornegi
    ADAPT_MIN = 90         # guncellemek icin en az ornek
    ADAPT_RATE = 0.15      # her guncellemede yeni degere bu oranda yaklas
    SETTLE_AFTER_CLOSE = 0.4  # kapanmadan sonra bu kadar sure ornek alma

    def __init__(self, settings):
        self.a = settings
        self.base = [0.15, 0.15]
        self.close_th = [0.5, 0.5]
        self.open_th = [0.35, 0.35]
        self._th_key = None
        self.samples = (deque(maxlen=self.ADAPT_WINDOW), deque(maxlen=self.ADAPT_WINDOW))
        self.last_adapt = 0.0
        self.last_closed_at = 0.0
        self.reset()

    @property
    def waiting_second(self):
        return self.last_blink_end is not None

    def set_baseline(self, base_l, base_r):
        self.base = [base_l, base_r]
        for d in self.samples:
            d.clear()
        self._th_key = None
        self._update_thresholds()

    def _update_thresholds(self):
        key = (round(self.base[0], 3), round(self.base[1], 3), self.a.sensitivity)
        if key == self._th_key:
            return
        self._th_key = key
        for i, b in enumerate(self.base):
            c = min(max(b + self.a.sensitivity, 0.35), 0.80)
            self.close_th[i] = c
            self.open_th[i] = max(b + 0.06, c - 0.15)

    def reset(self):
        self.closed = [False, False]      # goz bazinda (wink icin)
        self.smooth = None
        self.blink_closed = False         # iki goz ortalamasi (kirpma icin)
        self.close_start = 0.0
        self.closure_wink = False         # bu kapanis tek gozle miydi?
        self.last_blink_end = None        # 1. kirpmanin bittigi an
        self.wink_since = None
        self.wink_fired = False
        self.last_fire = 0.0

    def _adapt(self, l, r, now):
        if not self.a.auto_adapt:
            return
        if any(self.closed) or self.blink_closed or now - self.last_closed_at < self.SETTLE_AFTER_CLOSE:
            return
        self.samples[0].append(l)
        self.samples[1].append(r)
        if now - self.last_adapt < self.ADAPT_EVERY or len(self.samples[0]) < self.ADAPT_MIN:
            return
        self.last_adapt = now
        for i in (0, 1):
            target = statistics.median(self.samples[i])
            self.base[i] += self.ADAPT_RATE * (target - self.base[i])

    def update(self, l, r, now):
        self._update_thresholds()
        if self.smooth is None:
            self.smooth = [l, r]
        else:  # hafif yumusatma: gurultuyu keser, kisa kirpmalari kacirmaz
            self.smooth = [0.7 * l + 0.3 * self.smooth[0], 0.7 * r + 0.3 * self.smooth[1]]
        for i, v in enumerate(self.smooth):
            th = self.open_th[i] if self.closed[i] else self.close_th[i]
            self.closed[i] = v > th
        lc, rc = self.closed
        if lc or rc:
            self.last_closed_at = now
        ready = now - self.last_fire >= self.a.cooldown
        action = None

        # --- Tek goz kirpma (wink) -> yukari
        wink = (lc != rc) and abs(self.smooth[0] - self.smooth[1]) > 0.25
        if wink:
            self.closure_wink = True
            self.wink_since = self.wink_since or now
            if (self.a.wink and not self.wink_fired and ready
                    and now - self.wink_since >= self.a.wink_hold):
                self.wink_fired = True
                action = self._fire("up", now)
        else:
            self.wink_since = None
            if not lc and not rc:
                self.wink_fired = False

        # --- Cift kirpma -> asagi (iki gozun ortalamasi, histerezisli)
        avg = (self.smooth[0] + self.smooth[1]) / 2
        th = ((self.open_th[0] + self.open_th[1]) / 2 if self.blink_closed
              else (self.close_th[0] + self.close_th[1]) / 2)
        is_closed = avg > th
        if is_closed:
            self.last_closed_at = now
        if is_closed and not self.blink_closed:          # kapanma basladi
            self.close_start = now
            self.closure_wink = wink
            if (self.last_blink_end is not None
                    and now - self.last_blink_end > self.a.double_window):
                self.last_blink_end = None               # 1. kirpma zaman asimi
        elif not is_closed and self.blink_closed:        # goz acildi -> kirpma bitti
            dur = now - self.close_start
            if dur > self.a.max_blink or self.closure_wink:
                self.last_blink_end = None               # uzun kapama / wink sayilmaz
            elif (self.last_blink_end is not None
                    and self.close_start - self.last_blink_end <= self.a.double_window):
                self.last_blink_end = None
                if ready and action is None:
                    action = self._fire("down", now)
            else:
                self.last_blink_end = now                # 1. kirpma, 2.yi bekle
        self.blink_closed = is_closed

        if self.last_blink_end is not None and not is_closed \
                and now - self.last_blink_end > self.a.double_window:
            self.last_blink_end = None

        self._adapt(l, r, now)
        return action

    def _fire(self, action, now):
        self.last_fire = now
        self.last_blink_end = None
        return action


# --------------------------------------------------------------------------- Onizleme
def draw_overlay(frame, status, color, scores, gesture, count, fps, width):
    h, w = frame.shape[:2]
    disp = cv2.resize(cv2.flip(frame, 1), (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
    dh = disp.shape[0]
    cv2.rectangle(disp, (0, 0), (width, 24), (0, 0, 0), -1)
    cv2.putText(disp, status, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    cv2.putText(disp, f"{fps:4.0f}fps  #{count}", (width - 100, 17),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1, cv2.LINE_AA)
    if scores is not None:
        # Ekran aynalandigi icin kullanicinin sol gozu sagda gosterilir
        for i, (label, x) in enumerate((("L", width - 30), ("R", 12))):
            v = gesture.smooth[i] if gesture.smooth else scores[i]
            top, bot = 34, dh - 10
            y = int(bot - (bot - top) * v)
            col = (0, 0, 255) if gesture.closed[i] else (0, 220, 0)
            cv2.rectangle(disp, (x, top), (x + 16, bot), (60, 60, 60), 1)
            cv2.rectangle(disp, (x + 1, y), (x + 15, bot - 1), col, -1)
            ty = int(bot - (bot - top) * gesture.close_th[i])
            cv2.line(disp, (x - 3, ty), (x + 19, ty), (0, 255, 255), 1)
            by = int(bot - (bot - top) * gesture.base[i])  # acik goz tabani (otomatik uyum)
            cv2.line(disp, (x - 3, by), (x + 19, by), (255, 160, 0), 1)
            cv2.putText(disp, label, (x + 3, top - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                        (255, 255, 255), 1, cv2.LINE_AA)
        if gesture.waiting_second:
            cv2.circle(disp, (width // 2, 40), 8, (0, 200, 255), -1)
            cv2.putText(disp, "1/2", (width // 2 + 12, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (0, 200, 255), 1, cv2.LINE_AA)
    cv2.putText(disp, "F7 kalibre  F8 duraklat  F10 cikis", (40, dh - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
    return disp


# --------------------------------------------------------------------------- Motor
class Engine:
    """Durumlar: starting, calibrating, active, paused, noface, error, stopped."""

    def __init__(self, settings, on_state=None, on_quit=None):
        self.s = settings
        self.on_state = on_state or (lambda state, text: None)
        self.on_quit = on_quit or (lambda: None)
        self.gesture = Gesture(settings)
        self.state, self.state_text = "starting", "Başlatılıyor..."
        self.count = 0
        self.paused = False
        self._stop = threading.Event()
        self._recalibrate = threading.Event()
        self._preview_open = False
        self.error = None
        self._thread = threading.Thread(target=self._run, name="engine", daemon=True)

    # --- arayuzden cagrilan komutlar (thread-guvenli)
    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=3)

    def toggle_pause(self):
        self.paused = not self.paused
        log.info("DURAKLATILDI" if self.paused else "DEVAM")

    def recalibrate(self):
        self._recalibrate.set()

    # --- ic isleyis
    def _set_state(self, state, text):
        if (state, text) != (self.state, self.state_text):
            self.state, self.state_text = state, text
            try:
                self.on_state(state, text)
            except Exception:
                log.exception("on_state hatasi")

    def _run(self):
        try:
            self._loop()
        except Exception as e:
            log.exception("Motor hatasi")
            self.error = str(e)
            self._set_state("error", f"HATA: {e}")
        finally:
            self._close_preview()
            if self.state != "error":
                self._set_state("stopped", "Durdu")

    def _close_preview(self):
        if self._preview_open:
            try:
                cv2.destroyWindow(PREVIEW_WINDOW)
                cv2.waitKey(1)
            except cv2.error:
                pass
            self._preview_open = False

    def _show_preview(self, img):
        if not self._preview_open:
            cv2.namedWindow(PREVIEW_WINDOW, cv2.WINDOW_AUTOSIZE)
            try:
                cv2.setWindowProperty(PREVIEW_WINDOW, cv2.WND_PROP_TOPMOST, 1)
            except cv2.error:
                pass
            self._preview_open = True
        cv2.imshow(PREVIEW_WINDOW, img)
        key = cv2.waitKey(1) & 0xFF
        # Pencereyi kapatmak (X ya da Esc) uygulamayi degil sadece onizlemeyi kapatir
        if key == 27 or cv2.getWindowProperty(PREVIEW_WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            self._close_preview()
            self.s.preview = False
            self.s.save()
            self.on_state(self.state, self.state_text)  # tepsi menusundeki onay isareti yenilensin

    def _loop(self):
        s = self.s
        detector = EyeDetector(load_model_bytes(), s.infer_width)
        cam = Camera(s.camera, 640, 480, 30)
        keys = HotKeys([VK_F7, VK_F8, VK_F10])
        calib, calib_end = [], time.monotonic() + s.calib_seconds
        seq = 0
        fps, fps_t, fps_n = 0.0, time.monotonic(), 0
        log.info("Motor basladi. Mod: %s", s.mode)
        try:
            while not self._stop.is_set():
                seq, frame = cam.read(seq)
                if not cam.running:
                    raise RuntimeError("Kamera baglantisi kesildi.")
                if frame is None:
                    continue
                now = time.monotonic()

                if keys.pressed(VK_F10):
                    log.info("F10 ile cikis")
                    self.on_quit()
                    break
                if keys.pressed(VK_F8):
                    self.toggle_pause()
                    self.gesture.reset()
                if keys.pressed(VK_F7) or self._recalibrate.is_set():
                    self._recalibrate.clear()
                    calib, calib_end = [], now + s.calib_seconds
                    self.gesture.reset()
                    log.info("Yeniden kalibrasyon")

                scores = None
                if self.paused:
                    self.gesture.reset()
                    status, color = "DURAKLATILDI (F8)", (0, 200, 255)
                    self._set_state("paused", "Duraklatıldı")
                    time.sleep(0.05)  # duraklatildiginda CPU harcama
                else:
                    scores = detector.scores(frame)
                    if scores is None:
                        self.gesture.reset()
                        status, color = "YUZ BULUNAMADI", (0, 0, 255)
                        self._set_state("noface", "Yüz bulunamadı")
                    elif calib_end:
                        calib.append(scores)
                        status, color = "KALIBRASYON - gozler acik", (255, 200, 0)
                        self._set_state("calibrating", "Kalibrasyon: gözler açık, kameraya bak")
                        if now >= calib_end and len(calib) >= 10:
                            bl = statistics.median(c[0] for c in calib)
                            br = statistics.median(c[1] for c in calib)
                            self.gesture.set_baseline(bl, br)
                            calib_end = 0
                            log.info("Kalibrasyon tamam. Acik goz: L=%.2f R=%.2f | esik: L=%.2f R=%.2f",
                                     bl, br, self.gesture.close_th[0], self.gesture.close_th[1])
                    else:
                        status, color = "AKTIF", (0, 220, 0)
                        self._set_state("active", "Aktif")
                        action = self.gesture.update(scores[0], scores[1], now)
                        if action:
                            self._do(action)

                fps_n += 1
                if now - fps_t >= 1.0:
                    fps, fps_t, fps_n = fps_n / (now - fps_t), now, 0

                if s.preview:
                    self._show_preview(draw_overlay(frame, status, color, scores, self.gesture,
                                                    self.count, fps, s.preview_width))
                else:
                    self._close_preview()
        finally:
            cam.release()
            detector.close()

    def _do(self, action):
        s = self.s
        self.count += 1
        if action == "down":
            press_key(VK_DOWN) if s.mode == "key" else scroll_wheel(1)
        else:
            press_key(VK_UP) if s.mode == "key" else scroll_wheel(-1)
        if s.beep:
            beep(1000 if action == "down" else 700)
        log.info("%s video", "SONRAKI" if action == "down" else "ONCEKI")
