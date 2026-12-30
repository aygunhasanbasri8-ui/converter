"""Uygulamayı konsolsuz başlatır, kendi penceresinde açar, pencere kapanınca kapatır."""

import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("CONVERTER_PORT", "8765"))
URL = f"http://{HOST}:{PORT}"
FIRST_PAGE_SECONDS = 60
CLOSE_AFTER_SECONDS = 8  # sayfa yenilenirken kapanmasın


def is_running() -> bool:
    with socket.socket() as connection:
        connection.settimeout(0.5)
        return connection.connect_ex((HOST, PORT)) == 0


def open_window() -> None:
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.environ.get(variable, "")) / "Microsoft/Edge/Application/msedge.exe"
        if edge.is_file():
            subprocess.Popen([str(edge), f"--app={URL}", "--window-size=760,900"])
            return
    webbrowser.open(URL)


def main() -> None:
    if is_running():
        open_window()
        return

    os.chdir(BASE_DIR)
    # pythonw'de çıktı akışı yok; hata olursa bakılabilsin diye dosyaya yazılıyor.
    log = open(BASE_DIR / "converter.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    sys.stdout = sys.stderr = log

    import uvicorn

    from app import main as web

    server = uvicorn.Server(uvicorn.Config(web.app, host=HOST, port=PORT, log_level="warning"))

    def watch() -> None:
        while not server.started:
            time.sleep(0.1)
        open_window()
        deadline = time.monotonic() + FIRST_PAGE_SECONDS
        while time.monotonic() < deadline:
            time.sleep(1)
            # Pencere kapansa da süren indirme bitene kadar bekle.
            if web.open_pages or web.jobs.has_active():
                deadline = time.monotonic() + CLOSE_AFTER_SECONDS
        server.should_exit = True

    threading.Thread(target=watch, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
