"""Video Downloader as a real desktop app: its own window and a tray icon, all in Python.

The server runs inside this program, the page opens in its own window (pywebview, on the
same WebView2 engine as Microsoft Edge), and a tray icon by the clock shows the app is
running. Closing the window hides it to the tray, so the browser extension keeps working;
"Quit" in the tray menu stops everything. Starting it again while it runs brings the
window back instead of starting a second copy.

Run:    pythonw app_window.py      (pythonw: no console window)
        pythonw app_window.py --tray   (start in the tray, no window: used by the browser
                                        extension and by "Start with Windows")
Needs:  pip install pywebview pystray     (Windows)
"""

import ctypes
import json
import os
import subprocess
import sys
import threading
import urllib.request

if len(sys.argv) > 1 and sys.argv[1].startswith("chrome-extension://"):
    # The browser extension asks the installed app to start ("native messaging", see launcher.py).
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop", "launcher"))
    import launcher

    launcher.main()
    sys.exit(0)

import desktop  # shared start-up: data folder, log file, quiet helper processes, port checks
import updater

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
        return f'"{sys.executable}" --tray'
    return f'"{pythonw}" "{os.path.abspath(__file__)}" --tray'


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


def extension_version() -> str:
    """Version of the extension that came with this app, so the side panel can offer to reload."""
    folder = os.path.dirname(sys.executable) if desktop.FROZEN else HERE
    try:
        with open(os.path.join(folder, "extension", "manifest.json"), encoding="utf-8") as f:
            return json.load(f).get("version", "")
    except (OSError, ValueError):
        return ""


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

        # --- updates (updater.py): the state, and a button script on every page ---
        @server.app.get("/api/update")
        def _update_state():
            return {**updater.state, "enabled": updater.ENABLED, "extension_version": extension_version()}

        @server.app.post("/api/update/install")
        def _update_install():
            from flask import request

            # JSON only: other websites can't send that to this address without the browser asking first
            if request.remote_addr != "127.0.0.1" or not request.is_json:
                return {"error": "Not allowed."}, 403
            if not updater.state["available"]:
                return {"error": "No update available."}, 400
            updater.install(self.quit)
            return {"ok": True}

        @server.app.post("/api/update/check")
        def _update_check():
            from flask import request

            if request.remote_addr != "127.0.0.1" or not request.is_json:
                return {"error": "Not allowed."}, 403
            try:
                updater.check()
            except OSError as e:
                return {"error": f"GitHub didn't answer ({e})."}, 502
            return {**updater.state, "enabled": updater.ENABLED}

        # --- the app's own screens: a sidebar instead of the website's header (templates/_sidebar.html) ---
        # The app window opens /app, which marks its own browser storage with a cookie. Chrome has separate
        # storage, so pages opened there (e.g. the extension's "Open in editor") keep the website's style.
        def in_app() -> bool:
            from flask import request

            return request.cookies.get("vd_app") == "1"

        server.app.context_processor(lambda: {"desktop": in_app()})

        @server.app.get("/app")
        def _app_start():
            from flask import redirect

            resp = redirect("/download")
            resp.set_cookie("vd_app", "1", max_age=10 * 365 * 86400, httponly=True, samesite="Strict")
            return resp

        @server.app.before_request
        def _app_home():
            from flask import redirect, request

            if request.path == "/" and in_app():  # the website's landing page: the app starts on Download
                return redirect("/download")

        @server.app.get("/settings")
        def _settings():
            from flask import redirect, render_template

            return render_template("settings.html") if in_app() else redirect("/")

        @server.app.route("/api/desktop/startup", methods=["GET", "POST"])
        def _startup():
            from flask import request

            if request.method == "POST":
                if request.remote_addr != "127.0.0.1" or not request.is_json:
                    return {"error": "Not allowed."}, 403
                set_start_with_windows(bool((request.get_json(silent=True) or {}).get("on")))
            return {"on": starts_with_windows()}

        @server.app.post("/api/desktop/open-downloads")
        def _open_downloads():
            from flask import request

            if request.remote_addr != "127.0.0.1" or not request.is_json:
                return {"error": "Not allowed."}, 403
            os.startfile(downloads_dir())
            return {"ok": True}

        @server.app.after_request
        def _update_button(resp):
            if resp.mimetype == "text/html" and not resp.direct_passthrough:
                resp.set_data(resp.get_data().replace(
                    b"</body>", b'<script src="/static/update.js" defer></script></body>', 1))
            return resp

        port = desktop.free_port(PORT)
        self.httpd = make_server("127.0.0.1", port, server.app, threaded=True)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"{APP_NAME} on http://127.0.0.1:{port}  ffmpeg: {server.FFMPEG_PATH or 'not found'}")
        return f"http://127.0.0.1:{port}/app"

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
            pystray.MenuItem(lambda item: f"Update to {(updater.state['available'] or {}).get('version')}…",
                             lambda: self.show(), visible=lambda item: bool(updater.state["available"])),
            pystray.MenuItem("Open download folder", lambda: os.startfile(downloads_dir())),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start with Windows", toggle_start, checked=lambda item: starts_with_windows()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self.quit),
        )
        image = Image.open(ICON_PNG if os.path.isfile(ICON_PNG) else ICON_ICO)
        self.tray = pystray.Icon("VideoDownloader", image, f"{APP_NAME} – running", menu)
        self.tray.run_detached()

        def found(new):
            self.tray.update_menu()  # shows the "Update to …" item
            self.notify("Update available", f"{APP_NAME} {new['version']} is ready. Open the app and press Update.")

        updater.watch(found)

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
        self.window = webview.create_window(APP_NAME, url, width=1200, height=800, min_size=(900, 600),
                                            hidden=TRAY_ONLY)
        self.window.events.closing += self.on_closing
        webview.start(self.start_tray, private_mode=False, icon=ICON_ICO,
                      storage_path=os.path.join(desktop.DATA, "webview"))
        # window gone (Quit): stop the server too
        self.quitting = True
        if self.tray:
            self.tray.stop()
        if self.httpd:
            self.httpd.shutdown()


TRAY_ONLY = "--tray" in sys.argv  # start in the tray, without showing the window


def main():
    if TRAY_ONLY and desktop.already_running(PORT):
        return  # already running: nothing to do
    if ask_running_app_to_show():
        return
    if desktop.already_running(PORT):  # something else (e.g. "python desktop.py") holds the port
        subprocess.Popen([sys.executable, os.path.join(HERE, "desktop.py")])
        return
    App().run()


if __name__ == "__main__":
    main()
