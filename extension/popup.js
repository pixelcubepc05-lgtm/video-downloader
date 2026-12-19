const mb = (n) => (n ? `${(n / 1048576).toFixed(n < 10485760 ? 1 : 0)} MB` : "size unknown");

function send(msg) {
  chrome.runtime.sendMessage({ send: msg });
  window.close();
}

chrome.tabs.query({ active: true, currentWindow: true }, async ([tab]) => {
  document.getElementById("page").onclick = () => send({ url: tab.url, tab });

  const list = (await chrome.storage.session.get("t" + tab.id))["t" + tab.id] || [];
  document.getElementById("hint").hidden = list.length > 0;
  for (const v of list) {
    const li = document.createElement("li");
    const info = document.createElement("div");
    const name = document.createElement("div");
    name.className = "name";
    name.textContent = decodeURIComponent(v.key.split("/").pop()) || v.key;
    name.title = v.url;
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${v.kind} · ${mb(v.size)}`;
    info.append(name, meta);
    const btn = document.createElement("button");
    btn.textContent = "Download";
    btn.onclick = () => send({ url: v.url, tab, referer: tab.url });
    li.append(info, btn);
    document.getElementById("list").append(li);
  }
});
