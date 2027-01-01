"""Starts Video Downloader when the browser extension asks (Chrome "native messaging").

The browser runs this through launcher.bat (from source; set up once with
python desktop/launcher/install.py) or as "Video Downloader.exe chrome-extension://..." (installed
app; Setup registers it). It sends one message and reads one answer. The app is started in the
tray (no window) and keeps running after this helper exits.
"""
import json
import os
import struct
import subprocess
import sys
import time

FROZEN = getattr(sys, "frozen", False)  # inside the installed Video Downloader.exe
HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(HERE))
APP = os.path.join(PROJECT, "app_window.py")
LOGS = os.path.join(os.environ.get("APPDATA", PROJECT), "Video Downloader", "logs") if FROZEN else HERE
LOG = os.path.join(LOGS, "launcher.log")          # what the launcher did (kept short)
APP_ERRORS = os.path.join(LOGS, "app_start.log")  # anything the app printed while starting


def log(*parts):
    try:
        if os.path.isfile(LOG) and os.path.getsize(LOG) > 200_000:
            os.remove(LOG)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, parts)) + "\n")
    except OSError:
        pass


def read_message():
    raw = sys.stdin.buffer.read(4)
    if len(raw) < 4:
        return None
    return json.loads(sys.stdin.buffer.read(struct.unpack("<I", raw)[0]) or b"{}")


def send(msg):
    data = json.dumps(msg).encode()
    sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
    sys.stdout.buffer.flush()


def start_app():
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if FROZEN:
        cmd = [sys.executable, "--tray"]
    else:
        cmd = [pythonw if os.path.isfile(pythonw) else sys.executable, APP, "--tray"]
    os.makedirs(LOGS, exist_ok=True)
    base = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    # Leave the browser's job, so closing the browser doesn't close the app; some setups forbid it.
    errors = open(APP_ERRORS, "w", encoding="utf-8")
    for name, flags in (("breakaway", base | subprocess.CREATE_BREAKAWAY_FROM_JOB), ("plain", base)):
        try:
            child = subprocess.Popen(cmd, cwd=PROJECT, creationflags=flags, close_fds=True,
                                     stdin=subprocess.DEVNULL, stdout=errors, stderr=errors)
            log("started", child.pid, name, cmd)
            return child
        except OSError as e:
            log("start failed", name, e)
            continue
    raise RuntimeError("Windows didn't let the app start.")


def crash_reason() -> str:
    """The last line of what the app printed, e.g. "ModuleNotFoundError: No module named 'webview'"."""
    try:
        with open(APP_ERRORS, encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f if l.strip()]
    except OSError:
        lines = []
    last = lines[-1] if lines else "it stopped right away"
    hint = ""
    if "No module named" in last:
        hint = " Install what's missing:  python -m pip install -r requirements.txt pywebview pystray"
    return f"The app stopped while starting: {last}.{hint}"


def main():
    msg = read_message() or {}
    log("asked", msg, "by", sys.argv[1:2])
    if msg.get("cmd") == "start":
        try:
            child = start_app()
        except Exception as e:  # noqa: BLE001
            log("error", e)
            send({"ok": False, "error": str(e)})
            return
        for _ in range(6):  # a broken set-up fails within a second or two: tell the panel why
            time.sleep(0.5)
            if child.poll() is not None:
                log("app exited early with code", child.returncode)
                send({"ok": False, "error": crash_reason()})
                return
        send({"ok": True})
        log("app still running after 3 s")
    else:
        send({"ok": False, "error": "unknown command"})


if __name__ == "__main__":
    main()
