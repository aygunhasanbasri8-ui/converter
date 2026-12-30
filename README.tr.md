# Video İndirici

[English](README.md) | Türkçe

[![CI](https://github.com/aygunhasanbasri8-ui/converter/actions/workflows/ci.yml/badge.svg)](https://github.com/aygunhasanbasri8-ui/converter/actions/workflows/ci.yml)

Bağlantısını verdiğin videoyu **MP4** (video + ses) ya da **MP3** (192 kbps ses)
olarak indiren, tamamen kendi makinende çalışan küçük bir uygulama. İndirmeyi
yt-dlp, dönüştürmeyi ffmpeg yapıyor.

## Özellikler

- MP4 için kalite seçimi (sitenin sunduklarından 1080p, 720p... ve tahmini boyut).
- Bağlantıdan MP4 (en iyi video + ses) ya da MP3 (192 kbps) indirme.
- Bağlantı yapıştırılınca başlık, yükleyen, süre ve kapak görselini gösterme.
- İndirme ilerlemesi, hız ve kalan süre; MP3 dönüştürme ve MP4 birleştirme aşamaları ayrı gösterilir.
- İşler arka planda bir worker havuzunda çalışır, fazlası sırada bekler.
- Windows'ta biten dosya doğrudan İndirilenler klasörüne kaydedilir; diğer sistemlerde tarayıcıyla kaydedilir ve bir saat sonra silinir.
- Anlaşılır Türkçe hata mesajları (özel video, desteklenmeyen bağlantı, ffmpeg eksik vb.).
- Yalnızca `127.0.0.1` üzerinde dinler.

Yığın: FastAPI, Uvicorn, yt-dlp, pydantic, ffmpeg.

## Kurulum

ffmpeg şart; MP3 dönüşümü ve MP4'te ses ile görüntünün birleştirilmesi onunla
yapılıyor.

| Sistem | Komut |
|---|---|
| Windows | `winget install Gyan.FFmpeg` |
| macOS | `brew install ffmpeg` |
| Ubuntu | `sudo apt install ffmpeg` |

Sonra Python paketlerini kurup uygulamayı başlat:

```bash
pip install -r requirements.txt
python main.py
```

Tarayıcıda `http://127.0.0.1:8000` adresini aç.

Testler için:

```bash
python -m unittest discover -s tests
```

Kod stili ruff ile denetleniyor (`ruff check . && ruff format --check .`); GitHub Actions her push ve pull request'te ikisini ve testleri çalıştırıyor, Dependabot da yt-dlp'yi güncel tutuyor.

## HTTP uçları

| Metot | Yol | Açıklama |
|---|---|---|
| GET | `/` | Arayüz |
| POST | `/api/info` | Gövde: `{"url": ...}`. Başlık, yükleyen, süre, kapak görseli ve `qualities` (mevcut çözünürlükler ve tahmini boyut) döner |
| POST | `/api/download` | Gövde: `{"url": ..., "format": "mp4" \| "mp3", "quality": 720}`. `quality` MP4 için en yüksek çözünürlük (isteğe bağlı, MP3'te yok sayılır). `{"job_id": ...}` döner |
| GET | `/api/progress/{job_id}` | İşin durumu (`queued`, `downloading`, `processing`, `ready`, `error`) ve ilerleme |
| GET | `/api/events/{job_id}` | Aynı iş kaydı Server-Sent Events akışı olarak: her değişiklikte bir olay, iş `ready` ya da `error` olunca kapanır |
| GET | `/api/file/{job_id}` | Hazır dosyayı indirir |
| POST | `/api/reveal/{job_id}` | Kaydedilen dosyayı Dosya Gezgini'nde gösterir (Windows) |

## Yapı

- `main.py`: Uvicorn'u başlatır.
- `app/main.py`: FastAPI uygulaması ve HTTP uçları.
- `app/downloader.py`: yt-dlp ayarları, indirme ve çıktı dosyasının bulunması.
- `app/jobs.py`: İş kayıtları, worker havuzu ve eski dosyaların temizliği.
- `app/models.py`: İstek modelleri ve URL doğrulaması.
- `app/errors.py`: yt-dlp hatalarını kullanıcının anlayacağı mesajlara çevirir.
- `app/config.py`: Dizinler, süreler ve worker sayısı.
- `static/index.html`: Arayüz.

Her indirme `downloads/_gecici/<job_id>/` altında hazırlanır. Windows'ta oradan İndirilenler
klasörüne taşınır; diğer sistemlerde bir saat sonra silinir. Aynı
anda en fazla `MAX_WORKERS` kadar indirme çalışır, fazlası sırada bekler.

## Akış

1. Bağlantı yapıştırılınca `POST /api/info` başlık, süre ve kapak görselini getirir.
2. `POST /api/download` bir iş kaydı açar ve indirmeyi worker havuzuna verir.
3. Arayüz `GET /api/events/{job_id}` akışını (Server-Sent Events) izler: sunucu her değişikliği kendisi
   gönderir, tekrar tekrar istek atılmaz. Tarayıcı ya da aradaki bir proxy akışı açık tutamazsa
   `GET /api/progress/{job_id}` ucunu 600 ms'de bir yoklamaya düşer.
4. İş bitince dosya `GET /api/file/{job_id}` üzerinden kaydedilir.

MP4 seçiliyken kaynakta MP4 yoksa yt-dlp eldeki en iyi biçimi indirir; dosya
uzantısı o yüzden farklı olabilir.

## Ayarlar

| Ayar | Dosya |
|---|---|
| MP3 bit hızı (192 kbps), MP4 kalite seçimi | `app/downloader.py` |
| Dosya saklama süresi (1 saat), temizlik aralığı (5 dk), worker sayısı (2) | `app/config.py` |
| Port (8000) | `main.py` |
| Kayıt klasörü: `CONVERTER_OUTPUT_DIR=/yol/klasor` | ortam değişkeni |
| YouTube çerezi: `CONVERTER_COOKIES=/yol/cookies.txt` ya da `CONVERTER_COOKIES_FROM_BROWSER=chrome` | ortam değişkeni |

YouTube "bot olmadığını doğrula" derse bu genelde geçici bir IP kısıtı; birkaç dakika sonra
tekrar dene. Sürerse yt-dlp'yi güncelle (`pip install -U "yt-dlp[default]"`) ve deno kur:
YouTube'un JS meydan okumasını yt-dlp deno ile çözüyor. Son çare çerez vermek.

Sunucu bilerek yalnızca `127.0.0.1` üzerinde dinliyor. Ağa açacaksan önce kimlik
doğrulama, erişim kontrolü ve daha sıkı kaynak sınırları eklemen gerekir; yoksa
ağdaki herkes senin makinen üzerinden istediği adrese istek attırabilir.

Arayüz yazı tiplerini Google Fonts'tan yüklüyor; yani indirme yerelde yapılsa da sayfa açılırken
Google'a bir istek gidiyor.

Şu an repoda CI iş akışı ve Docker imajı yok.

## Not

Sadece sana ait ya da indirilmesine izin verilen içerikler için kullan.
Platformların kullanım şartlarına ve telif kurallarına uymak senin sorumluluğunda.

## Lisans

[MIT](LICENSE)
