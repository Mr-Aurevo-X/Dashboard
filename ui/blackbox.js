/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* BlackBox card: read-only status of the flight recorder (etat.json) and a button to open it. */
(function () {
  "use strict";

  const D = window.Dash;
  const POLL_MS = 15000;
  const TEMP_ORDER = ["cpu", "gpu", "disque", "acpi"];
  let last = null;

  function ago(ms) {
    const min = Math.max(1, Math.round(ms / 60000));
    if (min < 60) return D.t("agoMin", { n: min });
    const h = Math.round(min / 60);
    if (h < 48) return D.t("agoHour", { n: h });
    return D.t("agoDay", { n: Math.round(h / 24) });
  }

  function render() {
    const card = D.$("bbCard");
    if (!card || !last) return;
    card.hidden = false;
    const now = Date.now();
    const rec = last.recorder;
    card.dataset.state = rec;
    let state;
    if (rec === "recording") state = D.t("bbRecording");
    else if (rec === "silent") state = D.t("bbSilent", { ago: ago(now - (last.lastSample || now)) });
    else if (rec === "stopped") state = D.t("bbStopped");
    else state = D.t("bbAbsent");
    D.$("bbState").textContent = state;

    const inc = last.lastIncident;
    const incident = D.$("bbIncident");
    incident.hidden = rec === "absent";
    incident.textContent = inc
      ? `${D.t("bbLastIncident", { title: D.t(`bbKind_${inc.kind}`), ago: ago(now - inc.t) })} · ${D.t("bbReports", { n: last.reports })}`
      : D.t("bbNoIncident");

    const temps = D.$("bbTemps");
    const parts = [];
    for (const kind of TEMP_ORDER) {
      const values = (last.temps || []).filter((x) => x.kind === kind).map((x) => x.c);
      if (values.length) parts.push(`${D.t(`bbTemp_${kind}`)} ${Math.round(Math.max(...values))} °C`);
    }
    temps.hidden = rec !== "recording" || parts.length === 0;
    temps.textContent = parts.join(" · ");

    const btn = D.$("bbOpen");
    btn.disabled = !last.installed;
    btn.title = last.installed ? "" : D.t("bbNotFound");
  }

  async function tick() {
    const a = D.api();
    if (document.hidden || !a || !a.blackbox_status) return;
    try {
      const res = await a.blackbox_status();
      if (res && res.ok) {
        last = res;
        render();
      }
    } catch (_) {
      /* bridge busy — next tick */
    }
  }

  async function open() {
    const a = D.api();
    if (!a || !a.open_blackbox) return;
    const res = await a.open_blackbox();
    if (!res || !res.ok) D.toast((res && res.error) || D.t("bbNotFound"), "remove");
  }

  function boot() {
    D.$("bbOpen")?.addEventListener("click", open);
    document.addEventListener("dash:lang", render);
    document.addEventListener("visibilitychange", () => !document.hidden && tick());
    tick();
    setInterval(tick, POLL_MS);
  }

  D.blackbox = { boot };
})();
