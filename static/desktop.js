// The desktop app's frame (templates/_sidebar.html): theme switch, opening links, the Recent list.
(() => {
  const root = document.documentElement;
  const store = {
    get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch {} },
  };

  // Light / dark. The editor saves "vd-theme", the other pages "theme": keep both in step.
  document.getElementById("sideTheme")?.addEventListener("click", () => {
    const t = root.getAttribute("data-theme");
    const dark = t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    const next = dark ? "light" : "dark";
    root.setAttribute("data-theme", next);
    store.set("vd-theme", next);
    store.set("theme", next);
  });

  // Open a link: from the link bar, Ctrl+V anywhere on the Download screen, or a dropped link.
  const form = document.getElementById("linkForm");
  if (!form) return;
  const isLink = (t) => /^https?:\/\/\S+$/i.test(String(t || "").trim());
  const open = (u) => { location.href = "/download?url=" + encodeURIComponent(u.trim()); };
  const current = new URLSearchParams(location.search).get("url") || "";
  form.url.value = current;
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (isLink(form.url.value)) return open(form.url.value);
    form.url.setCustomValidity("Paste a link that starts with http:// or https://");
    form.url.reportValidity();
  });
  form.url.addEventListener("input", () => form.url.setCustomValidity(""));
  document.addEventListener("paste", (e) => {
    if (e.target.closest?.("input, textarea, [contenteditable]")) return;
    const t = e.clipboardData?.getData("text");
    if (isLink(t)) { e.preventDefault(); open(t); }
  });
  const start = document.getElementById("home") && form; // the start screen's link box lights up
  const linkOf = (dt) => (dt.getData("text/uri-list") || dt.getData("text/plain") || "").split(/\s+/)[0];
  document.addEventListener("dragover", (e) => {
    if (!e.dataTransfer.types.includes("text/uri-list")) return; // leave file drops to the editor
    e.preventDefault();
    start?.classList.add("drag");
  });
  document.addEventListener("dragleave", () => start?.classList.remove("drag"));
  document.addEventListener("drop", (e) => {
    start?.classList.remove("drag");
    const t = linkOf(e.dataTransfer);
    if (isLink(t)) { e.preventDefault(); open(t); }
  });

  // The start screen's buttons.
  const msg = document.getElementById("hMsg");
  const say = (t) => { if (msg) msg.textContent = t; };
  document.getElementById("hPaste")?.addEventListener("click", async () => {
    try {
      const t = (await navigator.clipboard.readText()).trim();
      if (isLink(t)) return open(t);
      say(t ? "What you copied isn't a link. Copy the video's link and try again." : "Nothing copied yet. Copy a video's link first.");
    } catch {
      form.url.focus(); // the window may not allow reading the clipboard
      say("Press Ctrl + V to paste your link.");
    }
  });
  document.getElementById("hExample")?.addEventListener("click", () => open("https://www.youtube.com/watch?v=aqz-KE-bpKQ"));
  document.getElementById("hFolder")?.addEventListener("click", async () => {
    const r = await fetch("/api/desktop/open-downloads", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
      .catch(() => null);
    if (!r || !r.ok) say("Couldn't open the Downloads folder.");
  });

  // Recent: the last 10 links opened here, named by the video's title once the editor knows it.
  const KEY = "vd-recent";
  const load = () => { try { return JSON.parse(store.get(KEY)) || []; } catch { return []; } };
  if (current) {
    const save = () => {
      const title = document.title.replace(/\s+—\s+Video Downloader$/, "");
      const list = load().filter((r) => r.url !== current);
      list.unshift({ url: current, title: /^(Download|Couldn't read link)$/.test(title) ? "" : title });
      store.set(KEY, JSON.stringify(list.slice(0, 10)));
    };
    save();
    new MutationObserver(save).observe(document.querySelector("title"), { childList: true });
  }
  const ul = document.getElementById("recent");
  if (ul) {
    const list = load().slice(0, 5);
    document.getElementById("recentBox").hidden = !list.length;
    for (const r of list) {
      let host = r.url;
      try { host = new URL(r.url).hostname.replace(/^www\./, ""); } catch {}
      const a = Object.assign(document.createElement("a"), { href: "/download?url=" + encodeURIComponent(r.url) });
      a.title = r.url;
      a.append(Object.assign(document.createElement("span"), { textContent: r.title || r.url }),
               Object.assign(document.createElement("small"), { textContent: host }));
      const li = document.createElement("li");
      li.append(a);
      ul.append(li);
    }
    document.getElementById("clearRecent").onclick = () => {
      store.set(KEY, "[]");
      ul.replaceChildren();
      document.getElementById("recentBox").hidden = true;
    };
  }
})();
