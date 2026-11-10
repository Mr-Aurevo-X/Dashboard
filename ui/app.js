/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
(function () {
  "use strict";

  const SEGMENTS = 36;
  const SWEEP = 270;
  const START_DEG = 135;
  const SCALE = [
    [0, [47, 214, 181]],
    [0.4, [63, 184, 255]],
    [0.68, [124, 108, 255]],
    [0.75, [240, 180, 70]],
    [0.88, [255, 110, 60]],
    [1, [255, 45, 85]],
  ];
  const KIND_LABEL = {
    fixed: "Interne",
    removable: "Amovible",
    network: "Réseau",
    optical: "Optique",
    ram: "RAM",
  };
  const PREF_KEY = "dashboard.refreshMs";
  const IO_MS = 1000;
  const IO_ACTIVE = 32 * 1024;
  const TEMP_WARN = 55;
  const TEMP_CRIT = 70;

  const $ = (id) => document.getElementById(id);
  const grid = $("driveGrid");
  const cards = new Map();
  let timer = 0;
  let inFlight = false;
  let ioInFlight = false;
  let firstLoad = true;

  function fmtBytes(n) {
    const units = ["o", "Ko", "Mo", "Go", "To", "Po"];
    let i = 0;
    let v = Number(n) || 0;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i++;
    }
    const digits = v >= 100 || i === 0 ? 0 : 1;
    return `${v.toFixed(digits).replace(".", ",")} ${units[i]}`;
  }

  function colorAt(f) {
    const t = Math.max(0, Math.min(1, f));
    for (let i = 1; i < SCALE.length; i++) {
      const [f1, c1] = SCALE[i];
      const [f0, c0] = SCALE[i - 1];
      if (t <= f1) {
        const k = (t - f0) / (f1 - f0 || 1);
        return `rgb(${c0.map((c, j) => Math.round(c + (c1[j] - c) * k)).join(",")})`;
      }
    }
    return `rgb(${SCALE[SCALE.length - 1][1].join(",")})`;
  }

  function polar(r, deg) {
    const a = (deg * Math.PI) / 180;
    return `${(60 + r * Math.cos(a)).toFixed(2)} ${(60 + r * Math.sin(a)).toFixed(2)}`;
  }

  const SEGMENTS_SVG = Array.from({ length: SEGMENTS }, (_, i) => {
    const deg = START_DEG + ((i + 0.5) * SWEEP) / SEGMENTS;
    const color = colorAt(i / (SEGMENTS - 1));
    return (
      `<path class="seg" d="M ${polar(45, deg)} L ${polar(56, deg)}" ` +
      `style="--c:${color};transition-delay:${i * 14}ms"/>`
    );
  }).join("");

  const INNER_ARC = `M ${polar(38, START_DEG)} A 38 38 0 1 1 ${polar(38, START_DEG + SWEEP)}`;

  function gaugeMarkup() {
    return (
      '<svg viewBox="0 0 120 120" aria-hidden="true">' +
      `<path class="inner" d="${INNER_ARC}"/>` +
      SEGMENTS_SVG +
      "</svg>" +
      '<div class="readout"><span class="pct">0<small>%</small></span><span class="sub"></span></div>' +
      '<span class="temp" hidden></span>'
    );
  }

  function ioMarkup() {
    return (
      '<div class="io">' +
      '<span class="io-r"><i aria-hidden="true"></i>Lect. <b>0 o/s</b></span>' +
      '<span class="io-w"><i aria-hidden="true"></i>Écr. <b>0 o/s</b></span>' +
      "</div>"
    );
  }

  function setIo(root, io) {
    const r = (io && io.read) || 0;
    const w = (io && io.write) || 0;
    root.querySelector(".io-r b").textContent = `${fmtBytes(r)}/s`;
    root.querySelector(".io-w b").textContent = `${fmtBytes(w)}/s`;
    root.classList.toggle("is-reading", r >= IO_ACTIVE);
    root.classList.toggle("is-writing", w >= IO_ACTIVE);
  }

  function setTemp(el, t) {
    el.hidden = !t;
    if (!t) return;
    const crit = t.critical ? Math.min(t.critical, t.warning || t.critical) : TEMP_CRIT;
    const warn = t.warning ? Math.min(TEMP_WARN, t.warning - 10) : TEMP_WARN;
    el.className = `temp ${t.celsius >= crit ? "lvl-crit" : t.celsius >= warn ? "lvl-warn" : "lvl-ok"}`;
    el.textContent = `${t.celsius} °C`;
    el.title = t.warning ? `Alerte constructeur : ${t.warning} °C` : "Température SMART";
  }

  function setGauge(el, percent, sub) {
    const p = Math.max(0, Math.min(100, percent));
    const lit = p > 0 ? Math.max(1, Math.round((p / 100) * SEGMENTS)) : 0;
    el.style.setProperty("--lvl", colorAt(p / 100));
    el.querySelectorAll(".seg").forEach((seg, i) => {
      seg.classList.toggle("on", i < lit);
      seg.classList.toggle("head", i === lit - 1);
    });
    el.querySelector(".pct").innerHTML = `${Math.round(p)}<small>%</small>`;
    el.querySelector(".sub").textContent = sub;
  }

  function createCard(d) {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "drive";
    el.dataset.letter = d.letter;
    el.title = `Ouvrir ${d.root}`;
    el.innerHTML =
      '<div class="drive-head">' +
      `<span class="drive-letter">${d.letter}:</span>` +
      '<div class="drive-name"><strong></strong><span></span></div>' +
      '<span class="chip"></span>' +
      "</div>" +
      `<div class="gauge">${gaugeMarkup()}</div>` +
      ioMarkup() +
      '<dl class="stats">' +
      '<div><dt>Utilisé</dt><dd data-k="used"></dd></div>' +
      '<div><dt>Libre</dt><dd data-k="free"></dd></div>' +
      '<div><dt>Total</dt><dd data-k="total"></dd></div>' +
      "</dl>";
    el.addEventListener("click", () => {
      const api = window.pywebview && window.pywebview.api;
      if (api) api.open_drive(d.letter);
    });
    return el;
  }

  function updateCard(el, d) {
    const name = d.label || (d.kind === "fixed" ? "Disque local" : KIND_LABEL[d.kind] || "Volume");
    el.querySelector(".drive-name strong").textContent = name;
    const sub = el.querySelector(".drive-name span");
    sub.textContent = [d.fs, d.model].filter(Boolean).join(" · ") || "—";
    sub.title = sub.textContent;
    const chip = el.querySelector(".chip");
    chip.className = `chip ${d.kind} bus-${(d.bus || "").toLowerCase()}`;
    chip.textContent = d.bus || KIND_LABEL[d.kind] || d.kind;
    el.style.setProperty("--lvl", colorAt(d.percent / 100));
    setGauge(el.querySelector(".gauge"), d.percent, `${fmtBytes(d.free)} libres`);
    setTemp(el.querySelector(".temp"), d.temp);
    el.querySelector('[data-k="used"]').textContent = fmtBytes(d.used);
    el.querySelector('[data-k="free"]').textContent = fmtBytes(d.free);
    el.querySelector('[data-k="total"]').textContent = fmtBytes(d.total);
  }

  function toast(text, kind) {
    const t = document.createElement("div");
    t.className = `toast ${kind}`;
    t.textContent = text;
    $("toasts").appendChild(t);
    setTimeout(() => t.classList.add("is-out"), 3200);
    setTimeout(() => t.remove(), 3700);
  }

  function driveKey(d) {
    return `${d.letter}:${d.serial}`;
  }

  function render(list) {
    const seen = new Set();
    list.forEach((d, idx) => {
      const key = driveKey(d);
      seen.add(key);
      let el = cards.get(key);
      if (!el) {
        el = createCard(d);
        cards.set(key, el);
        if (!firstLoad) {
          el.classList.add("is-new");
          setTimeout(() => el.classList.remove("is-new"), 2500);
          toast(`${d.letter}: ${d.label || KIND_LABEL[d.kind] || ""} branché`, "add");
        }
      }
      if (grid.children[idx] !== el) grid.insertBefore(el, grid.children[idx] || null);
      updateCard(el, d);
    });

    for (const [key, el] of cards) {
      if (seen.has(key)) continue;
      cards.delete(key);
      toast(`${el.dataset.letter}: retiré`, "remove");
      el.classList.add("is-leaving");
      setTimeout(() => el.remove(), 380);
    }

    const total = list.reduce((a, d) => a + d.total, 0);
    const free = list.reduce((a, d) => a + d.free, 0);
    const used = total - free;
    setGauge($("totalGauge"), total ? (used * 100) / total : 0, `${fmtBytes(free)} libres`);
    $("totUsed").textContent = fmtBytes(used);
    $("totFree").textContent = fmtBytes(free);
    $("totSize").textContent = fmtBytes(total);
    $("totCount").textContent = String(list.length);
    $("empty").hidden = list.length > 0;
    $("meta").textContent =
      `${list.length} volume${list.length > 1 ? "s" : ""} · mis à jour ${new Date().toLocaleTimeString("fr-BE")}`;
    firstLoad = false;
  }

  async function refresh() {
    if (inFlight || document.hidden) return;
    const api = window.pywebview && window.pywebview.api;
    if (!api) return;
    inFlight = true;
    try {
      const res = await api.list_drives();
      $("liveBadge").classList.toggle("is-off", !res.ok);
      if (res.ok) {
        render(res.drives || []);
        const missingTemp = (res.drives || []).some((d) => d.bus && d.bus !== "USB" && !d.temp);
        $("btnAdmin").hidden = res.admin || !missingTemp;
      }
    } catch (_) {
      $("liveBadge").classList.add("is-off");
    } finally {
      inFlight = false;
    }
  }

  async function refreshIo() {
    if (ioInFlight || document.hidden) return;
    const api = window.pywebview && window.pywebview.api;
    if (!api || !api.disk_io) return;
    ioInFlight = true;
    try {
      const res = await api.disk_io();
      if (!res || !res.ok) return;
      for (const el of cards.values()) setIo(el, res.io[el.dataset.letter]);
      setIo($("totIo"), res.io.TOTAL);
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      ioInFlight = false;
    }
  }

  function schedule() {
    clearInterval(timer);
    timer = setInterval(refresh, Number($("refreshSel").value) || 5000);
  }

  function boot() {
    $("totalGauge").innerHTML = gaugeMarkup();
    const saved = localStorage.getItem(PREF_KEY);
    if (saved && $("refreshSel").querySelector(`option[value="${saved}"]`)) $("refreshSel").value = saved;
    $("refreshSel").addEventListener("change", () => {
      localStorage.setItem(PREF_KEY, $("refreshSel").value);
      schedule();
      refresh();
    });
    $("btnAdmin").addEventListener("click", async () => {
      const res = await window.pywebview.api.relaunch_admin();
      if (res && !res.ok) toast("Élévation annulée", "remove");
    });
    setInterval(refreshIo, IO_MS);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    const api = window.pywebview && window.pywebview.api;
    if (api && api.get_version) {
      api.get_version().then((r) => r && r.ok && ($("version").textContent = `v${r.version}`));
    }
    refresh();
    schedule();
  }

  if (window.pywebview && window.pywebview.api) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();
