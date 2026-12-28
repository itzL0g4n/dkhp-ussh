(() => {
  "use strict";

  const PORTAL_URL = "https://hcmussh.edu.vn";
  const statusBox = document.getElementById("statusBox");
  const metaGrid = document.getElementById("metaGrid");
  const metaId = document.getElementById("metaId");
  const metaYear = document.getElementById("metaYear");
  const metaTerm = document.getElementById("metaTerm");
  const metaCount = document.getElementById("metaCount");
  const sendTabBtn = document.getElementById("sendTabBtn");
  const copyJsonBtn = document.getElementById("copyJsonBtn");
  const copyCookieBtn = document.getElementById("copyCookieBtn");

  let payload = {
    cookie: "",
    config_id: "",
    nam_hoc: "",
    hoc_ky: "",
  };
  let activeTab = null;

  function setStatus(text, kind = "") {
    statusBox.textContent = text;
    statusBox.className = "status-box" + (kind ? ` ${kind}` : "");
  }

  function scanPortalMetadata() {
    let found = null;
    function save(id, year, term) {
      id = String(id ?? "").trim();
      if (!/^[1-9]\d*$/.test(id)) return;
      year = String(year || "").match(/\d{4}\s*-\s*\d{4}/)?.[0] || found?.nam_hoc || "";
      term = String(term || "").match(/^(?:Học kỳ\s*)?(\d+)$/i)?.[1] || found?.hoc_ky || "";
      found = { config_id: id, nam_hoc: year, hoc_ky: term };
    }
    function readParams(params) {
      for (const prefix of ["cauHinh", "filter[cauHinh]"]) {
        const id = params.get(prefix + "[id]");
        if (id) save(id, params.get(prefix + "[namHoc]"), params.get(prefix + "[hocKy]"));
      }
      if (params.get("idDot")) save(params.get("idDot"), params.get("namHoc"), params.get("hocKy"));
    }
    function inspect(value, inherited = {}, seen = new WeakSet(), depth = 0) {
      if (!value || typeof value !== "object" || depth > 7 || seen.has(value)) return;
      seen.add(value);
      const sem = value.semester || value;
      const year = sem.namHoc || inherited.year;
      const term = sem.hocKy || inherited.term;
      const cfg = value.cauHinh || value.filter?.cauHinh;
      if (cfg?.id) save(cfg.id, cfg.namHoc || year, cfg.hocKy || term);
      if (typeof cfg === "string" && cfg.trim().startsWith("{")) {
        try {
          const parsed = JSON.parse(cfg);
          save(parsed.id, parsed.namHoc || year, parsed.hocKy || term);
        } catch {}
      }
      if (value.idDot) save(value.idDot, year, term);
      if (value["cauHinh[id]"] || value["filter[cauHinh][id]"]) {
        readParams(new Map(Object.entries(value)));
      }
      if (value.nodeType || value === window) return;
      for (const name of Object.keys(value)) {
        if (name.startsWith("_") || ["children", "owner", "ref", "parent", "stateNode"].includes(name)) continue;
        const part = Object.getOwnPropertyDescriptor(value, name)?.value;
        if (part && typeof part === "object") inspect(part, { year, term }, seen, depth + 1);
      }
    }

    const fields = new Map();
    for (const el of document.querySelectorAll("[name*='cauHinh'], [name='idDot'], [name='namHoc'], [name='hocKy']")) {
      fields.set(el.name, el.value);
    }
    readParams(fields);
    for (const el of document.querySelectorAll("[data-id-dot], [data-cau-hinh]")) {
      if (el.dataset.idDot) save(el.dataset.idDot, el.dataset.namHoc, el.dataset.hocKy);
      if (el.dataset.cauHinh) inspect({ cauHinh: el.dataset.cauHinh });
    }
    readParams(new URLSearchParams(location.search));
    for (const item of performance.getEntriesByType("resource")) {
      if (item.name.includes("/api/dkmh/")) {
        try { readParams(new URL(item.name).searchParams); } catch {}
      }
    }
    const seen = new WeakSet();
    for (const el of document.querySelectorAll("#app, main, main h1, main table, main button")) {
      const prop = Object.keys(el).find((k) => k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$"));
      for (let node = prop && el[prop]; node && !seen.has(node); node = node.return) {
        seen.add(node);
        if (typeof node.type === "string") continue;
        inspect(node.memoizedProps, {}, seen);
        inspect(node.memoizedState, {}, seen);
        if (node.stateNode?.cauHinh) inspect({ cauHinh: node.stateNode.cauHinh }, {}, seen);
      }
      if (el.__vue__) inspect(el.__vue__.$data, {}, seen);
    }
    return found;
  }

  async function init() {
    try {
      const cookies = await chrome.cookies.getAll({ url: PORTAL_URL });
      if (!cookies || !cookies.length) {
        setStatus("Chưa tìm thấy cookie hcmussh.edu.vn. Hãy đăng nhập trên trang trường trước.", "err");
        return;
      }
      payload.cookie = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
      metaCount.textContent = String(cookies.length);

      const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      activeTab = tabs[0] || null;

      if (activeTab?.url?.startsWith(PORTAL_URL) && activeTab.id != null) {
        try {
          const [res] = await chrome.scripting.executeScript({
            target: { tabId: activeTab.id },
            world: "MAIN",
            func: scanPortalMetadata,
          });
          if (res?.result) {
            payload.config_id = res.result.config_id || "";
            payload.nam_hoc = res.result.nam_hoc || "";
            payload.hoc_ky = res.result.hoc_ky || "";
          }
        } catch {
          // Non-fatal: still have cookies
        }
      }

      metaId.textContent = payload.config_id || "—";
      metaYear.textContent = payload.nam_hoc || "—";
      metaTerm.textContent = payload.hoc_ky || "—";
      metaGrid.hidden = false;

      const isPortalTab = Boolean(activeTab?.url?.startsWith(PORTAL_URL));
      const canInject = Boolean(activeTab?.id != null && /^https?:\/\//.test(activeTab.url || "") && !isPortalTab);

      copyJsonBtn.disabled = false;
      copyCookieBtn.disabled = false;
      sendTabBtn.disabled = !canInject;

      const httpOnlyCount = cookies.filter((c) => c.httpOnly).length;
      setStatus(`Sẵn sàng (${cookies.length} cookie, gồm ${httpOnlyCount} HttpOnly).`, "ok");
    } catch (err) {
      setStatus(`Không đọc được cookie: ${err?.message || err}`, "err");
    }
  }

  copyCookieBtn.addEventListener("click", async () => {
    await navigator.clipboard.writeText(payload.cookie);
    setStatus("Đã copy cookie thuần vào clipboard!", "ok");
  });

  copyJsonBtn.addEventListener("click", async () => {
    await navigator.clipboard.writeText(JSON.stringify(payload));
    setStatus("Đã copy JSON! Mở tab Thiết lập → Dán JSON trên web.", "ok");
  });

  sendTabBtn.addEventListener("click", async () => {
    if (!activeTab?.id) return;
    try {
      await chrome.scripting.executeScript({
        target: { tabId: activeTab.id },
        func: (data) => {
          window.postMessage({ type: "USSH_SNIPER_IMPORT", payload: data }, window.location.origin);
        },
        args: [payload],
      });
      setStatus("Đã gửi cookie sang tab Web Sniper hiện tại!", "ok");
    } catch (err) {
      setStatus(`Không gửi được vào tab này: ${err?.message || err}`, "err");
    }
  });

  init();
})();
