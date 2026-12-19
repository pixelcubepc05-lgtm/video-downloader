importScripts("common.js");

// Clicking the toolbar icon opens the side panel (panel.html).
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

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
    // Pieces of a bigger video (e.g. Facebook's bytestart=): the page's own link gets those.
    if (/[?&](bytestart|byteend|range)=/.test(d.url)) return;
    const type = header(d.responseHeaders, "content-type").toLowerCase();
    const kind = kindOf(d.url, type);
    if (!kind) return;
    // Size: the full length, also when the player asked for one byte range of it.
    const range = header(d.responseHeaders, "content-range").match(/\/(\d+)$/);
    // Streams: this is only the playlist's size, not the video's, so none is shown.
    const size = kind === "Video file" ? Number(range ? range[1] : header(d.responseHeaders, "content-length")) || null : null;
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
// A new page in the tab. Hooked to the page request itself (not tabs.onUpdated, which can
// arrive after the page's own video requests and would wipe them).
chrome.webRequest.onBeforeRequest.addListener(
  (d) => {
    forget(d.tabId);
    chrome.action.setBadgeText({ tabId: d.tabId, text: "" });
  },
  { urls: ["<all_urls>"], types: ["main_frame"] }
);
chrome.tabs.onRemoved.addListener(forget);

/* ---------- right-click menu: open the panel on the page or link ---------- */

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "vd",
    title: "Download with Video Downloader",
    contexts: ["page", "link", "video", "image"],
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  chrome.sidePanel.open({ windowId: tab.windowId }); // first: it must run inside the click
  // The panel reads this and looks at the link instead of the page.
  if (info.linkUrl) chrome.storage.session.set({ ["link" + tab.id]: info.linkUrl });
});
