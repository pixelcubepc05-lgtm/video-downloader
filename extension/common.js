// Shared by the service worker (importScripts) and the side panel.
// Desktop app listens on 5757, `python app.py` on 5000.
const PORTS = [5757, 5000];

async function findApp() {
  for (const port of PORTS) {
    const base = `http://127.0.0.1:${port}`;
    try {
      if ((await fetch(base + "/", { method: "HEAD" })).ok) return base;
    } catch {}
  }
  return null;
}

// A name Windows, macOS and chrome.downloads all accept.
function safeName(name, fallback = "download") {
  const s = String(name || "")
    .replace(/[\\/:*?"<>|~\u0000-\u001f]/g, "_")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^[.\s]+|[.\s]+$/g, "")
    .slice(0, 80)
    .trim();
  return s || fallback;
}
