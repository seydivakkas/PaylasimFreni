# PaylaşımFreni

**Fotoğrafın görünmeyen bilgilerini paylaşmadan önce incele.**

![Version 1.0.0](https://img.shields.io/badge/S%C3%BCr%C3%BCm-v1.0.0-0f766e?style=flat-square)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Formats](https://img.shields.io/badge/Formatlar-JPEG%20%E2%80%A2%20PNG%20%E2%80%A2%20WebP%20%E2%80%A2%20AVIF%20%E2%80%A2%20HEIC-475569?style=flat-square)
![Local & Offline](https://img.shields.io/badge/%C3%87al%C4%B1%C5%9Fma-Yerel%20%E2%80%A2%20%C3%87evrimd%C4%B1%C5%9F%C4%B1-0969da?style=flat-square)
![Non-Destructive](https://img.shields.io/badge/Orijinal%20Dosya-Korunur-2ea44f?style=flat-square)
![License: All Rights Reserved](https://img.shields.io/badge/license-All%20Rights%20Reserved-red?style=flat-square)

**PaylaşımFreni**, paylaşmadan önce **JPEG, PNG, WebP, AVIF ve HEIC/HEIF** fotoğraflarının içinde gizli kalan **EXIF, GPS konumu, kamera/cihaz modeli, tarih-saat, yazar/Windows XP etiketleri, PNG `tEXt`/`iTXt`/`zTXt` metin blokları, XMP, ICC profilleri, gömülü yorumlar ve bilinmeyen APP segmentlerini** açıkça gösteren ve orijinal dosyaya hiç dokunmadan temiz kopya oluşturan **%100 yerel** bir gizlilik aracıdır.

Ağ erişimi, hesap, telemetri veya bulut yüklemesi yoktur. Tüm inceleme, temizleme ve raporlama işlemleri tamamen kendi bilgisayarınızda yapılır.

---

## Tanıtım Demosu

![PaylaşımFreni Arayüz Demosu](assets/demo.gif)

*Yukarıdaki canlı demo; `examples/metadata_demo.jpg` dosyasının incelenmesini, canlı `GPS` aramasını, anlık **Türkçe / İngilizce (`TR / EN`)** dil geçişini, **kayıpsız JPEG segment temizlemeyi**, boyut karşılaştırmasını ve oluşturulan temiz dosyanın `0 inceleme uyarısı` ile doğrulanmasını göstermektedir.*

<details>
<summary>Uygulama ekran görüntüsünü tam boyutta görüntüle</summary>

![PaylaşımFreni Ekran Görüntüsü](assets/screenshot.png)

</details>

---

## Neden PaylaşımFreni?

Bir fotoğrafı e-posta, ilan sitesi, bulut klasörü veya mesajlaşma uygulaması (özellikle **"belge/dosya olarak"**) üzerinden paylaştığınızda yalnızca gördüğünüz pikseller değil, dosyanın üst verileri de karşı tarafa gidebilir:

- **GPS koordinatları:** Fotoğrafın çekildiği evin, ofisin veya şantiyenin tam enlem/boylamı
- **Cihaz ve yazılım izleri:** Telefon/kamera marka-modeli, lens bilgisi, düzenleme yazılımı ve çekim tarihi
- **Yazar / telif / yorum alanları:** Kişi/kurum adı, Windows Dosya Özellikleri (`XPAuthor`, `XPComment` vb.), EXIF `UserComment`, JPEG `COM` ve PNG `tEXt`/`iTXt`/`zTXt` blokları
- **Gizli segmentler:** XMP, IPTC/Photoshop, ICC renk profili veya standart görüntüleyicilerin göstermediği ek ikili bloklar

PaylaşımFreni, göndermeden önce bu alanları açıkça görmenizi ve tek tıkla (veya toplu klasör modunda) temiz kopyalar almanızı sağlar.

---

## Özellikler (v1.0.0)

### Çoklu Format Desteği (`inspect_image` / `clean_image`)
- **JPEG (`.jpg`, `.jpeg`):** EXIF, GPS, Windows XP UTF-16LE etiketleri, `UserComment`, `COM`, `APP1 (EXIF/XMP)`, `APP2 (ICC Profili)`, `APP13 (IPTC/Photoshop)` ve bilinmeyen `APP` segmentleri.
- **PNG (`.png`):** `tEXt`, `iTXt`, `zTXt`, `eXIf`, `XMP` ve `iCCP` bloklarının incelenmesi ve şeffaflık (`RGBA`/`LA`) korunarak temizlenmesi.
- **WebP (`.webp`):** EXIF, XMP, ICC inceleme ve şeffaflık korunarak temizleme (hareketli WebP kare kaybı olmaması için güvenle reddedilir).
- **AVIF (`.avif`):** Pillow 11.3+ / 12+ ile yerleşik destek (eski sürümlerde `pillow-heif` ile).
- **HEIC / HEIF (`.heic`, `.heif`):** Mobil telefon fotoğrafları için isteğe bağlı `pillow-heif` eklenti desteği (`pip install -r requirements-optional.txt`).

### Temizleme Seçenekleri ve Güvenlik
- **Orijinali koruyan kayıt (`O_EXCL` / `'xb'`):** Var olan dosyaların üzerine asla yazmaz; kaynak SHA-256 değişmez.
- **Kayıpsız (*lossless*) JPEG segment temizleme (`--lossless`):** Pikselleri yeniden kodlamadan yalnızca metadata segmentlerini (`APP1`–`APP15`, `COM`) ayıklar; döndürülmüş EXIF yönlü (`Orientation != 1`) dosyalarda fotoğrafın yan yatmasını önlemek için güvenli koruma uygular.
- **Seçici alan koruma (`--keep-copyright`):** İsteğe bağlı olarak yalnızca telif (`EXIF: Copyright`) alanını koruyup GPS, cihaz, tarih, yazar, yorum ve diğer tüm üst verileri doğrulanarak siler.
- **EXIF yönü + güvenli ICC → sRGB dönüşümü:** Yeniden kodlama modunda yön piksellere işlenir (`exif_transpose`) ve gömülü ICC profilleri güvenle `sRGB`'ye dönüştürülür (bozuk profilde hatalı çıktı üretilmez).
- **Bellek içi doğrulama ve kaynak sınırları:** Diske yazmadan önce sıfır sızıntı doğrulaması; en fazla **50 MiB** dosya boyutu ve **30 megapiksel** sınırı ile *decompression bomb* koruması.

### Masaüstü Arayüzü (`main.py`)
- **Sürükle-bırak desteği:** Windows'ta ek eklenti gerektirmeyen yerel Win32 sürükle-bırak — tek fotoğraf bırakıldığında anında inceler, klasör bırakıldığında **Toplu Temizle** penceresini açar.
- **Önizleme kartı:** EXIF yönü uygulanmış küçük önizleme (*thumbnail*), format/çözünürlük/boyut özeti ve renk kodlu durum rozeti.
- **Türkçe / İngilizce (`TR / EN`) anlık dil geçişi:** Yeniden başlatmadan tek tıkla çift dil desteği.
- **Toplu klasör temizleme penceresi:** Alt klasör desteği, ilerleme çubuğu, dosya bazlı sonuç tablosu ve toplu rapor dışa aktarma.
- **Öncesi / Sonrası karşılaştırma raporu:** Tek dosya veya toplu temizleme için çevrimdışı **Markdown (`.md`)** ve stillendirilmiş **HTML (`.html`)** özet raporu.
- **Canlı arama, sıralama ve kısayollar:** `Ctrl+O` (aç), `Ctrl+S` (kaydet), `Ctrl+C` / sağ tık (satır/değer kopyala), `Esc` (aramayı temizle), tek tıkla **"Raporu kopyala"** ve **"Temiz kopyayı aç"**.

### Taşınabilir Windows `.exe` Paketi
- Python kurulumu gerektirmeyen tek dosya **`PaylasimFreni.exe`** sürümü [GitHub Releases](https://github.com/seydivakkas/PaylasimFreni/releases) üzerinden indirilebilir veya `python build_exe.py` ile yerelde derlenebilir.

---

## Kurulum ve Hızlı Başlangıç

### Seçenek 1 — Taşınabilir Windows `.exe` (Kurulumsuz)
1. [GitHub Releases](https://github.com/seydivakkas/PaylasimFreni/releases) sayfasından `PaylasimFreni.exe` (ve isteğe bağlı doğrulama için `PaylasimFreni.exe.sha256`) dosyasını indirin.
2. Doğrudan çift tıklayarak çalıştırın (Python gerekmez).

### Seçenek 2 — Kaynak Koddan Çalıştırma (Windows / Linux / macOS)
Python **3.11, 3.12 veya 3.13**, Tkinter ve [Pillow](https://python-pillow.org/) gerekir.

```bash
git clone https://github.com/seydivakkas/PaylasimFreni.git
cd PaylasimFreni
```

**Windows 11:**
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# İsteğe bağlı HEIC/HEIF mobil fotoğraf desteği için:
# .\.venv\Scripts\python.exe -m pip install -r requirements-optional.txt
.\.venv\Scripts\python.exe main.py
```

**Linux / macOS:**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```
*(Linux dağıtımlarında Tkinter ayrı paket olabilir: `sudo apt install python3-tk`)*

İngilizce arayüz veya doğrudan bir dosya ile başlatmak için:
```bash
python main.py examples/metadata_demo.jpg --lang en
```

---

## Komut Satırı (CLI) Kullanımı

```bash
# 1) Görüntü üst verilerini incele (JPEG, PNG, WebP, AVIF, HEIC)
python metadata.py inspect examples/metadata_demo.jpg

# Yalnızca inceleme gereken alanları JSON olarak al
python metadata.py inspect examples/metadata_demo.jpg --only-risk --json

# 2) Yeniden kodlayarak temiz kopya oluştur + HTML karşılaştırma raporu üret
python metadata.py clean examples/metadata_demo.jpg cikti_temiz.jpg -q 95 --report rapor.html

# Kayıpsız (lossless) JPEG temizleme + yalnızca Telif (Copyright) alanını koruma
python metadata.py clean foto.jpg foto_temiz.jpg --lossless --keep-copyright --report rapor.md --lang en

# 3) Klasör / toplu temizleme (alt klasörler dahil, orijinaller korunur)
python metadata.py batch ./fotograflar ./temiz_fotograflar --recursive -q 90 --report toplu_rapor.html --json
```

**Çıkış kodları (*Exit Codes*):**

| Kod | Anlam |
| --- | --- |
| `0` | İncelemede uyarı bulunmadı veya tekil/toplu temizleme hatasız tamamlandı. |
| `1` | `inspect` komutunda inceleme uyarısı bulundu veya `batch` işleminde kısmi dosya hatası oluştu. |
| `2` | Hata (geçersiz dosya, boyut/piksel sınırı aşımı, bozuk ICC profili, hedef çakışması veya eksik eklenti). |

---

## Mimari ve Proje Yapısı

```text
PaylasimFreni/
├── main.py                      # Tkinter GUI: sürükle-bırak, önizleme, TR/EN, toplu temizleme penceresi
├── metadata.py                  # Çoklu format inceleme/temizleme motoru, toplu işlem ve CLI
├── lossless_jpeg.py             # Saf Python kayıpsız JPEG segment ayrıştırıcı ve temizleyici
├── reporting.py                 # Öncesi/Sonrası çevrimdışı Markdown ve HTML rapor üretici
├── i18n.py                      # Türkçe (tr) ve İngilizce (en) yerelleştirme sözlükleri
├── dnd.py                       # Ek bağımlılıksız yerel Windows Win32 sürükle-bırak desteği
├── build_exe.py                 # Tek dosya taşınabilir Windows .exe + SHA-256 derleyicisi
├── requirements.txt             # Tek zorunlu bağımlılık: Pillow>=10.0.0,<13.0.0
├── requirements-optional.txt    # İsteğe bağlı: pillow-heif (HEIC/HEIF desteği)
├── examples/
│   ├── generate.py              # Sentetik demo JPEG üreticisi
│   ├── metadata_demo.jpg        # EXIF/GPS/yorum içeren sentetik JPEG
│   └── clean_demo.jpg           # Temiz örnek JPEG
├── tests/
│   └── test_metadata.py         # 24 birim, format, lossless, telif, toplu, rapor, CLI ve canlı GUI testi
├── assets/
│   ├── demo.gif                 # Canlı v1.0.0 arayüz tanıtım GIF'i
│   ├── screenshot.png           # Uygulama ekran görüntüsü
│   └── icon.ico                 # Çok çözünürlüklü uygulama simgesi
├── .github/workflows/
│   ├── ci.yml                   # Windows, Linux ve macOS otomatik test hattı (Python 3.11–3.13)
│   └── release.yml              # Etiket (v*) push edildiğinde otomatik Windows .exe Release derlemesi
├── TEST_RESULTS.md              # Yerel doğrulama kayıtları
└── LICENSE                      # Özel Lisans — Tüm Hakları Saklıdır
```

---

## Sınırlar ve Güvenlik İlkeleri

- **Kaynak sınırları:** En fazla **50 MiB** ve **30 megapiksel**; `CMYK` ve hareketli (*animated*) görüntüler temizleme modunda güvenle reddedilir.
- **Kayıplı vs Kayıpsız:** Standart mod güvenli yeniden kodlama uygular; kayıpsız (`--lossless`) mod yalnızca JPEG içindir ve EXIF yönü döndürülmüş (`Orientation != 1`) dosyalarda fotoğrafın yan yatmaması için kullanıcıyı standart moda yönlendirir.
- **Görsel anonimleştirme yapmaz:** Fotoğrafın pikselleri içindeki yüz, plaka, adres tabelası veya kimlik kartı gibi görsel bilgileri gizlemez. Steganografi tespit etmez ve tam anonimlik garantisi vermez.

---

## Test ve Yerel `.exe` Derleme

```bash
# Tüm birim, çoklu format, lossless, toplu, CLI ve canlı GUI testlerini çalıştır
python -m unittest discover -s tests -v

# Taşınabilir tek dosya Windows .exe oluştur (dist/PaylasimFreni.exe)
python -m pip install pyinstaller
python build_exe.py
```

---

## Yol Haritası Durumu (v1.0.0 Tamamlandı)

### v0.2.0 — Kullanılabilirlik ve Format Genişletme
- [x] **Sürükle-bırak desteği:** Fotoğrafı veya klasörü doğrudan pencereye bırakarak anında inceleme / toplu temizleme.
- [x] **Küçük önizleme (*thumbnail*) ve yön kontrolü:** EXIF yönü uygulanmış önizleme ve renk kodlu durum rozeti.
- [x] **PNG ve WebP desteği:** `tEXt` / `iTXt` / `zTXt`, `eXIf`, `XMP` ve `iCCP` inceleme ve temizleme.
- [x] **Taşınabilir Windows `.exe` paketi:** GitHub Releases üzerinden Python gerektirmeyen tek dosya sürüm (`build_exe.py` + `release.yml`).

### v0.3.0 — Toplu İşleme ve Gelişmiş Seçenekler
- [x] **Klasör / toplu temizleme modu:** Alt klasör destekli, orijinalleri koruyan toplu temizleme (GUI + CLI).
- [x] **Kayıpsız (*lossless*) segment temizleme seçeneği:** Pikselleri yeniden kodlamadan JPEG metadata segmentlerini ayıklama.
- [x] **Seçici alan koruma:** Yalnızca telif (`Copyright`) alanını koruyup geri kalan tüm EXIF/GPS/yorum verilerini silme.

### v1.0.0 — Çoklu Format, Raporlama ve Dil Desteği
- [x] **HEIC / AVIF desteği:** Yerleşik AVIF + isteğe bağlı `pillow-heif` ile HEIC/HEIF desteği.
- [x] **İngilizce / Türkçe arayüz seçimi:** Anlık `TR / EN` arayüz ve rapor dili seçimi.
- [x] **Öncesi / Sonrası karşılaştırma raporu:** Çevrimdışı Markdown (`.md`) ve HTML (`.html`) dışa aktarma.

---

## Geri Bildirim ve Hata Bildirimi

Hata bildirimleri veya öneriler için GitHub **Issues** bölümünü kullanabilirsiniz.

---

## Lisans

**ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR**

Telif Hakkı (c) 2026 Seydi Eryılmaz ([@seydivakkas](https://github.com/seydivakkas)).
Ayrıntılar için [LICENSE](LICENSE) dosyasına bakınız. Bu yazılım yalnızca görüntüleme ve kişisel öğrenim amacıyla paylaşılmıştır; yazarın açık yazılı izni olmaksızın kopyalanamaz, değiştirilemez, dağıtılamaz veya ticari/ticari olmayan projelerde kullanılamaz.

*Not: Üçüncü taraf bağımlılık olan **Pillow** kendi lisansına (MIT-CMU) tabidir.*
