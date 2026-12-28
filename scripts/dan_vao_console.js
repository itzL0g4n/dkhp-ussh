// ==UserScript==
// @name         USSH - Xem mã đợt đăng ký học phần
// @match        https://hcmussh.edu.vn/user/dang-ky-hoc-phan*
// @run-at       document-start
// @grant        none
// @inject-into  page
// ==/UserScript==

(() => {
    "use strict";
    if (location.origin !== "https://hcmussh.edu.vn") {
        console.warn("Hãy chạy trên trang đăng ký học phần USSH.");
        return;
    }
    const key = Symbol.for("ussh.dkhp.config");
    if (window[key]) {
        window[key].scan();
        return;
    }

    let last = null;
    let toast;
    function show(info) {
        const text = "Mã đợt " + info.id + "  ·  " + (info.year || "Chưa rõ năm học") +
            "  ·  Học kỳ " + (info.term || "?");
        console.info("[USSH] " + text);
        if (!document.body) return;
        toast?.remove();
        const box = document.createElement("button");
        toast = box;
        box.type = "button";
        box.style.cssText = "position:fixed;top:16px;right:16px;z-index:2147483647;padding:14px;" +
            "border:0;border-radius:7px;color:white;background:#006a64;font:600 15px Segoe UI,sans-serif;cursor:pointer";
        box.textContent = text + "   ×";
        box.onclick = () => box.remove();
        document.body.appendChild(box);
        setTimeout(() => box.remove(), 20000);
    }

    function found(id, year, term) {
        id = String(id ?? "").trim();
        if (!/^[1-9]\d*$/.test(id)) return;
        const previous = last?.id === id ? last : null;
        year = String(year || "").match(/\d{4}\s*-\s*\d{4}/)?.[0] || previous?.year;
        term = String(term || "").match(/^(?:Học kỳ\s*)?(\d+)$/i)?.[1] || previous?.term;
        if (previous && previous.year === year && previous.term === term) return;
        last = { id, year, term };
        show(last);
    }

    function form(params) {
        for (const prefix of ["cauHinh", "filter[cauHinh]"]) {
            const id = params.get(prefix + "[id]");
            if (id) found(id, params.get(prefix + "[namHoc]"), params.get(prefix + "[hocKy]"));
        }
        if (params.get("idDot")) found(params.get("idDot"), params.get("namHoc"), params.get("hocKy"));
    }

    // Only look for registration fields. An unrelated object's "id" isn't a round ID.
    function inspect(value, inherited = {}, seen = new WeakSet(), depth = 0) {
        if (!value || typeof value !== "object" || depth > 8 || seen.has(value)) return;
        seen.add(value);
        const semester = value.semester || value;
        const year = semester.namHoc || inherited.year;
        const term = semester.hocKy || inherited.term;
        const config = value.cauHinh || value.filter?.cauHinh;
        if (config?.id) found(config.id, config.namHoc || year, config.hocKy || term);
        if (typeof config === "string" && config.trim().startsWith("{")) {
            try {
                const parsed = JSON.parse(config);
                found(parsed.id, parsed.namHoc || year, parsed.hocKy || term);
            } catch {}
        }
        if (value.idDot) found(value.idDot, year, term);
        if (value["cauHinh[id]"] || value["filter[cauHinh][id]"]) form(new Map(Object.entries(value)));
        if (value.nodeType || value === window) return;
        for (const name of Object.keys(value)) {
            if (name.startsWith("_") || ["children", "owner", "ref", "parent", "stateNode"].includes(name)) continue;
            const part = Object.getOwnPropertyDescriptor(value, name)?.value;
            if (part && typeof part === "object") inspect(part, {year, term}, seen, depth + 1);
        }
    }

    function parse(value) {
        try {
            if (value instanceof FormData || value instanceof URLSearchParams) return form(value);
            if (typeof value !== "string") return inspect(value);
            const text = value.trim();
            if (text.startsWith("{") || text.startsWith("[")) inspect(JSON.parse(text));
            else if (/cauHinh|idDot/i.test(text)) form(new URLSearchParams(text));
        } catch {
            // Non-JSON responses and unrelated form bodies can be ignored.
        }
    }

    function scan() {
        const previous = last;
        const fields = new Map();
        for (const el of document.querySelectorAll("[name*='cauHinh'], [name='idDot'], [name='namHoc'], [name='hocKy']")) {
            fields.set(el.name, el.value);
        }
        form(fields);
        for (const el of document.querySelectorAll("[data-id-dot], [data-cau-hinh]")) {
            if (el.dataset.idDot) found(el.dataset.idDot, el.dataset.namHoc, el.dataset.hocKy);
            if (el.dataset.cauHinh) inspect({cauHinh: el.dataset.cauHinh});
        }
        for (const el of document.querySelectorAll("script[type='application/json']")) parse(el.textContent);
        form(new URLSearchParams(location.search));
        for (const item of performance.getEntriesByType("resource")) {
            if (isRegistration(item.name)) form(new URL(item.name).searchParams);
        }
        // The portal can keep the current configuration in mounted components after the first POST.
        const seen = new WeakSet();
        for (const el of document.querySelectorAll("#app, main, main h1, main table, main button")) {
            const prop = Object.keys(el).find(k => k.startsWith("__reactFiber$") || k.startsWith("__reactInternalInstance$"));
            for (let node = prop && el[prop]; node && !seen.has(node); node = node.return) {
                seen.add(node);
                if (typeof node.type === "string") continue;
                inspect(node.memoizedProps, {}, seen);
                inspect(node.memoizedState, {}, seen);
                const active = node.stateNode?.cauHinh;
                if (active) inspect({cauHinh: active}, {}, seen);
            }
            if (el.__vue__) inspect(el.__vue__.$data, {}, seen);
        }
        if (last && last === previous) show(last);
        if (!last) console.info("[USSH] Chưa thấy mã trong trang. Chọn lại đợt hoặc mở danh sách lớp. Giữ nguyên tab, không cần F5.");
    }

    function isRegistration(url) {
        try {
            const parsed = new URL(url, location.href);
            return parsed.origin === location.origin && parsed.pathname.startsWith("/api/dkmh/");
        } catch {
            return false;
        }
    }

    const originalFetch = window.fetch;
    const originalOpen = XMLHttpRequest.prototype.open;
    const originalSend = XMLHttpRequest.prototype.send;
    const watched = new WeakSet();
    XMLHttpRequest.prototype.open = function(method, url, ...args) {
        if (isRegistration(url)) watched.add(this);
        else watched.delete(this);
        return originalOpen.call(this, method, url, ...args);
    };
    XMLHttpRequest.prototype.send = function(body) {
        if (watched.has(this)) {
            parse(body);
            this.addEventListener("load", function() {
                if (this.responseType === "json") parse(this.response);
                else if (!this.responseType || this.responseType === "text") parse(this.responseText);
            }, {once: true});
        }
        return originalSend.apply(this, arguments);
    };
    window.fetch = function(input, init) {
        const observe = isRegistration(input?.url || input);
        if (observe) {
            if (init?.body != null) parse(init.body);
            else if (input instanceof Request && !input.bodyUsed) {
                try { input.clone().text().then(parse).catch(() => {}); } catch {}
            }
        }
        const result = originalFetch.apply(this, arguments);
        if (observe) result.then(response => response.clone().text()).then(parse).catch(() => {});
        return result;
    };

    window[key] = { scan };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", scan, {once: true});
    else scan();
})();
