"""Builds dist/Video-Downloader-Lite.zip: the app's source plus launchers, for computers that
already have Python 3.10+. A few MB instead of a few hundred; missing libraries, ffmpeg and Deno
are installed on first start (see desktop/lite/lite_launch.py).

    python desktop/build_lite.py
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LITE = os.path.join(ROOT, "desktop", "lite")
OUT = os.path.join(ROOT, os.environ.get("VD_DIST", "dist"), "Video-Downloader-Lite.zip")
TOP = "Video Downloader Lite"
README = """Video Downloader Lite
=====================

For computers that already have Python 3.10 or newer (python.org, or Homebrew on a Mac).
No Python? Use the full app instead: Video-Downloader-Setup.exe (Windows) or the .dmg (Mac).

Windows: double-click "Start Video Downloader.bat".
Mac:     double-click "Start Video Downloader.command" (the first time: right-click > Open > Open).
Linux:   bash "Start Video Downloader.command"

The first start checks what this computer already has. If something is missing (Python
libraries, ffmpeg, Deno), it is installed once into a ".venv" folder here; that needs the
internet and takes up to ~10 minutes. Nothing else on the computer is changed. Later starts are quick.

The app opens in its own Chrome, Edge or Brave window. Leave the black (Terminal) window
open while you use it; to quit, close the Video Downloader window.
To remove it, delete this folder.
"""


def add(z, src, arc, mode=0o644, newline=None):
    data = open(src, "rb").read()
    if newline:  # launchers need their system's line endings
        data = data.replace(b"\r\n", b"\n").replace(b"\n", newline)
    info = zipfile.ZipInfo(f"{TOP}/{arc}", date_time=(2026, 1, 1, 0, 0, 0))
    info.external_attr = (0o100000 | mode) << 16  # regular file + permissions (keeps .command executable)
    info.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(info, data)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with zipfile.ZipFile(OUT, "w") as z:
        for name in ("app.py", "desktop.py", "mcp_server.py", "requirements.txt"):
            add(z, os.path.join(ROOT, name), name)
        for folder in ("templates", "static"):
            for dirpath, _, files in os.walk(os.path.join(ROOT, folder)):
                for f in files:
                    path = os.path.join(dirpath, f)
                    add(z, path, os.path.relpath(path, ROOT).replace(os.sep, "/"))
        add(z, os.path.join(LITE, "lite_launch.py"), "lite_launch.py")
        add(z, os.path.join(LITE, "Start Video Downloader.bat"), "Start Video Downloader.bat", newline=b"\r\n")
        add(z, os.path.join(LITE, "Start Video Downloader.command"), "Start Video Downloader.command",
            mode=0o755, newline=b"\n")
        info = zipfile.ZipInfo(f"{TOP}/README.txt", date_time=(2026, 1, 1, 0, 0, 0))
        info.external_attr = (0o100644) << 16
        z.writestr(info, README.replace("\n", "\r\n"))
    print(f"Lite: {OUT} ({os.path.getsize(OUT) // 1024} KB)")


if __name__ == "__main__":
    sys.exit(main())
