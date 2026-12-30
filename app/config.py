import os
import shutil
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
# İndirme sürerken kullanılan geçici alan; biten dosya buradan OUTPUT_DIR'e taşınır.
DOWNLOAD_DIR = BASE_DIR / "downloads" / "_gecici"
STALE_WORK_SECONDS = 24 * 60 * 60
JOB_TTL_SECONDS = 60 * 60
CLEANUP_INTERVAL_SECONDS = 300
MAX_WORKERS = 2


def _windows_downloads() -> Path:
    """İndirilenler klasörü başka yere taşınmış olabilir, gerçek yeri kayıt defterinde."""
    import winreg

    key_path = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")
        return Path(os.path.expandvars(value))
    except OSError:
        return Path.home() / "Downloads"


def _output_dir() -> Path | None:
    """Biten dosyanın konacağı klasör. None ise (ör. Docker) dosyayı tarayıcı kaydeder."""
    custom = os.environ.get("CONVERTER_OUTPUT_DIR")
    if custom:
        return Path(custom)
    return _windows_downloads() if sys.platform == "win32" else None


OUTPUT_DIR = _output_dir()


def ensure_directories() -> None:
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    # Program indirme sırasında kapanırsa yarım dosyalar kalıyor; yalnızca eskileri sil.
    limit = time.time() - STALE_WORK_SECONDS
    for path in DOWNLOAD_DIR.iterdir():
        if path.is_dir() and path.stat().st_mtime < limit:
            shutil.rmtree(path, ignore_errors=True)
