# PaylaşımFreni

**Fotoğrafın görünmeyen bilgilerini paylaşmadan önce incele.**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Local & Offline](https://img.shields.io/badge/%C3%87al%C4%B1%C5%9Fma-Yerel%20%E2%80%A2%20%C3%87evrimd%C4%B1%C5%9F%C4%B1-0969da?style=flat-square)
![Non-Destructive](https://img.shields.io/badge/Orijinal%20Dosya-Korunur-2ea44f?style=flat-square)
![License: All Rights Reserved](https://img.shields.io/badge/license-All%20Rights%20Reserved-red?style=flat-square)

**PaylaşımFreni**, paylaşmadan önce JPEG fotoğraflarının içinde gizli kalan **EXIF, GPS konumu, kamera/cihaz modeli, tarih-saat, yazar/Windows XP etiketleri, gömülü yorumlar ve bilinmeyen APP segmentlerini** açıkça gösteren ve orijinal dosyaya hiç dokunmadan sıfırdan temiz bir JPEG kopyası oluşturan **%100 yerel** bir gizlilik aracıdır.

Ağ erişimi, hesap, telemetri veya bulut yüklemesi yoktur. Tüm inceleme ve temizleme işlemleri tamamen kendi bilgisayarınızda yapılır.

---

## Tanıtım Demosu

![PaylaşımFreni Arayüz Demosu](assets/demo.gif)

*Yukarıdaki canlı demo, `examples/metadata_demo.jpg` dosyasının açılmasını, EXIF/GPS/yorum uyarılarının incelenmesini, canlı `GPS` aramasını, "Yalnızca inceleme gereken alanlar" filtresini, temiz kopya oluşturulmasını ve oluşan temiz dosyanın `0 inceleme uyarısı` ile doğrulanmasını göstermektedir.*

<details>
<summary>Uygulama ekran görüntüsünü tam boyutta görüntüle</summary>

![PaylaşımFreni Ekran Görüntüsü](assets/screenshot.png)

</details>

---

## Neden PaylaşımFreni?

Bir fotoğrafı e-posta, ilan sitesi, bulut klasörü veya mesajlaşma uygulaması (özellikle **"belge/dosya olarak"**) üzerinden paylaştığınızda yalnızca gördüğünüz pikseller değil, dosyanın üst verileri de karşı tarafa gidebilir:

- **GPS koordinatları:** Fotoğrafın çekildiği evin, ofisin veya şantiyenin tam enlem/boylamı
- **Cihaz ve yazılım izleri:** Telefon/kamera marka-modeli, lens bilgisi, düzenleme yazılımı ve çekim tarihi
- **Yazar / telif / yorum alanları:** Kurum veya kişi adı, Windows Dosya Özellikleri (`XPAuthor`, `XPComment` vb.), EXIF `UserComment` ve JPEG `COM` yorum blokları
- **Gizli APP segmentleri:** XMP, IPTC/Photoshop, ICC renk profili veya standart görüntüleyicilerin göstermediği ek ikili bloklar

PaylaşımFreni, göndermeden önce bu alanları açıkça görmenizi ve tek tıkla yalnızca piksellerden oluşan temiz bir kopya almanızı sağlar.

---

## Özellikler

### Ayrıntılı Üst Veri İncelemesi (`inspect_jpeg`)
- EXIF ana başlıkları, EXIF ayrıntı alt-IFD ve GPS alt-IFD alanlarını çözümler.
- GPS DMS koordinatlarını (bayt veya metin yön referanslarıyla birlikte) doğrulayıp okunabilir ondalık dereceye çevirir (`GPS: Konum (Yaklaşık)`).
- Windows Explorer UTF-16LE etiketlerini (`XPTitle`, `XPComment`, `XPAuthor`, `XPKeywords`, `XPSubject`), EXIF `UserComment` alanını ve JPEG `COMMENT` metinlerini doğrudan okunabilir metin olarak gösterir.
- Gömülü segmentleri türü ve bayt boyutuyla raporlar: `APP1 (EXIF)`, `APP1 (XMP)`, `APP2 (ICC Profili)`, `APP13 (IPTC/Photoshop)`, `COM (Yorum)` ve bilinmeyen `APP` blokları.
- Dosya boyutu, çözünürlük ve renk modunu teknik bilgi olarak özetler.

### Güvenli, Orijinali Koruyan Temiz Kopya (`clean_jpeg`)
- **Üzerine yazma koruması:** Orijinal dosyanın üzerine asla yazmaz (`O_EXCL` / `'xb'` ile yalnızca yeni dosya oluşturur; kaynak dosyanın SHA-256 özeti değişmez).
- **Yön düzeltme (*Orientation*):** EXIF yön bilgisini piksellere işler (`exif_transpose`), böylece fotoğraf yan yatmaz.
- **Güvenli ICC renk profili dönüşümü:** Gömülü ICC profili varsa `sRGB`'ye dönüştürür; bozuk veya dönüştürülemeyen profilde hatalı kopya üretmeden işlemi iptal eder.
- **Taze piksel tamponu + bellek içi doğrulama:** Pikselleri sıfırdan yeni bir tampona kopyalar, yeni JPEG kodlar ve diske yazmadan önce EXIF, yorum, ekstra `APP` segmenti ve teknik dışı `info` alanı kalmadığını doğrular.
- **Sınırlı kaynak güvenliği:** En fazla **50 MiB** dosya boyutu ve **30 megapiksel** çözünürlük sınırı ile sıkıştırma bombalarına (*decompression bomb*) karşı koruma sağlar.

### Masaüstü Arayüzü (`main.py`)
- **Önizleme kartı:** EXIF yönü uygulanmış küçük önizleme (*thumbnail*), dosya boyut/çözünürlük özeti ve renk kodlu durum rozeti (uyarı / temiz / hata).
- **Canlı arama ve filtreleme:** Anlık arama kutusu (`✕` temizleme düğmesi ve `Esc` kısayolu) + **"Yalnızca inceleme gereken alanlar"** filtresi.
- **Sıralanabilir tablo:** Sütun başlıklarına tıklayarak sıralama (`▲` / `▼` göstergeli; varsayılan: inceleme uyarıları üstte).
- **Hızlı doğrulama:** Kayıt sonrası önceki/sonraki dosya boyutu özeti ve tek tıkla **"Temiz kopyayı aç"** düğmesi.
- **Kopyalama ve kısayollar:** Tek tıkla **"Raporu kopyala"**, tabloda sağ tıkla değer/satır kopyalama, `Ctrl+O` (aç), `Ctrl+S` (kaydet), `Ctrl+C` (satır kopyala), `Esc` (aramayı temizle) ve Windows High-DPI desteği.
- **Seçilebilir kayıt kalitesi:** `95`, `90` veya `85`.

### Komut Satırı ve Otomasyon (`metadata.py`)
- Terminal ve betikler için `inspect` (metin / `--json` / `--only-risk`) ve `clean` (`-q` kalite seçenekli) komutları ve standart çıkış kodları.

---

## Kurulum ve Hızlı Başlangıç

Python **3.11, 3.12 veya 3.13**, Tkinter ve [Pillow](https://python-pillow.org/) gerekir. İlk kurulumda yalnızca Pillow indirilir; uygulamanın kendisi hiçbir zaman internete bağlanmaz.

```bash
git clone https://github.com/seydivakkas/PaylasimFreni.git
cd PaylasimFreni
```

### Windows 11

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

*(Çevrimdışı kurulum için uyumlu Pillow `.whl` dosyasını önceden edinip `pip install --no-index --find-links <wheel_klasoru> -r requirements.txt` kullanabilirsiniz.)*

### Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

*(Linux dağıtımlarında Tkinter ayrı sistem paketi olabilir: `sudo apt install python3-tk`)*

Bir JPEG dosyasını doğrudan açılışta incelemek için:

```bash
.\.venv\Scripts\python.exe main.py examples/metadata_demo.jpg
```

---

## Kullanım

### Masaüstü Arayüzü (GUI)
1. **JPEG seç… (Ctrl+O)** düğmesiyle fotoğrafı açın; önizleme kartında görseli ve toplam inceleme uyarısını görün.
2. Tablodaki EXIF, GPS konumu, yorum ve segment alanlarını inceleyin; isterseniz arama kutusunu veya **Yalnızca inceleme gereken alanlar** filtresini kullanın.
3. Sağ üstten kayıt kalitesini (`95`, `90` veya `85`) seçip **Temiz JPEG kopyası kaydet…** (`Ctrl+S`) ile yeni bir dosya adı belirleyin.
4. Alt çubukta `Uyarı: 0` sonucunu görün ve isterseniz **Temiz kopyayı aç** düğmesiyle yeni kopyayı anında doğrulayın.

### Komut Satırı (CLI)

```bash
# JPEG üst verilerini incele
python metadata.py inspect examples/metadata_demo.jpg

# Yalnızca inceleme gereken alanları JSON olarak al
python metadata.py inspect examples/metadata_demo.jpg --only-risk --json

# Metadata içermeyen yeni kopya oluştur (orijinal korunur)
python metadata.py clean examples/metadata_demo.jpg cikti_temiz.jpg --quality 95
```

**Çıkış kodları (*Exit Codes*):**

| Kod | Anlam |
| --- | --- |
| `0` | İncelemede uyarı bulunmadı veya temiz kopya başarıyla oluşturuldu. |
| `1` | `inspect` komutunda en az bir inceleme uyarısı bulundu. |
| `2` | Hata (geçersiz JPEG, boyut/piksel sınırı aşımı, bozuk ICC profili veya hedef dosyanın zaten var olması). |

---

## Mimari ve Çalışma Akışı

```text
main.py (GUI) veya metadata.py (CLI)
  └─► Sınırlı JPEG çözücü (≤ 50 MiB, ≤ 30 MP, DecompressionBomb koruması)
        └─► EXIF yönünü piksellere uygula (exif_transpose)
              └─► Gömülü ICC profili varsa sRGB'ye dönüştür (hatada iptal)
                    └─► Taze piksel tamponuna kopyala (metadata aktarımı yok)
                          └─► JPEG kodlayıcı (kalite: 95/90/85; RGB için subsampling=0)
                                └─► Bellek içi doğrulama (EXIF / APP / COM / ekstra info = 0)
                                      └─► Yeni dosyaya yaz (O_EXCL / 'xb' — üzerine yazma yok)
```

### Proje Yapısı

```text
PaylasimFreni/
├── main.py                  # Tkinter masaüstü arayüzü, önizleme kartı ve yardımcı biçimlendiriciler
├── metadata.py              # Sınırlı JPEG metadata inceleme, temizleme motoru, önizleme ve CLI
├── requirements.txt         # Tek bağımlılık: Pillow>=10.0.0,<13.0.0
├── examples/
│   ├── generate.py          # Sentetik demo JPEG üreticisi
│   ├── metadata_demo.jpg    # Örnek EXIF/GPS/yorum içeren sentetik JPEG
│   └── clean_demo.jpg       # Temiz örnek JPEG
├── tests/
│   └── test_metadata.py     # Birim, güvenlik, ICC, gri ton, Windows XP EXIF, CLI ve canlı GUI testleri
├── assets/
│   ├── demo.gif             # Canlı uygulama arayüzü tanıtım GIF'i
│   └── screenshot.png       # Uygulama ekran görüntüsü
├── .github/workflows/ci.yml # Windows, Linux ve macOS otomatik test hattı (Python 3.11–3.13)
├── TEST_RESULTS.md          # Yerel doğrulama kayıtları
└── LICENSE                  # Özel Lisans — Tüm Hakları Saklıdır
```

---

## Sınırlar ve Güvenlik İlkeleri

- **Yalnızca JPEG:** İnceleme yalnızca JPEG içindir; temiz kopya üretimi **RGB ve gri tonlu (`L`)** JPEG dosyalarını destekler (`CMYK` reddedilir). Sınırlar: **50 MiB** ve **30 megapiksel**.
- **Yeniden kodlama kayıplıdır:** Kalite `95` yüksek görsel doğruluk sunar ancak orijinalle birebir bit eşitliği sağlamaz; renk profili dönüşümü nedeniyle hafif ton farkları oluşabilir.
- **Görsel anonimleştirme yapmaz:** Fotoğrafın içindeki yüz, plaka, adres tabelası, kimlik kartı gibi görsel bilgileri gizlemez. Steganografi tespit etmez ve tam anonimlik garantisi vermez.
- **Teknik başlıklar:** Temizlenen JPEG'de yalnızca standart teknik `JFIF` başlığı bulunabilir; EXIF, GPS, yorum, ICC ve ekstra `APP` segmentleri doğrulanarak kaldırılır.

---

## Test ve Doğrulama

Sentetik demo görsellerini yeniden üretmek için (gerçek mülk veya kişisel veri içermez; GPS değerleri `0,0` olarak üretilir):

```bash
python examples/generate.py
```

Tüm birim, CLI ve canlı Tkinter GUI testlerini çalıştırmak için:

```bash
python -m unittest discover -s tests -v
```

---

## Yol Haritası (Planlanan Ek Özellikler)

### v0.2.0 — Kullanılabilirlik ve Format Genişletme
- [x] **Küçük önizleme (*thumbnail*) ve yön kontrolü:** Seçilen fotoğrafın EXIF yönü uygulanmış önizlemesi ve durum rozeti.
- [x] **Windows XP & UserComment çözümleme:** UTF-16LE `XPAuthor`/`XPComment` ve `UserComment` alanlarının okunabilir gösterimi.
- [ ] **Sürükle-bırak desteği:** Fotoğrafı doğrudan pencereye bırakarak anında inceleme.
- [ ] **PNG ve WebP desteği:** `tEXt` / `iTXt` / `zTXt` ve XMP/EXIF alanlarını inceleyip temizleme.
- [ ] **Taşınabilir Windows `.exe` paketi:** GitHub Releases üzerinden Python kurulumu gerektirmeyen tek dosya sürüm.

### v0.3.0 — Toplu İşleme ve Gelişmiş Seçenekler
- [ ] **Klasör / toplu temizleme modu:** Birden fazla JPEG'i tek seferde yeni bir hedef klasöre temizleyerek kopyalama ve özet rapor alma.
- [ ] **Kayıpsız (*lossless*) segment temizleme seçeneği:** Pikselleri yeniden kodlamadan yalnızca metadata segmentlerini ayıklama modu (opsiyonel).
- [ ] **Seçici alan koruma:** İsteğe bağlı olarak yalnızca telif (`Copyright`) alanını koruyup geri kalan tüm EXIF/GPS verilerini silme.

### v1.0.0 — Çoklu Format, Raporlama ve Dil Desteği
- [ ] **HEIC / AVIF desteği:** Mobil telefon fotoğrafları için isteğe bağlı eklenti desteği.
- [ ] **İngilizce / Türkçe arayüz seçimi:** Uluslararası kullanıcılar için çift dil desteği.
- [ ] **Öncesi / Sonrası karşılaştırma raporu:** Dosya boyutu ve kaldırılan alanların dışa aktarılabilir Markdown/HTML özeti.

---

## Geri Bildirim ve Hata Bildirimi

Hata bildirimleri veya özellik önerileri için GitHub **Issues** bölümünü kullanabilirsiniz.

---

## Lisans

**ÖZEL LİSANS — TÜM HAKLAR SAKLIDIR**

Telif Hakkı (c) 2026 Seydi Eryılmaz ([@seydivakkas](https://github.com/seydivakkas)).
Ayrıntılar için [LICENSE](LICENSE) dosyasına bakınız. Bu yazılım yalnızca görüntüleme ve kişisel öğrenim amacıyla paylaşılmıştır; yazarın açık yazılı izni olmaksızın kopyalanamaz, değiştirilemez, dağıtılamaz veya ticari/ticari olmayan projelerde kullanılamaz.

*Not: Üçüncü taraf bağımlılık olan **Pillow** kendi lisansına (MIT-CMU) tabidir.*
