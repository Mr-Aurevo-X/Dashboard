/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Shared 1 s poller for the CPU and RAM tabs (one process snapshot per tick keeps CPU % consistent). */
(function () {
  "use strict";

  const D = window.Dash;
  const POLL_MS = 1000;
  let inFlight = false;
  let procsWanted = false;

  async function loadInfo() {
    const a = D.api();
    if (!a || !a.system_info) return;
    const res = await a.system_info();
    if (res && res.ok) {
      D.cpu.setInfo(res);
      D.memory.setInfo(res);
    }
  }

  async function tick() {
    const a = D.api();
    if (inFlight || document.hidden || !a || !a.sys_stats) return;
    inFlight = true;
    try {
      const res = await a.sys_stats(procsWanted);
      if (res && res.ok) {
        D.cpu.update(res);
        D.memory.update(res);
      }
    } catch (_) {
      /* bridge busy — next tick */
    } finally {
      inFlight = false;
    }
  }

  function setTab(tab) {
    procsWanted = tab === "cpu" || tab === "memory";
    D.cpu.setVisible(tab === "cpu");
    D.memory.setVisible(tab === "memory");
    if (procsWanted) tick();
  }

  function boot() {
    loadInfo();
    tick();
    setInterval(tick, POLL_MS);
  }

  D.system = { boot, setTab };
})();
