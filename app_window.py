"""Video Downloader as a real desktop app: its own window and a tray icon, all in Python.

The server runs inside this program, the page opens in its own window (pywebview, on the
same WebView2 engine as Microsoft Edge), and a tray icon by the clock shows the app is
running. Closing the window hides it to the tray, so the browser extension keeps working;
"Quit" in the tray menu stops everything. Starting it again while it runs brings the
window back instead of starting a second copy.

Run:    pythonw app_window.py      (pythonw: no console window)
Needs:  pip install pywebview pystray     (Windows)
"""

import ctypes
import os
import subprocess
import sys
import threading
import urllib.request

import desktop  # shared start-up: data folder, log file, quiet helper processes, port checks

APP_NAME = desktop.APP_NAME
PORT = desktop.PORT
HERE = os.path.dirname(os.path.abspath(__file__))
ICON_ICO = os.path.join(HERE, "desktop", "app.ico")
ICON_PNG = os.path.join(HERE, "static", "icon.png")
SHOW_PATH = "/api/desktop/show"  # a second launch asks the running app to show its window
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def downloads_dir() -> str:
    """The user's Downloads folder (it may have been moved, so ask Windows)."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
            return winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Downloads")


# --- Start with Windows: one value in the user's "Run" list -----------------------------------
def start_command() -> str:
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if desktop.FROZEN or not os.path.isfile(pythonw):
        return f'"{sys.executable}"'
    return f'"{pythonw}" "{os.path.abspath(__file__)}"'


def starts_with_windows() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_start_with_windows(on: bool):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, start_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


# --- second launch ----------------------------------------------------------------------------
def ask_running_app_to_show() -> bool:
    """True if this app is already running and brought its window to the front."""
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}{SHOW_PATH}", method="POST")
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


class App:
    def __init__(self):
        self.window = None
        self.tray = None
        self.httpd = None
        self.quitting = False
        self._handlers = []  # keep download handlers alive while their download runs

    # --- server ---
    def start_server(self) -> str:
        """Start the server in a background thread. Returns its address."""
        import app as server  # after desktop's set-up (data folder, quiet helper processes)
        from werkzeug.serving import make_server

        server.purge_old_jobs()

        @server.app.post(SHOW_PATH)
        def _show():
            from flask import request

            if request.remote_addr != "127.0.0.1":
                return "", 403
            self.show()
            return {"ok": True}

        port = desktop.free_port(PORT)
        self.httpd = make_server("127.0.0.1", port, server.app, threaded=True)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"{APP_NAME} on http://127.0.0.1:{port}  ffmpeg: {server.FFMPEG_PATH or 'not found'}")
        return f"http://127.0.0.1:{port}/"

    # --- window ---
    def show(self):
        if self.window:
            self.window.show()
            self.window.restore()  # un-minimise
            self.window.on_top = True  # bring it to the front, then let other windows over it
            self.window.on_top = False

    def on_closing(self):
        """The window's X hides it to the tray; only Quit really closes it."""
        if self.quitting:
            return True
        # hide just after this handler returns: hiding during the close itself does nothing
        threading.Timer(0.05, self.window.hide).start()
        if not getattr(self, "_told", False):
            self._told = True
            self.notify("Still running", f"{APP_NAME} is in the tray by the clock. Right-click it to quit.")
        return False

    def quit(self, *_):
        self.quitting = True
        if self.tray:
            self.tray.stop()
        if self.window:
            self.window.destroy()

    # --- tray ---
    def notify(self, title: str, message: str):
        try:
            if self.tray:
                self.tray.notify(message, title)
        except Exception as e:  # noqa: BLE001  (a missed notification must not break anything)
            print("notify failed:", e)

    def start_tray(self):
        import pystray
        from PIL import Image

        def toggle_start(item):
            try:
                set_start_with_windows(not starts_with_windows())
            except OSError as e:
                self.notify("Couldn't change that", str(e))

        menu = pystray.Menu(
            pystray.MenuItem("Open Video Downloader", lambda: self.show(), default=True),
            pystray.MenuItem("Open download folder", lambda: os.startfile(downloads_dir())),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start with Windows", toggle_start, checked=lambda item: starts_with_windows()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self.quit),
        )
        image = Image.open(ICON_PNG if os.path.isfile(ICON_PNG) else ICON_ICO)
        self.tray = pystray.Icon("VideoDownloader", image, f"{APP_NAME} – running", menu)
        self.tray.run_detached()

    # --- downloads: save to Downloads (Edge's download list shows progress), tell when done ---
    def watch_downloads(self):
        try:
            from webview.platforms.edgechromium import EdgeChrome
        except Exception as e:  # noqa: BLE001
            print("download watch unavailable:", e)
            return
        app = self

        def on_download_starting(chrome, sender, args):
            op = args.DownloadOperation  # saved to Downloads under a unique name by WebView2

            def changed(s, e):
                state = str(op.State)
                name = os.path.basename(str(op.ResultFilePath))
                if state == "Completed":
                    app.notify("Download finished", name)
                elif state == "Interrupted":
                    app.notify("Download stopped", f"{name}: {op.InterruptReason}")
                if state != "InProgress" and changed in app._handlers:
                    app._handlers.remove(changed)

            app._handlers.append(changed)
            op.StateChanged += changed

        EdgeChrome.on_download_starting = on_download_starting

    def run(self):
        import webview

        url = self.start_server()
        if os.name == "nt":  # its own taskbar button and icon, not Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VideoDownloader.App")
        self.watch_downloads()
        self.window = webview.create_window(APP_NAME, url, width=1440, height=920, min_size=(900, 600))
        self.window.events.closing += self.on_closing
        webview.start(self.start_tray, private_mode=False, icon=ICON_ICO,
                      storage_path=os.path.join(desktop.DATA, "webview"))
        # window gone (Quit): stop the server too
        self.quitting = True
        if self.tray:
            self.tray.stop()
        if self.httpd:
            self.httpd.shutdown()


def main():
    if ask_running_app_to_show():
        return
    if desktop.already_running(PORT):  # something else (e.g. "python desktop.py") holds the port
        subprocess.Popen([sys.executable, os.path.join(HERE, "desktop.py")])
        return
    App().run()


if __name__ == "__main__":
    main()
