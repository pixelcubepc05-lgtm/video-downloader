"""Updates for the installed Windows app, from this project's GitHub Releases.

The app asks GitHub for the latest release now and then. When its tag (v1.2.0) is newer than
the VERSION file, the app shows an "Update" button. Installing downloads the release's
Video-Downloader-Setup.exe, checks it against the release's .sha256 file, and runs it quietly;
Setup stops this app and opens the new one (see "/UPDATE" in desktop/installer.iss).

Only the installed app checks (from source you update with git). For testing, VD_UPDATE_URL
points the check at another address that answers like GitHub's "latest release".
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

REPO = "pixelcubeteamwork2-del/video-downloader"
TEST_URL = os.environ.get("VD_UPDATE_URL", "")
API = TEST_URL or f"https://api.github.com/repos/{REPO}/releases/latest"
TRUSTED = "" if TEST_URL else f"https://github.com/{REPO}/releases/download/"  # downloads only from there
SETUP = "Video-Downloader-Setup.exe"
ENABLED = bool(TEST_URL) or (getattr(sys, "frozen", False) and os.name == "nt")


def current_version() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(base, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0.0.0"


def parse(version: str) -> tuple:
    return (tuple(int(n) for n in re.findall(r"\d+", version)[:3]) + (0, 0, 0))[:3]  # "1.2" == "1.2.0"


state = {"current": current_version(), "available": None, "status": "idle", "percent": 0, "error": ""}
_lock = threading.Lock()


def _open(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "VideoDownloader-updater",
                                               "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def check():
    """Ask GitHub for the latest release. Returns (and remembers) it when it's newer, else None."""
    with _open(API) as r:
        release = json.load(r)
    version = str(release.get("tag_name", "")).lstrip("v")
    assets = {a.get("name"): a.get("browser_download_url", "") for a in release.get("assets", [])}
    setup, checksum = assets.get(SETUP, ""), assets.get(SETUP + ".sha256", "")
    newer = parse(version) > parse(state["current"])
    if newer and setup.startswith(TRUSTED) and checksum.startswith(TRUSTED) and setup and checksum:
        state["available"] = {"version": version, "notes": str(release.get("body") or "")[:4000],
                              "url": setup, "sha_url": checksum, "page": release.get("html_url", "")}
    else:
        state["available"] = None
    return state["available"]


def watch(on_found, every: int = 6 * 3600):
    """Check in the background soon after start, then every few hours; on_found(update) once per version."""
    def loop():
        told = None
        time.sleep(10)
        while True:
            try:
                found = check()
                if found and found["version"] != told:
                    told = found["version"]
                    on_found(found)
            except Exception as e:  # noqa: BLE001  (offline, GitHub busy...: try again later)
                print("update check failed:", e)
            time.sleep(every)

    if ENABLED:
        threading.Thread(target=loop, daemon=True).start()


def install(quit_app):
    """Download the new Setup.exe, check it, and run it quietly. Progress is in state."""
    with _lock:
        if state["status"] in ("downloading", "installing") or not state["available"]:
            return
        state.update(status="downloading", percent=0, error="")

    def run():
        new = state["available"]
        path = os.path.join(tempfile.gettempdir(), f"Video-Downloader-Setup-{new['version']}.exe")
        try:
            with _open(new["sha_url"]) as r:
                want = r.read().decode("ascii", "replace").split()[0].lower()
            digest = hashlib.sha256()
            with _open(new["url"], timeout=60) as r, open(path, "wb") as f:
                total, done = int(r.headers.get("Content-Length") or 0), 0
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if total:
                        state["percent"] = min(99, done * 100 // total)
            if digest.hexdigest() != want:
                raise RuntimeError("the download was damaged (its checksum doesn't match). Try again.")
            state.update(status="installing", percent=100)
            # /UPDATE: Setup opens the app again when it's done. It also stops this app first.
            subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE"],
                             creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            time.sleep(1)
            quit_app()
        except Exception as e:  # noqa: BLE001
            if os.path.isfile(path) and state["status"] != "installing":
                os.remove(path)
            state.update(status="error", error=str(e))

    threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":  # self-check of the version compare
    assert parse("v1.10.0") > parse("1.9.9") and parse("1.2.0") == parse("v1.2") == (1, 2, 0)
    assert not parse("1.1.0") > parse("1.1.0") and parse("") == (0, 0, 0)
    print("ok", state["current"])
