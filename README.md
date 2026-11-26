# GozKaydir

Bilgisayar kamerasıyla **göz kırparak** YouTube Shorts, Instagram Reels ve TikTok videolarını kaydırır. Elini klavyeye ya da fareye götürmeden bir sonraki videoya geçersin. Windows'ta çalışır.

| Hareket | Ne yapar |
|---|---|
| Peş peşe **2 kez göz kırp** | Sonraki video |
| **Tek gözünü kırp** (~0.35 sn tut) | Önceki video |

Normal, tek tük göz kırpmaların ve uzun süre göz kapamaların sayılmaz.

## Kurulum

1. Depoyu indir (**Code → Download ZIP**) ve bir klasöre çıkar.
2. `kurulum.bat` dosyasına çift tıkla. Python 3.12 yoksa kurar, gerekli paketleri yükler.
3. `baslat.bat` ile başlat.

İlk çalıştırmada yüz modeli (~3.7 MB) otomatik indirilir.

## Kullanım

1. Başlatınca ilk 2 saniye gözlerin **açık**, kameraya bak (kalibrasyon).
2. Tarayıcıda Shorts / Reels / TikTok'u aç ve sayfaya bir kez tıkla.
3. Çift kırp, sonraki videoya geçsin.

Uygulama **sistem tepsisinde** (saatin yanında) bir göz simgesi olarak çalışır. Simgenin rengi durumu gösterir:

| Renk | Durum |
|---|---|
| 🟢 Yeşil | Aktif |
| 🔵 Mavi | Kalibrasyon yapılıyor |
| 🟠 Turuncu | Duraklatıldı |
| 🔴 Kırmızı | Yüz bulunamadı |

Simgeye **sağ tıkla**: duraklat, yeniden kalibre et, önizlemeyi aç/kapat, ayarlar, çıkış. **Çift tıkla**: ayarlar.

### Kısayollar (her pencerede çalışır)

| Tuş | İşlev |
|---|---|
| `F7` | Yeniden kalibre et |
| `F8` | Duraklat / devam et |
| `F10` | Çıkış |

## Ayarlar

Ayar penceresinden yapılan her değişiklik anında uygulanır ve `ayarlar.json` dosyasına kaydedilir.

- **Kaydırma yöntemi:**
  - *Ok tuşu:* tarayıcı penceresi odakta olmalı.
  - *Fare tekerleği:* fare imleci videonun üstünde olmalı.
- **Kırpma hassasiyeti:** yanlış tetikleme oluyorsa artır, kırpmaların kaçıyorsa azalt.
- **Çift kırpma aralığı**, **En uzun kırpma**, **Tek göz kırpma süresi**, **Bekleme süresi**
- **Otomatik uyum:** ışık değiştikçe ya da gözlerin yoruldukça "açık göz" seviyesi kayar. Bu seçenek açıkken uygulama seviyeyi kendisi takip eder, `F7` ile yeniden kalibre etmen gerekmez.
- **Tek göz kırpma**, **bip sesi**, **kamera önizlemesi** açılıp kapatılabilir.

## Sorun giderme

- **"Kamera açılamadı":** kamerayı başka bir uygulama (Zoom, Teams, Kamera) kullanıyor olabilir; onu kapat.
- **Hiçbir şey olmuyor:** tarayıcı penceresine bir kez tıkla (ok tuşu modunda odak gerekir) ya da ayarlardan *fare tekerleği* moduna geç.
- **Hata ayrıntısı:** `konsolla_baslat.bat` ile başlatırsan kayıtları canlı görürsün. Kayıtlar ayrıca `goz_kaydir.log` dosyasına yazılır.

## Nasıl çalışır?

Görüntü yalnızca **senin bilgisayarında** işlenir, hiçbir yere gönderilmez.

1. Kameradan gelen her kare Google MediaPipe [Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) modeline verilir.
2. Model her göz için 0 ile 1 arasında bir "kapalılık" değeri (`eyeBlinkLeft/Right`) üretir.
3. Bu değer, kalibrasyonda ölçülen açık göz seviyesinin belirli bir miktar üstüne çıkınca göz "kapalı" sayılır.
4. Kapanmanın ne kadar sürdüğüne ve iki gözün birlikte mi kapandığına bakılarak çift kırpma ve tek göz kırpma ayırt edilir.

| Dosya | İçerik |
|---|---|
| `goz_kaydir.py` | Giriş noktası: tepsi, ayar penceresi ve motoru bağlar |
| `engine.py` | Kamera, MediaPipe, kırpma algılama, tuş gönderme |
| `config.py` | Kalıcı ayarlar (`ayarlar.json`) |
| `tray.py` | Sistem tepsisi simgesi ve menüsü |
| `settings_window.py` | Ayar penceresi (tkinter) |
