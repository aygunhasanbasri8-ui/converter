from __future__ import annotations

import copy
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from .errors import QuietLogger, readable_error
from .jobs import JobStore

BASE_OPTIONS: dict[str, Any] = {
    "quiet": True,
    "no_warnings": True,
    "noplaylist": True,
}

FORMAT_OPTIONS: dict[str, dict[str, Any]] = {
    "mp3": {
        "format": "bestaudio/best",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            },
            {"key": "FFmpegMetadata"},
        ],
    },
    "mp4": {
        "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b[ext=mp4]/b",
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegMetadata"}],
    },
}


def _auth_options() -> dict[str, Any]:
    """Bot kontrolünü aşmak için isteğe bağlı çerez: Netscape biçimli dosya ya da tarayıcı adı."""
    cookie_file = os.environ.get("CONVERTER_COOKIES")
    if cookie_file:
        return {"cookiefile": cookie_file}
    browser = os.environ.get("CONVERTER_COOKIES_FROM_BROWSER")
    if browser:
        return {"cookiesfrombrowser": (browser,)}
    return {}


def mp4_format(max_height: int | None) -> str:
    """Seçilen yüksekliği aşmayan en iyi video + ses; hiçbiri yoksa yine de en iyisi.

    Sondaki "/b" bilerek: bazı sitelerde yükseklik bilgisi yok, filtre her şeyi
    elerse indirme hata vermek yerine eldeki en iyi dosyayı alsın.
    """
    if not max_height:
        return FORMAT_OPTIONS["mp4"]["format"]
    h = f"[height<={max_height}]"
    return f"bv*{h}[ext=mp4]+ba[ext=m4a]/bv*{h}+ba/b{h}[ext=mp4]/b{h}/b"


def available_qualities(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Videonun sunduğu yükseklikler (büyükten küçüğe) ve tahmini dosya boyutu."""
    formats = data.get("formats") or []

    def size(f: dict[str, Any]) -> int | None:
        return f.get("filesize") or f.get("filesize_approx")

    audio_sizes = [
        size(f)
        for f in formats
        if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none") and size(f)
    ]
    audio = max(audio_sizes) if audio_sizes else 0

    best: dict[int, dict[str, Any]] = {}
    for f in formats:
        height = f.get("height")
        if not height or f.get("vcodec") in (None, "none"):
            continue
        current = best.get(height)
        if current is None or (f.get("tbr") or 0) > (current.get("tbr") or 0):
            best[height] = f

    qualities = []
    for height in sorted(best, reverse=True):
        video = size(best[height])
        # Ses ayrı bir akışsa birleştirince eklenecek; tek dosyalık biçimde zaten içinde
        has_audio = best[height].get("acodec") not in (None, "none")
        total = video + (0 if has_audio else audio) if video else None
        qualities.append({"height": height, "size": total})
    return qualities


# İndirme yarıda kalırsa geride bunlar kalıyor, çıktı sanılmasın.
PARTIAL_SUFFIXES = {".part", ".ytdl", ".tmp"}

# Kalite listesi için alınan bilgi indirmede de kullanılıyor; siteye ikinci kez sormak hem yavaş
# hem de YouTube'un bot kontrolüne takılma ihtimalini artırıyor.
INFO_TTL_SECONDS = 10 * 60
INFO_CACHE_SIZE = 20


class DownloadService:
    def __init__(self, download_dir: Path, jobs: JobStore) -> None:
        self._download_dir = download_dir
        self._jobs = jobs
        self._info: dict[str, tuple[float, dict[str, Any]]] = {}
        self._info_lock = threading.Lock()

    def inspect(self, url: str) -> dict[str, Any]:
        cached = self._cached_info(url)
        if cached is not None:
            return cached
        data = _extract(url, {}, download=False)
        # Liste sonuçlarında tek video yok, onlar indirirken yeniden okunuyor.
        if isinstance(data, dict) and data.get("formats"):
            with self._info_lock:
                self._info[url] = (time.monotonic(), data)
                while len(self._info) > INFO_CACHE_SIZE:
                    del self._info[next(iter(self._info))]
        return _first_entry(data)

    def _cached_info(self, url: str) -> dict[str, Any] | None:
        with self._info_lock:
            saved_at, data = self._info.get(url, (0.0, None))
            if data is None:
                return None
            if time.monotonic() - saved_at > INFO_TTL_SECONDS:
                del self._info[url]
                return None
            return data

    def _fetch(self, url: str, options: dict[str, Any]) -> Any:
        info = self._cached_info(url)
        if info is not None:
            try:
                return _download_known(info, options)
            except Exception as error:
                # Dosya adreslerinin süresi dolmuş olabilir; yalnızca o durumda baştan sor.
                if "HTTP Error 403" not in str(error) and "HTTP Error 410" not in str(error):
                    raise
                with self._info_lock:
                    self._info.pop(url, None)
        return _extract(url, options, download=True)

    def download(self, job_id: str, url: str, output_format: str, max_height: int | None = None) -> None:
        target_dir = self._download_dir / job_id
        target_dir.mkdir(parents=True, exist_ok=True)

        try:
            data = self._fetch(url, self._options(target_dir, output_format, job_id, max_height))

            output = _find_output(target_dir, output_format)
            if output is None:
                raise RuntimeError("Çıktı dosyası oluşmadı.")

            self._jobs.update(
                job_id,
                state="ready",
                percent=100.0,
                path=str(output),
                filename=output.name,
                size=output.stat().st_size,
                title=_first_entry(data).get("title") or output.stem,
            )
        except Exception as error:
            shutil.rmtree(target_dir, ignore_errors=True)
            self._jobs.update(job_id, state="error", error=readable_error(error))

    def _options(
        self, target_dir: Path, output_format: str, job_id: str, max_height: int | None = None
    ) -> dict[str, Any]:
        def progress_hook(data: dict[str, Any]) -> None:
            status = data.get("status")
            if status == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                downloaded = data.get("downloaded_bytes") or 0
                self._jobs.update(
                    job_id,
                    state="downloading",
                    percent=round(downloaded / total * 100, 1) if total else None,
                    downloaded=downloaded,
                    total=total,
                    speed=data.get("speed"),
                    eta=data.get("eta"),
                )
            elif status == "finished":
                self._jobs.update(job_id, state="processing", percent=100.0, speed=None, eta=None)

        # Sabit tablo işler arasında paylaşılıyor, yt-dlp'ye kopyası gitsin.
        format_options = copy.deepcopy(FORMAT_OPTIONS["mp3" if output_format == "mp3" else "mp4"])
        if output_format == "mp4":
            format_options["format"] = mp4_format(max_height)
        return {
            "outtmpl": str(target_dir / "%(title).150B.%(ext)s"),
            "windowsfilenames": True,
            "noprogress": True,
            "progress_hooks": [progress_hook],
            "retries": 3,
            "fragment_retries": 3,
            "concurrent_fragment_downloads": 4,
            "overwrites": True,
            **format_options,
        }


def _extract(url: str, options: dict[str, Any], download: bool) -> Any:
    # yt-dlp ağır bir import; testler ve uygulamanın açılışı ona bağlı kalmasın.
    from yt_dlp import YoutubeDL

    with YoutubeDL({**BASE_OPTIONS, **_auth_options(), "logger": QuietLogger(), **options}) as ydl:
        return ydl.extract_info(url, download=download)


def _download_known(info: dict[str, Any], options: dict[str, Any]) -> Any:
    """Daha önce okunmuş video bilgisiyle indirir (yt-dlp'nin --load-info-json yolu)."""
    from yt_dlp import YoutubeDL

    with YoutubeDL({**BASE_OPTIONS, **_auth_options(), "logger": QuietLogger(), **options}) as ydl:
        # Önceki biçim seçimi özel alanlarda duruyor; temizlenmezse yeni seçime karışır.
        clean = ydl.sanitize_info(copy.deepcopy(info), remove_private_keys=True)
        return ydl.process_ie_result(clean, download=True)


def _first_entry(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    entries = data.get("entries")
    if isinstance(entries, list) and entries:
        first = entries[0]
        return first if isinstance(first, dict) else {}
    return data


def _find_output(target_dir: Path, output_format: str) -> Path | None:
    candidates = [
        path
        for path in target_dir.iterdir()
        if path.is_file() and path.suffix.lower() not in PARTIAL_SUFFIXES
    ]
    if not candidates:
        return None
    exact = [path for path in candidates if path.suffix.lower() == f".{output_format}"]
    return max(exact or candidates, key=lambda path: path.stat().st_size)
