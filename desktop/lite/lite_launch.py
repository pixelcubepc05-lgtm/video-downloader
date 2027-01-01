"""Video Downloader Lite: first-run setup + start, for computers that already have Python 3.10+.

If this computer's Python already has everything (the libraries, ffmpeg, Deno), the app runs
with it directly. Otherwise the missing parts are installed once into a private ".venv" folder
here, which can also use the libraries the computer already has, and nothing else on the
computer is changed. Run by "Start Video Downloader.bat" (Windows) or ".command" (Mac).
"""
import hashlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
REQS = os.path.join(HERE, "requirements.txt")
# What the app needs from Python. yt_dlp_ejs + deno let yt-dlp unlock every YouTube quality.
MODULES = ["flask", "yt_dlp", "yt_dlp_ejs", "PIL", "gallery_dl", "mcp"]
EXTRAS = ["yt-dlp[default,deno]"]


def say(msg):
    print(msg, flush=True)


def has_everything(python) -> tuple[bool, str]:
    """Ask a Python whether it has every module, finds ffmpeg and finds Deno. Returns (ok, missing)."""
    code = (
        "import importlib.util, shutil, sys\n"
        f"missing = [m for m in {MODULES!r} if importlib.util.find_spec(m) is None]\n"
        "if not missing:\n"
        f"    sys.path.insert(0, {HERE!r})\n"
        "    import app\n"
        "    if not app.FFMPEG_PATH: missing.append('ffmpeg')\n"
        "if not shutil.which('deno'): missing.append('deno')\n"
        "print(','.join(missing))\n"
    )
    r = subprocess.run([python, "-c", code], capture_output=True, text=True, env=env_for(python))
    if r.returncode != 0:
        return False, "(check failed: " + (r.stderr.strip().splitlines() or ["?"])[-1] + ")"
    lines = r.stdout.splitlines()
    missing = lines[-1].strip() if lines else ""  # an empty last line means nothing is missing
    return missing == "", missing


def venv_python():
    return os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")


def env_for(python):
    """PATH with the Python's own scripts folder first, so a pip-installed deno/ffmpeg is found."""
    env = dict(os.environ)
    bins = [os.path.dirname(python)]
    if os.name == "nt":
        bins.append(os.path.join(os.path.dirname(python), "Scripts"))
    env["PATH"] = os.pathsep.join(bins + [env.get("PATH", "")])
    return env


def requirements_stamp():
    with open(REQS, "rb") as f:
        return hashlib.sha256(f.read() + repr(EXTRAS).encode() + sys.version.encode()).hexdigest()


def set_up_venv():
    stamp_file = os.path.join(VENV, ".installed")
    stamp = requirements_stamp()
    py = venv_python()
    if os.path.exists(py) and os.path.exists(stamp_file) and open(stamp_file).read() == stamp:
        return py
    say("First start: installing what this computer is missing (needs the internet, up to ~10 minutes)...")
    if not os.path.exists(py):
        # --system-site-packages: reuse libraries the computer already has, install only the rest
        subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", VENV], check=True)
    pip = [py, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade"]
    subprocess.run(pip + ["-r", REQS] + EXTRAS, check=True)
    ok, missing = has_everything(py)
    if "ffmpeg" in missing:
        subprocess.run(pip + ["imageio-ffmpeg"], check=True)  # a self-contained ffmpeg
        ok, missing = has_everything(py)
    if not ok:
        say(f"Still missing after setup: {missing}. The app will start, but some features may not work.")
    with open(stamp_file, "w") as f:
        f.write(stamp)
    return py


def main():
    if sys.version_info < (3, 10):
        say(f"Video Downloader needs Python 3.10 or newer (this is {sys.version.split()[0]}).")
        say("Get it from https://www.python.org/downloads/ and start again.")
        return 1
    ok, missing = has_everything(sys.executable)
    if ok:
        say("Using this computer's Python and libraries.")
        py = sys.executable
    else:
        say(f"This computer's Python is missing: {missing}. Using the private setup in .venv.")
        py = set_up_venv()
    say("Starting Video Downloader... Leave this window open. To quit, close the Video Downloader window.")
    args = sys.argv[1:]  # e.g. --self-test or --mcp
    return subprocess.run([py, os.path.join(HERE, "desktop.py"), *args], env=env_for(py)).returncode


if __name__ == "__main__":
    sys.exit(main())
