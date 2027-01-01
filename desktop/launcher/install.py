"""One-time set-up: lets the browser extension start Video Downloader by itself.

Run it again if the panel says auto-start isn't set up (for example after loading the
extension in another browser). Registers launcher.bat as a "native messaging host" for Chrome, Edge, Brave and Chromium
(per user, no admin rights). Run it again after moving the project folder or changing Python.
    python desktop/launcher/install.py              set up
    python desktop/launcher/install.py --remove     undo
"""
import glob
import json
import os
import sys
import winreg

NAME = "com.videodownloader.launcher"
EXTENSION_ID = "oeniodpmibfjhddgilnmkfijjaoaebbl"  # fixed by the "key" in extension/manifest.json
HERE = os.path.dirname(os.path.abspath(__file__))
EXTENSION_DIR = os.path.normcase(os.path.join(os.path.dirname(os.path.dirname(HERE)), "extension"))
PROFILES = [r"Google\Chrome\User Data", r"Microsoft\Edge\User Data",
            r"BraveSoftware\Brave-Browser\User Data", r"Chromium\User Data"]
BROWSERS = {
    "Chrome": r"Software\Google\Chrome\NativeMessagingHosts",
    "Edge": r"Software\Microsoft\Edge\NativeMessagingHosts",
    "Brave": r"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts",
    "Chromium": r"Software\Chromium\NativeMessagingHosts",
}


def loaded_ids() -> set[str]:
    """IDs this project's extension already has in the browsers. A browser can keep an unpacked
    extension's first ID even after the fixed "key" was added, so trust those too."""
    ids = set()
    local = os.environ.get("LOCALAPPDATA", "")
    for root in PROFILES:
        for f in glob.glob(os.path.join(local, root, "*", "*Preferences")):
            try:
                with open(f, encoding="utf-8") as fh:
                    settings = json.load(fh).get("extensions", {}).get("settings", {}) or {}
            except (OSError, ValueError, AttributeError):
                continue
            for ext_id, ext in settings.items():
                path = ext.get("path") if isinstance(ext, dict) else None
                if path and os.path.normcase(os.path.abspath(path)) == EXTENSION_DIR:
                    ids.add(ext_id)
    return ids


def install():
    bat = os.path.join(HERE, "launcher.bat")
    with open(bat, "w", encoding="ascii", newline="\r\n") as f:  # Python found now, fixed for later
        f.write(f'@echo off\n"{sys.executable}" "%~dp0launcher.py" %*\n')
    ids = sorted({EXTENSION_ID} | loaded_ids())
    manifest = os.path.join(HERE, f"{NAME}.json")
    with open(manifest, "w", encoding="utf-8") as f:
        json.dump({"name": NAME, "description": "Starts Video Downloader", "path": bat,
                   "type": "stdio", "allowed_origins": [f"chrome-extension://{i}/" for i in ids]}, f, indent=2)
    for browser, key in BROWSERS.items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{key}\{NAME}") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, manifest)
        print(f"Set up for {browser}")
    print("Extension IDs allowed:", ", ".join(ids))
    print("Done. Reload the extension, then open its panel: it starts the app when needed.")


def remove():
    for browser, key in BROWSERS.items():
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{key}\{NAME}")
            print(f"Removed from {browser}")
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else install()
