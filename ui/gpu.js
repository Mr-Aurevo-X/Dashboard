/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* GPU tab: NVML (NVIDIA) or LibreHardwareMonitor, one card at a time, missing counters greyed. */
(function () {
  "use strict";

  const D = window.Dash;
  const { $, esc, fmtBytes, fmtNum, fmtPct, fmtMHz, fmtTemp, fmtVolt, colorAt, heatAt, cssVar } = D;

  const HISTORY = 60;
  const PREF = "dashboard.gpu";
  const histById = new Map();
  const peakClock = new Map();
  const peakPower = new Map();
  let visible = false;
  let setKpi = null;
  let last = null;
  let specsKey = "";
  let switchKey = "";
  let selectedId = "";
  try {
    selectedId = localStorage.getItem(PREF) || "";
  } catch (err) {
    selectedId = "";
  }

  for (const id of ["gpuGauge", "gpuTempGauge", "gpuVramGauge", "gpuClockGauge"]) $(id).innerHTML = D.gaugeMarkup();

  const pcieLabel = (gen, width) => (gen ? `PCIe ${gen}.0 x${width}` : "");
  const fmtW = (w) => `${Math.round(w)} W`;
  const fmtRate = (bytesPerSec) => `${fmtBytes(bytesPerSec)}/s`;
  const fmtWh = (wh) => (wh == null ? "—" : `${wh.toFixed(wh < 10 ? 2 : 1).replace(".", ",")} Wh`);
  const sourceLabel = (g) => (g.source === "nvml" ? "NVML" : "LibreHardwareMonitor");

  function vramPair(used, total) {
    if (used == null || !total) return total ? fmtBytes(total) : "—";
    const [nu, uu] = fmtBytes(used).split(" ");
    const [nt, ut] = fmtBytes(total).split(" ");
    return uu === ut ? `${nu} / ${nt} ${ut}` : `${nu} ${uu} / ${nt} ${ut}`;
  }

  function fanText(g) {
    const rpm = g?.fan_rpm?.[0];
    const pct = g?.fans_pct?.[0];
    if (rpm == null && pct == null) return "—";
    if (!rpm && !pct) return "arrêt (0 dB)";
    return [rpm != null ? `${fmtNum(rpm)} tr/min` : "", pct != null ? `${Math.round(pct)} %` : ""].filter(Boolean).join(" · ");
  }

  function shortName(g) {
    const name = String(g.name || g.vendor || "GPU")
      .replace(/^NVIDIA\s+/i, "")
      .replace(/^AMD\s+/i, "")
      .replace(/^Intel\(R\)\s+/i, "")
      .replace(/\(R\)|\(TM\)/gi, "")
      .replace(/\s+/g, " ")
      .trim();
    return g.integrated ? `${name} · iGPU` : name;
  }

  /** Dedicated VRAM. An iGPU with a larger shared pool shows that pool instead. */
  function memoryOf(g) {
    if (g.integrated && g.vram_shared_total > (g.vram_total || 0)) {
      return { used: g.vram_shared_used, total: g.vram_shared_total, shared: true };
    }
    if (g.vram_total > 0) return { used: g.vram_used, total: g.vram_total, shared: false };
    if (g.vram_shared_total > 0) return { used: g.vram_shared_used, total: g.vram_shared_total, shared: true };
    return null;
  }

  function history(id) {
    if (!histById.has(id)) histById.set(id, { usage: [], vram: [], temp: [] });
    return histById.get(id);
  }

  function remember(g) {
    const hist = history(g.id);
    const mem = memoryOf(g);
    hist.usage.push(g.usage == null ? null : g.usage);
    hist.vram.push(mem && mem.used != null && mem.total ? (mem.used / mem.total) * 100 : null);
    hist.temp.push(g.temp == null ? null : g.temp);
    for (const key of Object.keys(hist)) if (hist[key].length > HISTORY) hist[key].shift();
  }

  function gpusOf(res) {
    return res?.gpu?.gpus || [];
  }

  function resolveGpu(gpus) {
    if (!gpus.length) return null;
    const found = gpus.find((g) => g.id === selectedId);
    if (found) return found;
    selectedId = gpus[0].id;
    try {
      localStorage.setItem(PREF, selectedId);
    } catch (err) {
      /* private mode: the choice simply does not persist */
    }
    return gpus[0];
  }

  const STANDARD_NOTE = "Mode standard : les capteurs LibreHardwareMonitor (AMD, Intel, compléments NVIDIA) demandent un lancement administrateur (Lancer.bat). NVML et les moteurs Windows restent affichés.";

  function cardHasMetrics(g) {
    if (!g) return false;
    return g.usage != null || g.temp != null || g.power_w != null || Boolean(g.clocks?.graphics) || g.vram_total > 0 || g.vram_shared_total > 0;
  }

  function emptyHint(res) {
    const sensors = res.sensors || {};
    if (!res.gpu?.nvml && (sensors.status === "loading" || sensors.status === "idle")) {
      return "Initialisation des capteurs matériels (≈ 5 s)…";
    }
    if (!res.gpu?.nvml && sensors.status === "unavailable") {
      return res.admin === false
        ? STANDARD_NOTE
        : "Capteurs GPU indisponibles (NVML absent, LibreHardwareMonitor indisponible). Les moteurs Windows restent affichés.";
    }
    if (res.admin === false) return STANDARD_NOTE;
    return "Aucune carte graphique détectée. Les moteurs et processus Windows restent affichés.";
  }

  function showGauge(el, fraction, main, unit, sub, missing) {
    el.classList.toggle("is-missing", Boolean(missing));
    D.setSegments(el, missing ? 0 : fraction);
    D.setReadout(el, missing ? "—" : main, missing ? "" : unit, sub || (missing ? "indisponible" : ""));
  }

  function paintKpi(id, text) {
    setKpi(id, text);
    const tile = $("gpuKpis").querySelector(`[data-k="${id}"]`)?.parentElement;
    if (tile) tile.classList.toggle("is-missing", text === "—");
  }

  function setSpecs(g) {
    const key = [g.id, g.name, g.driver, g.pcie_gen, g.pcie_width, g.vram_total, g.source].join("|");
    if (key === specsKey) return;
    specsKey = key;
    $("gpuName").textContent = g.name || "Carte graphique";
    const mem = memoryOf(g);
    $("gpuMeta").textContent = [
      g.integrated ? "iGPU" : "Dédié",
      mem && !mem.shared ? `${Math.round(mem.total / 1024 ** 3)} Go VRAM` : "",
      mem?.shared ? "mémoire partagée" : "",
      g.driver && `pilote ${g.driver}`,
      pcieLabel(g.pcie_gen, g.pcie_width),
      sourceLabel(g),
    ].filter(Boolean).join(" · ");
    const limits = g.thresholds || {};
    const powerLimit = g.power_default_w
      ? `${fmtW(g.power_default_w)} (${Math.round(g.power_min_w)}–${Math.round(g.power_max_w)})`
      : "";
    D.specList($("gpuSpecs"), [
      ["Fabricant", g.vendor],
      ["Source", sourceLabel(g)],
      ["Mémoire vidéo", mem && !mem.shared ? fmtBytes(mem.total) : ""],
      ["Mémoire partagée", mem?.shared ? fmtBytes(mem.total) : ""],
      ["Pilote", g.driver],
      ["VBIOS", g.vbios],
      ["Lien PCIe", [
        pcieLabel(g.pcie_gen, g.pcie_width),
        g.pcie_max_gen && (g.pcie_max_gen !== g.pcie_gen || g.pcie_max_width !== g.pcie_width)
          ? `max ${g.pcie_max_gen}.0 x${g.pcie_max_width}`
          : "",
      ].filter(Boolean).join(" · ")],
      ["Fréquence GPU max", g.max_clocks?.graphics ? fmtMHz(g.max_clocks.graphics) : ""],
      ["Fréquence mémoire max", g.max_clocks?.memory ? fmtMHz(g.max_clocks.memory) : ""],
      ["Limite de puissance", powerLimit],
      ["Ralentissement thermique", limits.slowdown ? fmtTemp(limits.slowdown) : ""],
      ["Arrêt thermique", limits.shutdown ? fmtTemp(limits.shutdown) : ""],
    ]);
  }

  function ensureKpis() {
    if (setKpi) return;
    setKpi = D.kpiTiles($("gpuKpis"), [
      { id: "memclk", label: "Fréq. mémoire", color: "#3fb8ff" },
      { id: "memctrl", label: "Contrôleur mémoire", color: "#7c6cff" },
      { id: "fan", label: "Ventilateur", color: "#4fd1ff" },
      { id: "volt", label: "Tension", color: "#f0b446" },
      { id: "rx", label: "PCIe ↓", color: "#2fd6b5" },
      { id: "tx", label: "PCIe ↑", color: "#b06bff" },
      { id: "enc", label: "Encodeur", color: "#ff6e3c" },
      { id: "dec", label: "Décodeur", color: "#ff2d55" },
      { id: "memtemp", label: "Temp. mémoire", color: "#8be04e" },
      { id: "energy", label: "Énergie (session)", color: "#f0b446" },
    ]);
  }

  function renderSwitch(gpus) {
    const el = $("gpuSwitch");
    const key = gpus.map((g) => g.id).join("|");
    el.hidden = gpus.length < 2;
    if (gpus.length < 2) return;
    if (key !== switchKey) {
      switchKey = key;
      el.innerHTML = gpus
        .map((g) =>
          `<button type="button" class="gpu-tab" role="tab" data-id="${esc(g.id)}" title="${esc(g.name || "")}">${esc(shortName(g))}</button>`
        )
        .join("");
    }
    el.querySelectorAll(".gpu-tab").forEach((btn) => {
      const on = btn.dataset.id === selectedId;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-selected", String(on));
    });
  }

  function renderEngines(list) {
    $("gpuEngines").innerHTML = list.length
      ? list
          .map((e) => {
            const f = Math.min(1, e.usage / 100);
            return (
              `<div class="engine"><div class="top-row"><span class="top-label"><b>${esc(e.label)}</b></span>` +
              `<span class="top-meta mono">${fmtPct(e.usage, 1)}</span></div>` +
              `<div class="top-bar"><i style="width:${(f * 100).toFixed(1)}%;--c:${colorAt(f)}"></i></div></div>`
            );
          })
          .join("")
      : '<p class="muted">Compteurs moteurs indisponibles.</p>';
  }

  function renderThrottle(list) {
    const known = list.length > 0;
    const active = list.filter((r) => r.on && r.id !== "idle");
    $("gpuThrottle").innerHTML = list
      .map((r) => `<span class="feat${r.on ? (r.id === "idle" ? " on" : " is-warn") : ""}">${esc(r.label)}</span>`)
      .join("");
    const thermal = active.some((r) => r.id.includes("thermal") || r.id === "hw_slowdown" || r.id === "power_brake");
    $("gpuThrottleNote").textContent = !known
      ? "Non pris en charge par cette carte."
      : thermal
        ? "Le GPU baisse sa fréquence pour se protéger : vérifie la ventilation."
        : active.some((r) => r.id === "power")
          ? "Limité par sa puissance max — normal en pleine charge."
          : list.find((r) => r.id === "idle")?.on
            ? "Au repos : fréquence basse pour économiser l'énergie."
            : "Aucun limiteur actif : le GPU peut monter à sa fréquence max.";
  }

  function renderProcs(list) {
    const top = Math.max(1, ...list.map((p) => p.usage));
    $("gpuProcs").innerHTML = list
      .map((p) =>
        `<tr><td>${esc(p.name)}</td><td class="mono num">${p.pid}</td>` +
        `<td class="bar-cell"><div class="mini-bar"><i style="width:${((p.usage / Math.max(top, 25)) * 100).toFixed(1)}%;--c:${colorAt(p.usage / 100)}"></i></div><span class="mono">${fmtPct(p.usage, 1)}</span></td>` +
        `<td class="mono num">${p.vram ? fmtBytes(p.vram) : "—"}</td></tr>`
      )
      .join("") || '<tr><td colspan="4" class="muted">Aucun processus n\'utilise le GPU.</td></tr>';
  }

  function paintSide(g) {
    const mem = g ? memoryOf(g) : null;
    $("gpuSideUsage").textContent = g?.usage == null ? "—" : fmtPct(g.usage);
    $("gpuSideTemp").textContent = fmtTemp(g?.temp);
    $("gpuSideHot").textContent = fmtTemp(g?.hotspot);
    $("gpuSideVram").textContent = mem ? vramPair(mem.used, mem.total) : "—";
    $("gpuSideClock").textContent = g?.clocks?.graphics ? fmtMHz(g.clocks.graphics) : "—";
    $("gpuSideFan").textContent = g ? fanText(g) : "—";
    $("gpuSidePstate").textContent = g && g.pstate >= 0 ? `P${g.pstate}` : "—";
  }

  function clockScale(g) {
    const cur = Number(g.clocks?.graphics) || 0;
    const cap = Number(g.max_clocks?.graphics) || 0;
    const peak = Math.max(peakClock.get(g.id) || 0, cur);
    peakClock.set(g.id, peak);
    return { max: cap || Math.max(peak * 1.2, 1), cap, peak };
  }

  function update(res) {
    last = res;
    for (const gpu of gpusOf(res)) remember(gpu);
    paintSide(resolveGpu(gpusOf(res)));
    if (visible) render(res);
  }

  function render(res) {
    const gpus = gpusOf(res);
    const g = resolveGpu(gpus);
    renderSwitch(gpus);
    const hint = $("gpuHint");
    if (!g) {
      const text = emptyHint(res);
      hint.hidden = false;
      hint.textContent = text;
      $("gpuGauges").hidden = true;
      $("gpuChartMem").textContent = "VRAM";
      $("gpuName").textContent = "Carte graphique";
      $("gpuMeta").textContent = text;
      specsKey = "";
      $("gpuThrottle").innerHTML = "";
      $("gpuThrottleNote").textContent = "";
      D.specList($("gpuSpecs"), []);
    } else {
      const quiet = res.admin === false && !cardHasMetrics(g) ? STANDARD_NOTE : "";
      hint.hidden = !quiet;
      hint.textContent = quiet;
      $("gpuGauges").hidden = false;
      setSpecs(g);
      ensureKpis();
      showGauge($("gpuGauge"), (g.usage ?? 0) / 100, g.usage == null ? "—" : Math.round(g.usage), "%", g.pstate >= 0 ? `état P${g.pstate}` : "", g.usage == null);
      const slow = g.thresholds?.slowdown || 95;
      const tempGauge = $("gpuTempGauge");
      showGauge(
        tempGauge,
        (g.temp ?? 0) / slow,
        g.temp == null ? "—" : Math.round(g.temp),
        "°C",
        g.hotspot != null ? `hotspot ${fmtTemp(g.hotspot)}` : `seuil ${slow} °C`,
        g.temp == null,
      );
      if (g.temp != null) tempGauge.style.setProperty("--lvl", heatAt(g.temp, slow));
      const mem = memoryOf(g);
      $("gpuVramCap").textContent = mem?.shared ? "Mémoire partagée" : "VRAM";
      $("gpuChartMem").textContent = mem?.shared ? "Mémoire" : "VRAM";
      const memMissing = !mem || mem.used == null;
      const memFrac = mem && mem.total ? (mem.used || 0) / mem.total : 0;
      showGauge(
        $("gpuVramGauge"),
        memFrac,
        memMissing ? "—" : Math.round(memFrac * 100),
        "%",
        mem ? vramPair(mem.used, mem.total) : "",
        memMissing,
      );
      const fourth = $("gpuClockGauge");
      if (g.power_w != null) {
        const limit = g.power_limit_w || 0;
        const peak = Math.max(peakPower.get(g.id) || 0, g.power_w);
        peakPower.set(g.id, peak);
        const scale = limit || Math.max(peak * 1.25, g.integrated ? 25 : 75);
        $("gpuFourthCap").textContent = "Puissance";
        showGauge(fourth, g.power_w / scale, Math.round(g.power_w), "W", limit ? `limite ${fmtW(limit)}` : peak ? `pic ${fmtW(peak)}` : "", false);
      } else if (g.clocks?.graphics) {
        const scale = clockScale(g);
        $("gpuFourthCap").textContent = "Fréquence";
        showGauge(
          fourth,
          g.clocks.graphics / scale.max,
          (g.clocks.graphics / 1000).toFixed(2).replace(".", ","),
          "GHz",
          scale.cap ? `max ${fmtMHz(scale.cap)}` : `pic ${fmtMHz(scale.peak)}`,
          false,
        );
      } else {
        $("gpuFourthCap").textContent = "Fréquence";
        showGauge(fourth, 0, "—", "", "", true);
      }
      const hist = history(g.id);
      D.drawChart($("gpuChart"), [
        { data: hist.usage, color: cssVar("--gpu-c") },
        { data: hist.vram, color: cssVar("--gpu-k") },
        { data: hist.temp, color: cssVar("--temp-c") },
      ], { history: HISTORY });
      paintKpi("memclk", g.clocks?.memory ? fmtMHz(g.clocks.memory) : "—");
      paintKpi("memctrl", g.mem_ctrl != null ? fmtPct(g.mem_ctrl) : "—");
      paintKpi("fan", fanText(g));
      paintKpi("volt", fmtVolt(g.voltage));
      paintKpi("rx", g.pcie_rx != null ? fmtRate(g.pcie_rx) : "—");
      paintKpi("tx", g.pcie_tx != null ? fmtRate(g.pcie_tx) : "—");
      paintKpi("enc", g.encoder != null ? fmtPct(g.encoder) : "—");
      paintKpi("dec", g.decoder != null ? fmtPct(g.decoder) : "—");
      paintKpi("memtemp", fmtTemp(g.mem_junction));
      paintKpi("energy", fmtWh(g.energy_wh));
      renderThrottle(g.throttle || []);
    }
    const engines = g?.engines ?? res.gpu?.engines;
    const procs = g?.procs ?? res.gpu?.procs;
    if (engines) renderEngines(engines);
    if (procs) renderProcs(procs);
    const sharedNote = $("gpuSharedNote");
    if (sharedNote) sharedNote.hidden = !g?.activity_shared;
    paintSide(g);
  }

  $("gpuSwitch").addEventListener("click", (ev) => {
    const btn = ev.target.closest(".gpu-tab");
    if (!btn?.dataset.id) return;
    selectedId = btn.dataset.id;
    try {
      localStorage.setItem(PREF, selectedId);
    } catch (err) {
      /* ignore */
    }
    if (last) render(last);
  });

  function setVisible(on) {
    visible = on;
    if (on && last) render(last);
  }

  window.addEventListener("resize", () => visible && last && render(last));
  D.gpu = { update, setVisible };
})();
