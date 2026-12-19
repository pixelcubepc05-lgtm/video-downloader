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

// referer: the page a caught stream came from; many sites refuse stream requests without it.
async function send(url, tab, referer) {
  if (!/^https?:/.test(url || "")) return;
  const base = await findApp();
  const query = new URLSearchParams({ url, ...(referer ? { referer } : {}) });
  chrome.tabs.create({
    url: base ? `${base}/download?${query}` : "not-running.html",
    index: tab ? tab.index + 1 : undefined,
  });
}

/* ---------- catch the videos each tab plays ---------- */

// Whole videos and stream playlists; stream pieces (.ts, .m4s) and subtitles are left out.
function kindOf(url, type) {
  const path = new URL(url).pathname.toLowerCase();
  if (/mpegurl/.test(type) || path.endsWith(".m3u8")) return "HLS stream";
  if (/dash\+xml/.test(type) || path.endsWith(".mpd")) return "DASH stream";
  if (/\.(ts|m4s|aac|m4a|vtt|key)$/.test(path) || /mp2t|^audio\//.test(type)) return null;
  if (type.startsWith("video/") || /\.(mp4|webm|mov|m4v|mkv|flv)$/.test(path)) return "Video file";
  return null;
}

const lists = {}; // tabId -> Promise<array>, shared so parallel requests add to the same list
const listFor = (tabId) =>
  (lists[tabId] ??= chrome.storage.session.get("t" + tabId).then((r) => r["t" + tabId] || []));

function header(headers, name) {
  return (headers.find((h) => h.name.toLowerCase() === name) || {}).value || "";
}

chrome.webRequest.onHeadersReceived.addListener(
  async (d) => {
    if (d.tabId < 0 || d.statusCode >= 400 || /^https?:\/\/(127\.0\.0\.1|localhost)[:/]/.test(d.url)) return;
    // Pieces of a bigger video (e.g. Facebook's bytestart=): use "Download this page" for those sites.
    if (/[?&](bytestart|byteend|range)=/.test(d.url)) return;
    const type = header(d.responseHeaders, "content-type").toLowerCase();
    const kind = kindOf(d.url, type);
    if (!kind) return;
    // Size: the full length, also when the player asked for one byte range of it.
    const range = header(d.responseHeaders, "content-range").match(/\/(\d+)$/);
    const size = Number(range ? range[1] : header(d.responseHeaders, "content-length")) || null;
    if (kind === "Video file" && size && size < 200 * 1024) return; // icons, ads, tracking clips

    const list = await listFor(d.tabId);
    const key = d.url.split("?")[0]; // players re-request one file with new query strings
    if (list.some((v) => v.key === key)) return;
    list.push({ key, url: d.url, kind, size });
    chrome.storage.session.set({ ["t" + d.tabId]: list });
    chrome.action.setBadgeText({ tabId: d.tabId, text: String(list.length) });
  },
  { urls: ["<all_urls>"], types: ["media", "xmlhttprequest", "other", "object"] },
  ["responseHeaders"]
);

function forget(tabId) {
  delete lists[tabId];
  chrome.storage.session.remove("t" + tabId);
}
chrome.tabs.onUpdated.addListener((tabId, info) => {
  if (info.status === "loading" && info.url) { // a new page in this tab
    forget(tabId);
    chrome.action.setBadgeText({ tabId, text: "" });
  }
});
chrome.tabs.onRemoved.addListener(forget);

/* ---------- popup and right-click menu ---------- */

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.send) send(msg.send.url, msg.send.tab, msg.send.referer);
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "vd",
    title: "Download with Video Downloader",
    contexts: ["page", "link", "video"],
  });
});

// The app takes post links, not raw video files (often blob: URLs), so a video uses its page URL.
chrome.contextMenus.onClicked.addListener((info, tab) => send(info.linkUrl || info.pageUrl, tab));
