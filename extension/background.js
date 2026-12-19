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

async function send(url, tab) {
  if (!/^https?:/.test(url || "")) return;
  const base = await findApp();
  const page = base ? `${base}/download?url=${encodeURIComponent(url)}` : "not-running.html";
  chrome.tabs.create({ url: page, index: tab ? tab.index + 1 : undefined });
}

chrome.action.onClicked.addListener((tab) => send(tab.url, tab));

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "vd",
    title: "Download with Video Downloader",
    contexts: ["page", "link", "video"],
  });
});

// The app takes post links, not raw video files (often blob: URLs), so a video uses its page URL.
chrome.contextMenus.onClicked.addListener((info, tab) => send(info.linkUrl || info.pageUrl, tab));
