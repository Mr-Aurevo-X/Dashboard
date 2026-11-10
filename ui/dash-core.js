/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Shared helpers: segmented gauge, formatting, toasts. Exposed as window.Dash. */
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

  const $ = (id) => document.getElementById(id);

  function api() {
    return (window.pywebview && window.pywebview.api) || null;
  }

  function fmtUnits(n, base, units, decimalsUnder = 100) {
    let i = 0;
    let v = Number(n) || 0;
    while (v >= base && i < units.length - 1) {
      v /= base;
      i++;
    }
    const digits = v >= decimalsUnder || i === 0 ? 0 : 1;
    return `${v.toFixed(digits).replace(".", ",")} ${units[i]}`;
  }

  const fmtBytes = (n) => fmtUnits(n, 1024, ["o", "Ko", "Mo", "Go", "To", "Po"]);
  const fmtBits = (n) => fmtUnits(n, 1000, ["b", "Kb", "Mb", "Gb", "Tb"]);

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
    return (
      `<path class="seg" d="M ${polar(45, deg)} L ${polar(56, deg)}" ` +
      `style="--c:${colorAt(i / (SEGMENTS - 1))};transition-delay:${i * 14}ms"/>`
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

  /** Light segments for fraction 0..1 and set --lvl; readout text is left to the caller. */
  function setSegments(el, fraction) {
    const f = Math.max(0, Math.min(1, fraction));
    const lit = f > 0 ? Math.max(1, Math.round(f * SEGMENTS)) : 0;
    el.style.setProperty("--lvl", colorAt(f));
    el.querySelectorAll(".seg").forEach((seg, i) => {
      seg.classList.toggle("on", i < lit);
      seg.classList.toggle("head", i === lit - 1);
    });
  }

  function setReadout(el, main, unit, sub) {
    const pct = el.querySelector(".pct");
    pct.textContent = main;
    const small = document.createElement("small");
    small.textContent = unit;
    pct.appendChild(small);
    el.querySelector(".sub").textContent = sub;
  }

  function toast(text, kind) {
    const t = document.createElement("div");
    t.className = `toast ${kind}`;
    t.textContent = text;
    $("toasts").appendChild(t);
    setTimeout(() => t.classList.add("is-out"), 3200);
    setTimeout(() => t.remove(), 3700);
  }

  const PREF_PRIVACY = "dashboard.privacy";
  const MASK = "•••••••";

  const isPrivate = () => document.documentElement.classList.contains("privacy-on");
  /** Plain-text contexts (tooltips, toasts) where CSS masking cannot apply. */
  const priv = (value) => (isPrivate() ? MASK : value);

  function setPrivacy(on) {
    document.documentElement.classList.toggle("privacy-on", on);
    localStorage.setItem(PREF_PRIVACY, on ? "1" : "0");
    const btn = $("privacyToggle");
    if (btn) {
      btn.setAttribute("aria-pressed", String(on));
      btn.classList.toggle("is-active", on);
    }
    document.dispatchEvent(new CustomEvent("dash:privacy", { detail: on }));
  }

  function bootPrivacy() {
    setPrivacy(localStorage.getItem(PREF_PRIVACY) === "1");
    $("privacyToggle")?.addEventListener("click", () => setPrivacy(!isPrivate()));
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "h") {
        e.preventDefault();
        setPrivacy(!isPrivate());
      }
    });
  }

  window.Dash = { $, api, fmtBytes, fmtBits, colorAt, gaugeMarkup, setSegments, setReadout, toast, isPrivate, priv, bootPrivacy };
})();
