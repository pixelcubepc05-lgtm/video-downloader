// "Update to x.y.z" button for the installed app (added to every page by app_window.py).
(async () => {
  const get = () => fetch("/api/update").then((r) => r.json());
  let s;
  try { s = await get(); } catch { return; }
  const slot = document.getElementById("vd-update-slot"); // the desktop sidebar
  if (slot) {
    const ver = document.createElement("div");
    ver.className = "side-version";
    ver.textContent = `Version ${s.current}`;
    slot.append(ver);
  }
  if (!s.enabled) return;

  const btn = document.createElement("button");
  btn.type = "button";
  btn.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:9999;padding:10px 18px;border:0;" +
    "border-radius:99px;background:#1d7a46;color:#fff;font:600 14px system-ui,sans-serif;" +
    "box-shadow:0 4px 14px rgba(0,0,0,.25);cursor:pointer";
  const live = document.createElement("span"); // announces progress to screen readers
  live.setAttribute("aria-live", "polite");
  live.style.cssText = "position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)";

  function show() {
    btn.hidden = !s.available;
    btn.disabled = s.status === "downloading" || s.status === "installing";
    btn.textContent =
      s.status === "downloading" ? `Downloading update… ${s.percent}%` :
      s.status === "installing" ? "Installing update… the app will open again" :
      s.status === "error" ? "Update failed. Try again" :
      s.available ? `Update to ${s.available.version}` : "";
    btn.title = s.status === "error" ? s.error : s.available?.notes || "";
    live.textContent = s.status === "error" ? `Update failed: ${s.error}` : btn.disabled ? btn.textContent : "";
  }

  btn.onclick = async () => {
    const notes = s.available.notes ? `\n\nWhat's new:\n${s.available.notes.slice(0, 800)}` : "";
    if (!confirm(`Install Video Downloader ${s.available.version}? The app closes and opens again.${notes}`)) return;
    await fetch("/api/update/install", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    const poll = setInterval(async () => {
      try { s = await get(); show(); } catch { return; } // the app is closing to install
      if (s.status === "error") clearInterval(poll);
    }, 700);
  };

  if (slot) {
    btn.style.cssText = "";
    btn.className = "side-update";
    slot.append(btn, live);
  } else {
    document.body.append(btn, live);
  }
  show();
  setInterval(async () => { // a check can find an update while the page is open
    if (s.status === "idle" || s.status === "error") try { s = await get(); show(); } catch {}
  }, 60000);
})();
