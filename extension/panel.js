const $ = (s) => document.querySelector(s);
function el(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids.filter((k) => k != null));
  return e;
}
const MAX_VIDEO_JOBS = 2; // videos go through the app (yt-dlp); more at once slows the computer
const MAX_FILES = 4;      // images: the browser fetches these itself
const SMALL = 200;        // px; smaller images are usually icons, logos and buttons

let base = null;      // the app, e.g. http://127.0.0.1:5000
let tab = null;       // the tab the panel is showing
let mainUrl = "";     // the link "This page" looked at (the page, or a right-clicked link)
let items = new Map(); // key -> one video or image on the page
let filter = "all";
let loadSeq = 0;      // drops answers that arrive after the user switched tabs
const infoCache = new Map(); // url -> Promise of the app's /api/info answer

const mb = (n) => (n ? `${(n / 1048576).toFixed(n < 10485760 ? 1 : 0)} MB` : "");
const clock = (s) => {
  if (!s) return "";
  s = Math.round(s);
  const hms = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60];
  return (hms[0] ? hms[0] + ":" : "") + String(hms[1]).padStart(hms[0] ? 2 : 1, "0") + ":" + String(hms[2]).padStart(2, "0");
};
// Keep the extension when shortening a name.
function fileName(name, fallbackExt = "") {
  const m = /^(.*?)(\.[a-z0-9]{2,5})?$/i.exec(String(name));
  return safeName(m[1]) + (m[2] || fallbackExt);
}
function nameFromUrl(url, ext) {
  let last = "";
  try { last = decodeURIComponent(new URL(url).pathname.split("/").pop()); } catch {}
  return fileName(last || "file", /\.[a-z0-9]{2,5}$/i.test(last) ? "" : ext);
}
const folder = () =>
  `Video Downloader/${safeName(tab?.title, (() => { try { return new URL(tab.url).hostname; } catch { return "page"; } })())}`;

/* ---------- talking to the app ---------- */

function showStatus() {
  const s = $("#status");
  s.textContent = base ? "App connected" : "App not running";
  s.className = "status " + (base ? "ok" : "bad");
}

async function api(path, body) {
  base = base || (await findApp());
  showStatus();
  const down = "The Video Downloader app isn't running. Start it, then press Retry.";
  if (!base) throw new Error(down);
  let r;
  try {
    r = await fetch(base + path, body
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
      : {});
  } catch {
    base = null;
    showStatus();
    throw new Error(down);
  }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `The app answered with error ${r.status}.`);
  return data;
}

/* ---------- this page: the main video ---------- */

function mainMessage(text, detail, retry) {
  $("#main").replaceChildren(el("p", { className: "msg", textContent: text },
    detail ? el("small", { textContent: detail }) : null,
    retry ? el("button", { className: "link", textContent: " Retry", onclick: loadTab }) : null));
}

async function analyse(url, seq) {
  mainUrl = url;
  mainMessage("Looking for the video…");
  if (!infoCache.has(url)) infoCache.set(url, api("/api/info", { url }));
  let data;
  try {
    data = await infoCache.get(url);
  } catch (e) {
    infoCache.delete(url);
    if (seq !== loadSeq) return;
    const down = !base;
    mainMessage(down ? e.message : "No single main video found here. Pick from the list below.",
      down ? "" : e.message, down);
    return;
  }
  if (seq !== loadSeq) return;
  if (data.kind === "gallery") {
    mainMessage(`This post has ${data.media.length} items. They're in the list below.`);
    data.media.forEach((m) => addItem({
      key: "post" + m.index, kind: m.kind, source: "post", w: m.width, h: m.height,
      url: `${base}/api/media/file?${new URLSearchParams({ token: data.token, i: m.index })}`,
      thumb: m.kind === "image" ? `${base}/api/media/file?${new URLSearchParams({ token: data.token, i: m.index, inline: 1 })}` : "",
      name: fileName(`${data.title || "post"} - ${m.index + 1}.${m.ext}`),
    }));
    return;
  }
  const select = el("select");
  select.setAttribute("aria-label", "Quality");
  for (const o of data.options || []) {
    const label = o.format === "mp3" ? "Audio · MP3" : o.format === "audio" ? `Audio · ${(o.ext || "m4a").toUpperCase()}` : o.label;
    select.append(el("option", { value: o.format, textContent: [label, mb(o.size)].filter(Boolean).join(" · ") }));
  }
  const go = el("button", { className: "primary", textContent: "Download" });
  go.onclick = () => queueVideo({ title: data.title, url: data.url, token: data.token, format: select.value });
  $("#main").replaceChildren(
    el("div", { className: "card" },
      el("img", { src: data.thumbnail || "icon.png", alt: "", onerror() { this.onerror = null; this.src = "icon.png"; } }),
      el("div", {},
        el("div", { className: "title", textContent: data.title || "Video" }),
        el("div", { className: "meta", textContent: [data.uploader, clock(data.duration)].filter(Boolean).join(" · ") }))),
    el("div", { className: "pick" }, select, go));
}

/* ---------- downloads ---------- */

function addRow(label) {
  $("#downloads").hidden = false;
  const bar = el("progress", { max: 100 });
  const state = el("span", { textContent: "Waiting…" });
  const cancel = el("button", { className: "link", textContent: "Cancel" });
  const row = el("li", {}, el("div", { className: "name", textContent: label, title: label }), bar,
    el("div", { className: "row" }, state, cancel));
  $("#dlList").prepend(row);
  return { row, bar, state, cancel };
}
function setRow(ui, text, pct, end) {
  ui.state.textContent = text;
  if (pct == null) ui.bar.removeAttribute("value"); else ui.bar.value = pct;
  if (end) {
    ui.cancel.remove();
    ui.row.classList.add(end);
    if (end === "error") ui.bar.hidden = true;
  }
}

// Resolves when the browser has saved the file; shows its progress on the row.
function waitDownload(id, ui) {
  return new Promise((resolve, reject) => {
    const tick = setInterval(async () => {
      const [d] = await chrome.downloads.search({ id });
      if (!d) return;
      if (d.state === "complete") { clearInterval(tick); resolve(); }
      else if (d.state === "interrupted") {
        clearInterval(tick);
        reject(new Error(d.error === "USER_CANCELED" ? "Cancelled" : `Download failed (${d.error})`));
      } else if (ui) {
        const total = d.totalBytes > 0 ? d.totalBytes : 0;
        setRow(ui, `Downloading… ${mb(d.bytesReceived) || "0 MB"}${total ? " of " + mb(total) : ""}`,
          total ? (d.bytesReceived / total) * 100 : null);
      }
    }, 700);
  });
}

const queue = [];
let running = 0;
function queueVideo(task) {
  task.folder = folder();
  task.ui = addRow(task.title || "Video");
  task.ui.cancel.onclick = () => {
    task.cancelled = true;
    if (task.jobId) fetch(`${base}/api/jobs/${task.jobId}/cancel`, { method: "POST" }).catch(() => {});
    if (task.dlId) chrome.downloads.cancel(task.dlId);
    if (!task.started) setRow(task.ui, "Cancelled", null, "error");
  };
  queue.push(task);
  pump();
}
function pump() {
  while (running < MAX_VIDEO_JOBS && queue.length) {
    const t = queue.shift();
    if (t.cancelled) continue;
    running++;
    runVideo(t).finally(() => { running--; pump(); });
  }
}

async function runVideo(t) {
  t.started = true;
  const ui = t.ui;
  try {
    if (!t.format) { // a video found on the page: the app reads it first, with the page as Referer
      setRow(ui, "Reading the video…");
      const data = await api("/api/info", { url: t.url, referer: t.referer });
      if (data.kind !== "video" || !data.options?.length) throw new Error("No downloadable video at this link.");
      Object.assign(t, { url: data.url, token: data.token, format: data.options[0].format });
    }
    if (t.cancelled) throw new Error("Cancelled");
    setRow(ui, "Starting…");
    const job = await api("/api/jobs", { url: t.url, format: t.format, compat: $("#compat").checked, title: t.title, token: t.token });
    t.jobId = job.id;
    if (!job.direct) { // the app prepares the file first (joining, converting)
      for (;;) {
        await new Promise((r) => setTimeout(r, 1000));
        const s = await api(`/api/jobs/${job.id}`);
        if (s.status === "done") break;
        if (s.status === "cancelled" || t.cancelled) throw new Error("Cancelled");
        if (s.status === "error") throw new Error(s.error || "The app couldn't make this file.");
        setRow(ui, `${s.phase || "Preparing"}${s.percent != null ? ` · ${s.percent.toFixed(0)}%` : ""}`, s.percent);
      }
    }
    t.dlId = await chrome.downloads.download({
      url: `${base}/api/jobs/${job.id}/stream`, filename: `${t.folder}/${fileName(job.name, ".mp4")}`, conflictAction: "uniquify",
    });
    await waitDownload(t.dlId, ui);
    setRow(ui, "Saved to Downloads/" + t.folder, 100, "done");
  } catch (e) {
    setRow(ui, t.cancelled ? "Cancelled" : e.message, null, "error");
  }
}

// Images and post items: the browser downloads them directly, a few at a time.
async function downloadFiles(list) {
  const ui = addRow(`${list.length} ${list.length === 1 ? "file" : "files"} from ${tab?.title || "this page"}`);
  const dir = folder();
  const ids = [];
  let next = 0, saved = 0, failed = 0, cancelled = false;
  const text = () => `${saved} of ${list.length} saved${failed ? ` · ${failed} failed` : ""}`;
  ui.cancel.onclick = () => { cancelled = true; ids.forEach((id) => chrome.downloads.cancel(id)); };
  setRow(ui, text(), 0);
  async function worker() {
    while (next < list.length && !cancelled) {
      const it = list[next++];
      try {
        const id = await chrome.downloads.download({ url: it.url, filename: `${dir}/${it.name}`, conflictAction: "uniquify" });
        ids.push(id);
        await waitDownload(id);
        saved++;
      } catch {
        failed++;
      }
      setRow(ui, text(), ((saved + failed) / list.length) * 100);
    }
  }
  await Promise.all(Array.from({ length: MAX_FILES }, worker));
  setRow(ui, cancelled ? `Cancelled · ${saved} saved` : `${text()} to Downloads/${dir}`, cancelled ? null : 100,
    cancelled || failed === list.length ? "error" : "done");
}

/* ---------- videos and images on the page ---------- */

// Runs inside the page: every image (largest size offered) and every <video>.
function scanPage() {
  const out = [];
  const abs = (u) => { try { return new URL(u, location.href).href; } catch { return ""; } };
  const largest = (srcset) => {
    let top = "", topW = 0;
    for (const part of srcset.split(/,\s+/)) {
      const [u, d = "1x"] = part.trim().split(/\s+/);
      const w = parseFloat(d) || 1;
      if (u && w >= topW) { top = u; topW = w; }
    }
    return top;
  };
  for (const img of document.images) {
    const url = abs(largest(img.srcset || "") || img.currentSrc || img.src);
    if (!url.startsWith("http")) continue;
    out.push({ kind: "image", url, thumb: img.currentSrc || img.src, w: img.naturalWidth, h: img.naturalHeight,
      shown: Math.max(img.width, img.height) });
  }
  for (const v of document.querySelectorAll("video")) {
    const url = abs(v.currentSrc || v.src || v.querySelector("source")?.src || "");
    if (url.startsWith("http")) out.push({ kind: "video", url, thumb: v.poster ? abs(v.poster) : "", w: v.videoWidth, h: v.videoHeight });
  }
  for (const m of document.querySelectorAll('meta[property="og:image"], meta[property="og:video"], meta[property="og:video:url"]')) {
    const url = abs(m.content || "");
    const video = m.getAttribute("property").includes("video");
    // shown 9999: the page's share picture is never hidden as "small"
    if (url.startsWith("http")) out.push({ kind: video ? "video" : "image", url, thumb: video ? "" : url, shown: 9999 });
  }
  return out;
}

const isSmall = (it) =>
  it.kind === "image" && it.source === "page" && (it.w && it.h ? it.w < SMALL || it.h < SMALL : (it.shown || 0) < SMALL);
const passesSize = (it) => $("#small").checked || !isSmall(it);
const visible = (it) => passesSize(it) && (filter === "all" || it.kind === filter);

function addItem(it) {
  const old = items.get(it.key);
  if (old) { // seen again, maybe now loaded at full size
    if ((it.w || 0) > (old.w || 0)) Object.assign(old, { w: it.w, h: it.h });
    old.tile.hidden = !visible(old);
    return;
  }
  it.name ||= nameFromUrl(it.url, it.kind === "video" ? ".mp4" : ".jpg");
  const what = it.kind === "video" ? (it.label || "Video") : "Image";
  const meta = [it.w && it.h ? `${it.w}×${it.h}` : "", mb(it.size)].filter(Boolean).join(" · ") || it.name;
  const pic = it.thumb ? el("img", { src: it.thumb, alt: "", loading: "lazy", referrerPolicy: "no-referrer" }) : el("div", { className: "ph", textContent: "▶" });
  pic.onerror = () => pic.replaceWith(el("div", { className: "ph", textContent: it.kind === "video" ? "▶" : "🖼" }));
  it.check = el("input", { type: "checkbox", onchange: updateCounts });
  it.tile = el("label", { className: "tile", title: it.url }, it.check, pic,
    it.kind === "video" ? el("span", { className: "kind", textContent: what }) : null,
    el("span", { className: "meta", textContent: meta }));
  it.check.setAttribute("aria-label", `${what} ${meta}`);
  it.tile.hidden = !visible(it);
  items.set(it.key, it);
  $("#grid").append(it.tile);
  updateCounts();
}

function updateCounts() {
  const all = [...items.values()];
  const shown = all.filter(passesSize);
  const counts = { all: shown.length, video: shown.filter((i) => i.kind === "video").length, image: shown.filter((i) => i.kind === "image").length };
  for (const b of document.querySelectorAll(".filters button")) b.querySelector("span").textContent = counts[b.dataset.f];
  const picked = all.filter((i) => i.check.checked).length;
  $("#dlSel").textContent = `Download selected (${picked})`;
  $("#dlSel").disabled = picked === 0;
  $("#mediaHint").textContent = all.some(visible) ? "" : "Nothing found yet. Play the video or scroll the page; new items appear here by themselves.";
}

function applyFilter() {
  for (const it of items.values()) it.tile.hidden = !visible(it);
  updateCounts();
}

async function scan() {
  if (!tab || !/^https?:/.test(tab.url || "")) return;
  const id = tab.id;
  try {
    const [res] = await chrome.scripting.executeScript({ target: { tabId: id }, func: scanPage });
    if (tab?.id !== id) return;
    for (const m of res.result || []) {
      addItem({ ...m, source: "page", key: m.kind === "video" ? m.url.split("?")[0] : m.url });
    }
  } catch {
    if (tab?.id === id && !items.size) $("#mediaHint").textContent = "The browser doesn't let extensions look inside this page.";
  }
}

async function loadCaught() {
  if (!tab) return;
  const k = "t" + tab.id;
  for (const v of (await chrome.storage.session.get(k))[k] || []) {
    addItem({ key: v.key, kind: "video", source: "caught", url: v.url, size: v.size, label: v.kind });
  }
}

/* ---------- following the current tab ---------- */

let myWindow = null;
async function loadTab() {
  myWindow ??= (await chrome.windows.getCurrent()).id;
  const [t] = await chrome.tabs.query({ active: true, windowId: myWindow });
  const seq = ++loadSeq;
  tab = t;
  items = new Map();
  $("#grid").replaceChildren();
  updateCounts();
  const web = /^https?:/.test(t?.url || "");
  $("#media").hidden = !web;
  $("#editor").disabled = !web;
  base = await findApp();
  showStatus();
  if (!web) return mainMessage("Open a web page to find its videos and images.");
  const k = "link" + t.id; // set by the right-click menu
  const link = (await chrome.storage.session.get(k))[k];
  if (link) chrome.storage.session.remove(k);
  analyse(link || t.url, seq);
  loadCaught();
  scan();
}

chrome.tabs.onActivated.addListener((info) => { if (info.windowId === myWindow) loadTab(); });
chrome.tabs.onUpdated.addListener((id, info) => {
  if (id !== tab?.id) return;
  if (info.url) loadTab();
  else if (info.title) tab.title = info.title;
});
chrome.storage.onChanged.addListener((ch, area) => {
  if (area !== "session" || !tab) return;
  if (ch["t" + tab.id]) loadCaught();
  if (ch["link" + tab.id]?.newValue) loadTab();
});
setInterval(() => { if (!document.hidden) scan(); }, 3000); // picks up what scrolling loads

/* ---------- buttons ---------- */

$("#status").onclick = loadTab;
$("#rescan").onclick = scan;
$("#small").onchange = applyFilter;
$("#selAll").onclick = () => { for (const it of items.values()) if (visible(it)) it.check.checked = true; updateCounts(); };
$("#clear").onclick = () => { for (const it of items.values()) it.check.checked = false; updateCounts(); };
for (const b of document.querySelectorAll(".filters button")) {
  b.onclick = () => {
    filter = b.dataset.f;
    for (const o of document.querySelectorAll(".filters button")) o.setAttribute("aria-pressed", String(o === b));
    applyFilter();
  };
}
$("#editor").onclick = async () => {
  base = base || (await findApp());
  showStatus();
  if (!base) return mainMessage("The Video Downloader app isn't running. Start it, then press Retry.", "", true);
  chrome.tabs.create({ url: `${base}/download?${new URLSearchParams({ url: mainUrl || tab.url })}`, index: tab.index + 1 });
};
$("#dlSel").onclick = () => {
  const picked = [...items.values()].filter((i) => i.check.checked);
  const files = picked.filter((i) => i.kind === "image" || i.source === "post");
  const videos = picked.filter((i) => !files.includes(i));
  if (files.length) downloadFiles(files);
  videos.forEach((v, n) => queueVideo({ url: v.url, referer: tab.url,
    title: `${tab.title || "video"}${videos.length > 1 ? ` - ${n + 1}` : ""}` }));
  for (const i of picked) i.check.checked = false;
  updateCounts();
};

loadTab();
