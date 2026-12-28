(() => {
  "use strict";

  const STORAGE_KEY = "ussh_sniper_web_v1";
  const SESSION_KEY = "ussh_sniper_session_id";
  const $ = (id) => document.getElementById(id);

  function getOrCreateSessionId() {
    let sid = localStorage.getItem(SESSION_KEY);
    if (!sid) {
      sid = crypto.randomUUID
        ? crypto.randomUUID()
        : String(Date.now()) + "-" + Math.random().toString(36).slice(2);
      localStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  }

  const state = {
    sessionId: getOrCreateSessionId(),
    activeTab: "courses",
    authRequired: false,
    accessKey: "",
    busy: false,
    mode: "idle",
    statusText: "Đang chờ",
    infoText: "Chưa bắt đầu phiên đăng ký",
    retryIn: 0,
    retryReason: "",
    targets: [],
    selectedTargetIndices: new Set(),
    catalog: {},
    enrolledSnapshot: null,
    selectedEnrolledCode: "",
    watchPairs: [],
    watchStatus: {},
    selectedWatchCodes: new Set(),
    logs: [],
    eventSource: null,
    retryTimer: null,
    clockTimer: null,
    toastTimer: null,
  };

  const ICONS = {
    play: '<polygon points="6 3 20 12 6 21 6 3"/>',
    square: '<rect width="16" height="16" x="4" y="4" rx="2"/>',
    refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
    eye: '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/>',
    eyeOff: '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/>',
    loader: '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>',
  };

  function setBtnIconLabel(btn, iconKey, label) {
    const body = ICONS[iconKey] || "";
    const svg = body
      ? `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`
      : "";
    btn.replaceChildren();
    if (svg) btn.insertAdjacentHTML("beforeend", svg);
    btn.appendChild(document.createTextNode(label));
  }

  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => { el.hidden = true; }, 3200);
  }

  function updateClock() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    $("clockVal").textContent = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
  }

  function updateTelemetry() {
    $("metricTargets").textContent = String(state.targets.length);
    $("metricWatch").textContent = String(state.watchPairs.length);
  }

  function setLinkStatus(label, cls = "") {
    const el = $("linkVal");
    el.textContent = label;
    el.className = "metric-val link-val" + (cls ? ` ${cls}` : "");
  }

  function loadLocal() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (saved.config_id) $("configIdInput").value = saved.config_id;
      if (saved.nam_hoc) $("namHocInput").value = saved.nam_hoc;
      if (saved.hoc_ky) $("hocKyInput").value = saved.hoc_ky;
      if (saved.delay != null) $("delayInput").value = saved.delay;
      $("rememberCookieCheck").checked = Boolean(saved.remember_cookie);
      if (saved.remember_cookie && saved.cookie) {
        $("cookieInput").value = saved.cookie;
      }
      if (saved.access_key) {
        state.accessKey = saved.access_key;
        $("accessKeyInput").value = saved.access_key;
      }
      if (Array.isArray(saved.targets)) {
        state.targets = saved.targets
          .filter((t) => t && t.ma_mon)
          .map((t) => ({
            ma_mon: String(t.ma_mon).trim().toUpperCase(),
            ma_lop_hp: String(t.ma_lop_hp || "").trim().toUpperCase(),
            ten_mon_full: String(t.ten_mon_full || "").trim(),
          }));
      }
      if (Array.isArray(saved.watch_pairs)) {
        state.watchPairs = saved.watch_pairs
          .filter((p) => p && p.source && p.target && p.subject && p.name)
          .map((p) => ({
            source: String(p.source).trim().toUpperCase(),
            target: String(p.target).trim().toUpperCase(),
            subject: String(p.subject).trim().toUpperCase(),
            name: String(p.name).trim(),
          }));
      }
    } catch {
      // Ignore corrupted local storage
    }
  }

  function saveLocal() {
    const remember = $("rememberCookieCheck").checked;
    const data = {
      config_id: $("configIdInput").value.trim(),
      nam_hoc: $("namHocInput").value.trim(),
      hoc_ky: $("hocKyInput").value.trim(),
      delay: readDelay(false) ?? 1.0,
      remember_cookie: remember,
      cookie: remember ? $("cookieInput").value.trim() : "",
      access_key: $("accessKeyInput").value.trim(),
      targets: state.targets,
      watch_pairs: state.watchPairs,
    };
    state.accessKey = data.access_key;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
    } catch {
      // Storage unavailable
    }
  }

  function readDelay(showErr = true) {
    const val = parseFloat(String($("delayInput").value).replace(",", "."));
    if (Number.isFinite(val) && val >= 0.5 && val <= 300) return val;
    if (showErr) {
      switchTab("settings");
      $("delayInput").focus();
      showToast("Khoảng nghỉ phải từ 0.5 đến 300 giây.");
    }
    return null;
  }

  function getConfig() {
    return {
      cookie: $("cookieInput").value.trim(),
      config_id: $("configIdInput").value.trim(),
      nam_hoc: $("namHocInput").value.trim(),
      hoc_ky: $("hocKyInput").value.trim(),
      delay: readDelay(false) ?? 1.0,
    };
  }

  function hasFullConfig(cfg) {
    return Boolean(cfg.cookie && cfg.config_id && cfg.nam_hoc && cfg.hoc_ky);
  }

  async function apiFetch(path, options = {}) {
    const headers = {
      "X-Session-Id": state.sessionId,
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(state.accessKey ? { "X-Access-Key": state.accessKey } : {}),
      ...(options.headers || {}),
    };
    const res = await fetch(path, { ...options, headers });
    let data = {};
    try {
      data = await res.json();
    } catch {
      // empty body
    }
    if (!res.ok) {
      if (res.status === 401 && state.authRequired) {
        switchTab("settings");
        $("accessKeyWrap").hidden = false;
        $("accessKeyInput").focus();
      }
      throw new Error(data.detail || `Lỗi HTTP ${res.status}`);
    }
    return data;
  }

  function switchTab(name) {
    state.activeTab = name;
    document.querySelectorAll(".tab").forEach((btn) => {
      const active = btn.dataset.tab === name;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${name}`);
    });
    renderHeader();
  }

  function renderHeader() {
    const pill = $("statusPill");
    const btn = $("primaryActionBtn");
    const pulse = $("logPulse");

    $("statusText").textContent = state.statusText;
    const isStopping = state.statusText.includes("dừng");
    pill.classList.toggle("active", state.busy && !isStopping);
    pill.classList.toggle("stopping", isStopping);
    pulse.classList.toggle("active", state.busy && !isStopping);

    if (state.busy) {
      btn.disabled = isStopping;
      btn.classList.add("is-running");
      if (state.mode === "registering") setBtnIconLabel(btn, "square", "Dừng đăng ký");
      else if (state.mode === "watching") setBtnIconLabel(btn, "square", "Dừng canh");
      else if (state.mode === "loading_transfer") setBtnIconLabel(btn, "square", "Dừng tải");
      else setBtnIconLabel(btn, "loader", "Đang xử lý…");
    } else {
      btn.disabled = false;
      btn.classList.remove("is-running");
      if (state.activeTab === "transfer") setBtnIconLabel(btn, "refresh", "Tải lớp đã đăng ký");
      else setBtnIconLabel(btn, "play", "Bắt đầu đăng ký");
    }

    $("infoText").textContent = state.infoText;
    renderRetryBanner();
    syncDisabledControls();
    updateTelemetry();
  }

  function renderRetryBanner() {
    const banner = $("retryBanner");
    if (state.retryIn > 0) {
      banner.hidden = false;
      banner.textContent = `[BACKOFF] ${state.retryReason || "Cổng trường quá tải."} Thử lại sau ${state.retryIn}s…`;
    } else {
      banner.hidden = true;
    }
  }

  function syncDisabledControls() {
    const locked = state.busy;
    $("addTargetBtn").disabled = locked;
    $("inputSubjectId").disabled = locked;
    $("inputClassId").disabled = locked;
    $("reloadNamesBtn").disabled = locked || state.targets.length === 0;
    $("removeTargetsBtn").disabled = locked || state.selectedTargetIndices.size === 0;
    $("loadEnrolledBtn").disabled = locked;
    $("cookieInput").disabled = locked;
    $("configIdInput").disabled = locked;
    $("namHocInput").disabled = locked;
    $("hocKyInput").disabled = locked;
    $("delayInput").disabled = locked;

    const watchBtn = $("watchToggleBtn");
    if (state.mode === "watching" && state.busy) {
      const isStopping = state.statusText.includes("dừng");
      watchBtn.disabled = isStopping;
      setBtnIconLabel(watchBtn, isStopping ? "loader" : "square", isStopping ? "Đang dừng…" : "Dừng canh");
      watchBtn.classList.remove("btn-primary");
      watchBtn.classList.add("btn-danger");
    } else {
      setBtnIconLabel(watchBtn, "play", "Bắt đầu canh");
      watchBtn.classList.add("btn-primary");
      watchBtn.classList.remove("btn-danger");
      watchBtn.disabled = locked || state.watchPairs.length === 0;
    }
    $("removeWatchBtn").disabled = locked || state.selectedWatchCodes.size === 0;
    syncTransferChoice();
  }

  function renderTargets() {
    const tbody = $("targetsBody");
    tbody.replaceChildren();
    $("targetCountBadge").textContent = `${state.targets.length} MÔN`;
    $("targetsEmpty").style.display = state.targets.length ? "none" : "flex";
    $("selectAllTargets").checked =
      state.targets.length > 0 && state.selectedTargetIndices.size === state.targets.length;

    state.targets.forEach((t, idx) => {
      const tr = document.createElement("tr");

      const tdCheck = document.createElement("td");
      tdCheck.className = "col-check";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = state.selectedTargetIndices.has(idx);
      cb.disabled = state.busy;
      cb.addEventListener("change", () => {
        if (cb.checked) state.selectedTargetIndices.add(idx);
        else state.selectedTargetIndices.delete(idx);
        syncDisabledControls();
      });
      tdCheck.appendChild(cb);

      const tdCode = document.createElement("td");
      const strong = document.createElement("strong");
      strong.textContent = t.ma_mon;
      tdCode.appendChild(strong);

      const tdName = document.createElement("td");
      const resolved = t.ten_mon_full || state.catalog[t.ma_mon] || "Chưa tải tên môn";
      tdName.textContent = resolved;
      if (!t.ten_mon_full && !state.catalog[t.ma_mon]) tdName.style.color = "#6E8898";

      const tdClass = document.createElement("td");
      tdClass.textContent = t.ma_lop_hp || "ANY";
      tdClass.style.fontFamily = "var(--mono)";

      tr.append(tdCheck, tdCode, tdName, tdClass);
      tbody.appendChild(tr);
    });
    syncDisabledControls();
    updateTelemetry();
  }

  function renderTermMeta() {
    const cfg = getConfig();
    $("termMeta").textContent = `YEAR ${cfg.nam_hoc || "—"}  //  TERM ${cfg.hoc_ky || "—"}  //  CFG ${cfg.config_id || "—"}`;
  }

  function renderEnrolled() {
    renderTermMeta();
    const tbody = $("enrolledBody");
    tbody.replaceChildren();
    const rows = state.enrolledSnapshot?.enrolled || [];
    $("enrolledEmpty").style.display = rows.length ? "none" : "flex";
    if (!rows.length && state.mode === "loading_transfer" && state.busy) {
      $("enrolledEmpty").textContent = "[ SCANNING ] Đang tải lớp đã đăng ký…";
    } else if (!rows.length) {
      $("enrolledEmpty").textContent = state.enrolledSnapshot
        ? "[ EMPTY ] Chưa có lớp đã đăng ký trong đợt này"
        : "[ STANDBY ] Bấm “Tải lớp đã đăng ký” để quét danh sách";
    }

    rows.forEach((row) => {
      const tr = document.createElement("tr");
      tr.className = "clickable" + (row.code === state.selectedEnrolledCode ? " selected" : "");
      const tdCode = document.createElement("td");
      const strong = document.createElement("strong");
      strong.textContent = row.code;
      tdCode.appendChild(strong);
      const tdName = document.createElement("td");
      tdName.textContent = row.name || row.subject;
      tr.append(tdCode, tdName);
      tr.addEventListener("click", () => {
        if (state.busy) return;
        state.selectedEnrolledCode = row.code;
        renderEnrolled();
        populateDestinations();
      });
      tbody.appendChild(tr);
    });
    populateDestinations();
  }

  function getSelectedEnrolled() {
    const rows = state.enrolledSnapshot?.enrolled || [];
    return rows.find((r) => r.code === state.selectedEnrolledCode) || null;
  }

  function populateDestinations() {
    const select = $("destinationSelect");
    const prev = select.value;
    select.replaceChildren();

    const src = getSelectedEnrolled();
    if (!src) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "— Chọn lớp ở bảng trên trước —";
      select.appendChild(opt);
      select.disabled = true;
      $("transferNote").className = "transfer-note";
      $("transferNote").textContent = state.enrolledSnapshot
        ? "// Chọn một học phần trong bảng để xem các lớp cùng môn."
        : "";
      syncTransferChoice();
      return;
    }

    const alts = src.alternatives || [];
    if (!alts.length || (alts.length === 1 && alts[0].error && !alts[0].code)) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Không tìm thấy lớp khác";
      select.appendChild(opt);
      select.disabled = true;
      $("transferNote").className = "transfer-note err";
      $("transferNote").textContent = alts[0]?.error || "Không tìm thấy lớp khác cho môn này.";
      syncTransferChoice();
      return;
    }

    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = `— Chọn lớp đích (${alts.length} lớp) —`;
    select.appendChild(placeholder);

    alts.forEach((alt) => {
      const opt = document.createElement("option");
      opt.value = alt.code;
      const seat = alt.si_so != null && alt.gioi_han != null ? ` (${alt.si_so}/${alt.gioi_han})` : "";
      const flag = alt.error ? " [ERR]" : alt.available ? " [OPEN]" : " [FULL]";
      opt.textContent = `${alt.code}${seat}${flag}`;
      select.appendChild(opt);
    });

    select.disabled = state.busy;
    if (alts.some((a) => a.code === prev)) select.value = prev;
    syncTransferChoice();
  }

  function syncTransferChoice() {
    const src = getSelectedEnrolled();
    const targetCode = $("destinationSelect").value;
    const note = $("transferNote");
    const transferBtn = $("transferNowBtn");
    const addWatchBtn = $("addWatchBtn");

    transferBtn.disabled = true;
    addWatchBtn.disabled = true;
    if (!src || !targetCode) return;

    const alt = (src.alternatives || []).find((a) => a.code === targetCode);
    if (!alt) return;

    if (alt.error) {
      note.className = "transfer-note err";
      note.textContent = `[ERR] ${alt.error}`;
      return;
    }

    const lines = [`${src.code} → ${alt.code} · Sĩ số ${alt.si_so}/${alt.gioi_han}${alt.available ? "" : " · FULL"}`];
    const sched = [
      alt.thu ? `Thứ ${alt.thu}` : "",
      alt.tiet ? `Tiết ${alt.tiet}` : "",
      alt.phong ? `Phòng ${alt.phong}` : "",
    ].filter(Boolean).join(" · ");
    if (sched) lines.push(sched);
    if (alt.giang_vien) lines.push(`GV: ${alt.giang_vien}`);

    note.className = "transfer-note ok";
    note.textContent = lines.join("\n");

    if (!state.busy) {
      const alreadyQueued = state.watchPairs.some((p) => p.source === src.code);
      addWatchBtn.disabled = alreadyQueued;
      if (alt.available) transferBtn.disabled = false;
    }
  }

  function renderWatchPairs() {
    $("watchTitle").textContent = `DANH SÁCH CANH (${state.watchPairs.length})`;
    const tbody = $("watchBody");
    tbody.replaceChildren();
    $("watchEmpty").style.display = state.watchPairs.length ? "none" : "flex";
    $("selectAllWatch").checked =
      state.watchPairs.length > 0 && state.selectedWatchCodes.size === state.watchPairs.length;

    state.watchPairs.forEach((p) => {
      const tr = document.createElement("tr");

      const tdCheck = document.createElement("td");
      tdCheck.className = "col-check";
      const cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = state.selectedWatchCodes.has(p.source);
      cb.disabled = state.busy;
      cb.addEventListener("change", () => {
        if (cb.checked) state.selectedWatchCodes.add(p.source);
        else state.selectedWatchCodes.delete(p.source);
        syncDisabledControls();
      });
      tdCheck.appendChild(cb);

      const tdOld = document.createElement("td");
      const sOld = document.createElement("strong");
      sOld.textContent = p.source;
      tdOld.appendChild(sOld);
      tdOld.title = p.name;

      const tdNew = document.createElement("td");
      tdNew.textContent = p.target;
      tdNew.style.fontFamily = "var(--mono)";

      const tdStatus = document.createElement("td");
      const status = state.watchStatus[p.source] || "Chờ bắt đầu";
      const chip = document.createElement("span");
      chip.className = "watch-chip";
      if (status.includes("chờ") || status.includes("hết chỗ")) chip.classList.add("waiting");
      else if (status.includes("Đang chuyển") || status.includes("xác minh") || status.includes("Đã chuyển")) chip.classList.add("active");
      else if (status.includes("Lỗi") || status.includes("Trùng") || status.includes("nhật ký")) chip.classList.add("error");
      chip.textContent = status;
      tdStatus.appendChild(chip);

      tr.append(tdCheck, tdOld, tdNew, tdStatus);
      tbody.appendChild(tr);
    });
    syncDisabledControls();
    updateTelemetry();
  }

  function renderLogs() {
    const body = $("logBody");
    const wasAtBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 60;
    const tagMap = {
      info: "INFO",
      success: "OK",
      error: "ERR",
      warn: "WARN",
      request: "REQ",
    };

    body.replaceChildren();
    if (!state.logs.length) {
      const empty = document.createElement("div");
      empty.className = "log-empty";
      empty.textContent = "[ IDLE ] Chờ tín hiệu điều khiển…";
      body.appendChild(empty);
      return;
    }

    state.logs.forEach((entry) => {
      const item = document.createElement("div");
      item.className = `log-item ${entry.level}`;
      const meta = document.createElement("div");
      meta.className = "log-meta";
      const time = document.createElement("span");
      time.className = "log-time";
      time.textContent = `[${entry.time}]`;
      const tag = document.createElement("span");
      tag.className = `log-tag ${entry.level}`;
      tag.textContent = `[${tagMap[entry.level] || "INFO"}]`;
      meta.append(time, tag);

      const text = document.createElement("div");
      text.textContent = entry.message;

      item.append(meta, text);
      body.appendChild(item);
    });

    if (wasAtBottom) body.scrollTop = body.scrollHeight;
  }

  function applyServerSnapshot(snap) {
    const wasBusy = state.busy;
    const prevMode = state.mode;
    state.busy = Boolean(snap.busy);
    state.mode = snap.mode || "idle";
    state.statusText = snap.status_text || "Đang chờ";
    state.infoText = snap.info_text || "Chưa bắt đầu phiên đăng ký";
    state.retryIn = snap.retry_in || 0;
    state.retryReason = snap.retry_reason || "";
    state.logs = Array.isArray(snap.logs) ? snap.logs : [];

    const isRegUpdate = state.mode === "registering" || (wasBusy && prevMode === "registering");
    if (isRegUpdate && Array.isArray(snap.targets)) {
      state.targets = snap.targets;
      state.selectedTargetIndices.clear();
      saveLocal();
      renderTargets();
    }

    const isWatchUpdate =
      state.mode === "watching" ||
      state.mode === "transferring" ||
      (wasBusy && (prevMode === "watching" || prevMode === "transferring"));
    if (isWatchUpdate && Array.isArray(snap.watch_pairs)) {
      state.watchPairs = snap.watch_pairs;
      state.selectedWatchCodes.clear();
      saveLocal();
    }

    state.watchStatus = snap.watch_status || {};
    if (snap.enrolled_snapshot) {
      state.enrolledSnapshot = snap.enrolled_snapshot;
      if (snap.enrolled_snapshot.catalog) {
        Object.assign(state.catalog, snap.enrolled_snapshot.catalog);
      }
      renderEnrolled();
      renderTargets();
    }
    renderWatchPairs();
    renderHeader();
    renderLogs();
  }

  function connectEvents() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    const qs = new URLSearchParams({ session_id: state.sessionId });
    if (state.accessKey) qs.set("access_key", state.accessKey);
    const es = new EventSource(`/api/events?${qs.toString()}`);
    state.eventSource = es;

    es.onopen = () => setLinkStatus("LIVE", "live");
    es.onmessage = (evt) => {
      setLinkStatus("LIVE", "live");
      try {
        applyServerSnapshot(JSON.parse(evt.data));
      } catch {
        // ignore invalid event
      }
    };
    es.onerror = () => setLinkStatus("RETRY", "err");
  }

  async function lookupNames() {
    const cfg = getConfig();
    if (!hasFullConfig(cfg)) {
      switchTab("settings");
      showToast("Điền đủ cookie, mã cấu hình, năm học và học kỳ.");
      return;
    }
    $("reloadNamesBtn").disabled = true;
    try {
      const res = await apiFetch("/api/catalog", {
        method: "POST",
        body: JSON.stringify({ ...cfg, subjects: [] }),
      });
      Object.assign(state.catalog, res.names || {});
      state.targets.forEach((t) => {
        if (state.catalog[t.ma_mon]) t.ten_mon_full = state.catalog[t.ma_mon];
      });
      saveLocal();
      renderTargets();
      showToast(`Đã cập nhật tên ${res.total || 0} môn học.`);
    } catch (err) {
      showToast(err.message);
    } finally {
      syncDisabledControls();
    }
  }

  async function startRegistration() {
    if (!state.targets.length) {
      switchTab("courses");
      $("inputSubjectId").focus();
      showToast("Thêm ít nhất một học phần để bắt đầu.");
      return;
    }
    const delay = readDelay(true);
    if (delay === null) return;
    const cfg = getConfig();
    if (!hasFullConfig(cfg)) {
      switchTab("settings");
      showToast("Điền đủ cookie, mã cấu hình, năm học và học kỳ.");
      return;
    }
    saveLocal();
    try {
      const res = await apiFetch("/api/register/start", {
        method: "POST",
        body: JSON.stringify({ ...cfg, delay, targets: state.targets }),
      });
      applyServerSnapshot(res.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function loadEnrolled() {
    const cfg = getConfig();
    if (!hasFullConfig(cfg)) {
      switchTab("settings");
      showToast("Điền đủ cookie, mã cấu hình, năm học và học kỳ.");
      return;
    }
    saveLocal();
    try {
      const res = await apiFetch("/api/transfer/load", {
        method: "POST",
        body: JSON.stringify(cfg),
      });
      applyServerSnapshot(res.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function submitSingleTransfer() {
    const src = getSelectedEnrolled();
    const target = $("destinationSelect").value;
    if (!src || !target) return;
    if (!confirm(`${src.name}\n\nChuyển từ ${src.code} sang ${target}?`)) return;
    const cfg = getConfig();
    saveLocal();
    try {
      const res = await apiFetch("/api/transfer/submit", {
        method: "POST",
        body: JSON.stringify({
          ...cfg,
          source: { code: src.code, subject: src.subject, name: src.name },
          target,
        }),
      });
      applyServerSnapshot(res.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function toggleWatch() {
    if (state.busy && state.mode === "watching") {
      await stopCurrentJob();
      return;
    }
    if (!state.watchPairs.length) return;
    const delay = readDelay(true);
    if (delay === null) return;
    const cfg = getConfig();
    if (!hasFullConfig(cfg)) {
      switchTab("settings");
      showToast("Điền đủ cookie, mã cấu hình, năm học và học kỳ.");
      return;
    }
    const interval = Math.max(1.0, delay);
    const summary = state.watchPairs.map((p) => `${p.source} → ${p.target}`).join("\n");
    if (!confirm(`${summary}\n\nKiểm tra mỗi ${interval} giây và tự chuyển khi có chỗ. Bắt đầu canh?`)) return;
    saveLocal();
    try {
      const res = await apiFetch("/api/transfer/watch", {
        method: "POST",
        body: JSON.stringify({ ...cfg, delay: interval, pairs: state.watchPairs }),
      });
      applyServerSnapshot(res.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function stopCurrentJob() {
    try {
      const res = await apiFetch("/api/stop", { method: "POST" });
      if (res.state) applyServerSnapshot(res.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  function importConfigObject(obj) {
    if (!obj || typeof obj !== "object") return false;
    let changed = false;
    if (typeof obj.cookie === "string" && obj.cookie.trim()) {
      $("cookieInput").value = obj.cookie.trim();
      changed = true;
    }
    if (obj.config_id) {
      $("configIdInput").value = String(obj.config_id).trim();
      changed = true;
    }
    if (obj.nam_hoc) {
      $("namHocInput").value = String(obj.nam_hoc).trim();
      changed = true;
    }
    if (obj.hoc_ky) {
      $("hocKyInput").value = String(obj.hoc_ky).trim();
      changed = true;
    }
    if (changed) {
      saveLocal();
      renderTermMeta();
      showToast("Đã đồng bộ cấu hình & cookie!");
    }
    return changed;
  }

  function bindEvents() {
    document.querySelectorAll(".tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    $("primaryActionBtn").addEventListener("click", () => {
      if (state.busy) stopCurrentJob();
      else if (state.activeTab === "transfer") loadEnrolled();
      else startRegistration();
    });

    $("addTargetForm").addEventListener("submit", (e) => {
      e.preventDefault();
      if (state.busy) return;
      const maMon = $("inputSubjectId").value.trim().toUpperCase();
      const maLop = $("inputClassId").value.trim().toUpperCase();
      if (!maMon) {
        $("inputSubjectId").focus();
        showToast("Nhập mã môn để thêm học phần.");
        return;
      }
      state.targets.push({
        ma_mon: maMon,
        ma_lop_hp: maLop,
        ten_mon_full: state.catalog[maMon] || "",
      });
      $("inputSubjectId").value = "";
      $("inputClassId").value = "";
      $("inputSubjectId").focus();
      saveLocal();
      renderTargets();
      if (!state.catalog[maMon] && hasFullConfig(getConfig())) lookupNames();
    });

    $("reloadNamesBtn").addEventListener("click", lookupNames);

    $("selectAllTargets").addEventListener("change", (e) => {
      state.selectedTargetIndices.clear();
      if (e.target.checked) state.targets.forEach((_, idx) => state.selectedTargetIndices.add(idx));
      renderTargets();
    });

    $("removeTargetsBtn").addEventListener("click", () => {
      if (state.busy || !state.selectedTargetIndices.size) return;
      if (!confirm("Xóa các học phần đã chọn?")) return;
      state.targets = state.targets.filter((_, idx) => !state.selectedTargetIndices.has(idx));
      state.selectedTargetIndices.clear();
      saveLocal();
      renderTargets();
    });

    $("loadEnrolledBtn").addEventListener("click", loadEnrolled);
    $("destinationSelect").addEventListener("change", syncTransferChoice);
    $("transferNowBtn").addEventListener("click", submitSingleTransfer);

    $("addWatchBtn").addEventListener("click", () => {
      const src = getSelectedEnrolled();
      const target = $("destinationSelect").value;
      if (!src || !target) return;
      if (state.watchPairs.some((p) => p.source === src.code)) {
        showToast("Lớp này đã có trong danh sách canh.");
        return;
      }
      state.watchPairs.push({ source: src.code, target, subject: src.subject, name: src.name });
      saveLocal();
      renderWatchPairs();
      syncTransferChoice();
      showToast(`Đã thêm ${src.code} → ${target}`);
    });

    $("selectAllWatch").addEventListener("change", (e) => {
      state.selectedWatchCodes.clear();
      if (e.target.checked) state.watchPairs.forEach((p) => state.selectedWatchCodes.add(p.source));
      renderWatchPairs();
    });

    $("removeWatchBtn").addEventListener("click", () => {
      if (state.busy || !state.selectedWatchCodes.size) return;
      state.watchPairs = state.watchPairs.filter((p) => !state.selectedWatchCodes.has(p.source));
      state.selectedWatchCodes.clear();
      saveLocal();
      renderWatchPairs();
      syncTransferChoice();
    });

    $("watchToggleBtn").addEventListener("click", toggleWatch);

    $("toggleCookieBtn").addEventListener("click", () => {
      const input = $("cookieInput");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      setBtnIconLabel($("toggleCookieBtn"), show ? "eyeOff" : "eye", show ? "Ẩn" : "Hiện");
    });

    $("copyCookieBtn").addEventListener("click", async () => {
      const val = $("cookieInput").value.trim();
      if (!val) return;
      try {
        await navigator.clipboard.writeText(val);
        showToast("Đã sao chép cookie.");
      } catch {
        showToast("Không truy cập được clipboard.");
      }
    });

    $("pasteJsonBtn").addEventListener("click", async () => {
      let text = "";
      try {
        text = await navigator.clipboard.readText();
      } catch {
        text = prompt("Dán nội dung JSON từ extension hoặc cookie:") || "";
      }
      text = text.trim();
      if (!text) return;
      if (text.startsWith("{")) {
        try {
          if (importConfigObject(JSON.parse(text))) return;
        } catch {
          // fallback to raw cookie
        }
      }
      $("cookieInput").value = text;
      saveLocal();
      showToast("Đã dán cookie.");
    });

    ["cookieInput", "configIdInput", "namHocInput", "hocKyInput", "delayInput", "rememberCookieCheck", "accessKeyInput"].forEach((id) => {
      $(id).addEventListener("change", () => {
        saveLocal();
        renderTermMeta();
        if (id === "accessKeyInput") connectEvents();
      });
    });

    $("clearLocalBtn").addEventListener("click", () => {
      if (!confirm("Xóa toàn bộ cookie và cấu hình đã lưu trên trình duyệt này?")) return;
      localStorage.removeItem(STORAGE_KEY);
      $("cookieInput").value = "";
      $("rememberCookieCheck").checked = false;
      state.targets = [];
      state.watchPairs = [];
      state.selectedTargetIndices.clear();
      state.selectedWatchCodes.clear();
      renderTargets();
      renderWatchPairs();
      showToast("Đã xóa dữ liệu cục bộ.");
    });

    $("clearLogBtn").addEventListener("click", async () => {
      try {
        await apiFetch("/api/logs/clear", { method: "POST" });
      } catch {
        state.logs = [];
        renderLogs();
      }
    });

    window.addEventListener("message", (event) => {
      if (event.source !== window || !event.data || event.data.type !== "USSH_SNIPER_IMPORT") return;
      importConfigObject(event.data.payload);
    });
  }

  async function init() {
    loadLocal();
    setBtnIconLabel($("toggleCookieBtn"), "eye", "Hiện");
    bindEvents();
    updateClock();
    renderTargets();
    renderEnrolled();
    renderWatchPairs();
    renderHeader();

    state.clockTimer = setInterval(updateClock, 1000);
    state.retryTimer = setInterval(() => {
      if (state.retryIn > 0) {
        state.retryIn = Math.max(0, state.retryIn - 1);
        renderRetryBanner();
      }
    }, 1000);

    try {
      const health = await fetch("/api/health").then((r) => r.json());
      state.authRequired = Boolean(health.auth_required);
      $("accessKeyWrap").hidden = !state.authRequired;
    } catch {
      setLinkStatus("OFFLINE", "err");
    }

    connectEvents();
  }

  init();
})();
