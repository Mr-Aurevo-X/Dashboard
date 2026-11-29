/**
 * Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */
/* Tabs, update notice, About. */
(function () {
  "use strict";

  const { $, api } = window.Dash;
  const PREF_TAB = "dashboard.tab";
  const TABS = ["cpu", "gpu", "memory", "fans", "storage", "battery", "network", "connections"];
  const LEGAL_LABELS = {
    fr: { terms: "CGU", privacy: "Confidentialité", mentions: "Mentions", notices: "Notices" },
    en: { terms: "Terms", privacy: "Privacy", mentions: "Notice", notices: "Licenses" },
  };
  let legalLang = "fr";
  let openDoc = "";

  function showTab(tab) {
    let key = TABS.includes(tab) ? tab : "storage";
    if (document.querySelector(`.mode-tab[data-tab="${key}"]`)?.hidden) key = "storage";
    document.querySelectorAll(".mode-tab").forEach((b) => {
      const on = b.dataset.tab === key;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
    document.querySelectorAll("[data-tab-panel]").forEach((p) => {
      p.hidden = p.dataset.tabPanel !== key;
    });
    localStorage.setItem(PREF_TAB, key);
    window.Dash.network.setVisible(key === "network");
    window.Dash.connections.setVisible(key === "connections");
    window.Dash.system.setTab(key);
  }

  function hideBanner() {
    const bar = $("releaseBanner");
    if (!bar) return;
    bar.hidden = true;
    bar.replaceChildren();
  }

  function showBanner(info) {
    const bar = $("releaseBanner");
    if (!bar || !info || !info.updateAvailable) return;
    const remote = String(info.remote || "");
    try {
      if (sessionStorage.getItem("dashboardReleaseDismissed") === remote) return;
    } catch (_) {}
    bar.replaceChildren();
    const text = document.createElement("div");
    text.className = "release-banner-text";
    const title = document.createElement("strong");
    title.textContent = "Nouvelle version";
    const detail = document.createElement("span");
    const local = String(info.local || "");
    detail.textContent = local
      ? `La version ${remote} est disponible (installée : ${local}).`
      : `La version ${remote} est disponible.`;
    text.append(title, detail);
    const actions = document.createElement("div");
    actions.className = "release-banner-actions";
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn small";
    open.textContent = "Voir la release";
    open.addEventListener("click", async () => {
      const bridge = api();
      try {
        if (bridge && bridge.open_release_page) await bridge.open_release_page(info.releaseUrl || "");
      } catch (_) {}
    });
    const close = document.createElement("button");
    close.type = "button";
    close.className = "release-dismiss";
    close.setAttribute("aria-label", "Fermer");
    close.textContent = "×";
    close.addEventListener("click", () => {
      try {
        sessionStorage.setItem("dashboardReleaseDismissed", remote);
      } catch (_) {}
      hideBanner();
    });
    actions.append(open, close);
    bar.append(text, actions);
    bar.hidden = false;
  }

  async function checkRelease(bridge) {
    if (!bridge || !bridge.check_latest_release) return;
    let info;
    try {
      info = await bridge.check_latest_release();
    } catch (_) {
      return;
    }
    if (!info || info.skipped || !info.ok || !info.updateAvailable) return;
    showBanner(info);
  }

  function setUpdateBoxes(on) {
    const side = $("chkGithubUpdates");
    const about = $("aboutChkUpdates");
    if (side) side.checked = on;
    if (about) about.checked = on;
  }

  async function setUpdatePref(on) {
    const bridge = api();
    setUpdateBoxes(on);
    try {
      if (bridge && bridge.set_update_check_pref) await bridge.set_update_check_pref(on);
    } catch (_) {
      setUpdateBoxes(!on);
      return;
    }
    if (!on) hideBanner();
  }

  function paintLegalLang() {
    const labels = LEGAL_LABELS[legalLang] || LEGAL_LABELS.fr;
    document.querySelectorAll("#legalLang [data-lang]").forEach((btn) => {
      const on = btn.dataset.lang === legalLang;
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", String(on));
    });
    document.querySelectorAll(".about-legal-links [data-doc]").forEach((btn) => {
      const key = btn.dataset.doc;
      if (labels[key]) btn.textContent = labels[key];
    });
  }

  async function showLegal(name) {
    const bridge = api();
    const body = $("aboutLegalBody");
    if (!body || !bridge || !bridge.get_legal_document) return;
    openDoc = name;
    document.querySelectorAll(".about-legal-links [data-doc]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.doc === name);
    });
    let res;
    try {
      res = await bridge.get_legal_document(name, legalLang);
    } catch (_) {
      res = null;
    }
    body.hidden = false;
    body.textContent = res && res.ok ? res.text : "Document indisponible.";
  }

  function renderPaths(paths) {
    const list = $("aboutPathsList");
    if (!list) return;
    list.replaceChildren();
    (paths || []).forEach((entry) => {
      const row = document.createElement("div");
      row.className = "about-path";
      const label = document.createElement("span");
      label.className = "about-path-label";
      label.textContent = entry.label || "";
      const path = document.createElement("code");
      path.textContent = entry.path || "";
      const hint = document.createElement("span");
      hint.className = "about-note";
      hint.textContent = entry.hint || "";
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "btn small";
      copy.textContent = "Copier";
      copy.addEventListener("click", async () => {
        const bridge = api();
        const hintEl = $("aboutPathCopyHint");
        try {
          const res = bridge && bridge.copy_about_path ? await bridge.copy_about_path(entry.id || "") : null;
          if (hintEl) {
            hintEl.hidden = !(res && res.ok);
            if (res && res.ok) hintEl.textContent = "Chemin copié.";
          }
        } catch (_) {}
      });
      row.append(label, path, hint, copy);
      list.append(row);
    });
  }

  async function fillAbout() {
    const bridge = api();
    if (!bridge) return;
    try {
      const pref = bridge.get_update_check_pref ? await bridge.get_update_check_pref() : null;
      if (pref) {
        setUpdateBoxes(pref.checkGithubUpdates !== false);
        if (pref.repoUrl) $("aboutRepoUrl").value = pref.repoUrl;
        legalLang = pref.language === "en" ? "en" : "fr";
      }
    } catch (_) {}
    try {
      const ver = bridge.get_version ? await bridge.get_version() : null;
      if (ver && ver.ok) {
        $("version").textContent = `v${ver.version}`;
        $("aboutVersion").textContent = `Version ${ver.version}`;
      }
    } catch (_) {}
    try {
      const paths = bridge.get_about_local_paths ? await bridge.get_about_local_paths() : null;
      if (paths && paths.ok) renderPaths(paths.paths);
    } catch (_) {}
    paintLegalLang();
    if (openDoc) await showLegal(openDoc);
  }

  function wireAbout() {
    const side = $("chkGithubUpdates");
    const aboutBox = $("aboutChkUpdates");
    side?.addEventListener("change", () => setUpdatePref(side.checked));
    aboutBox?.addEventListener("change", () => setUpdatePref(aboutBox.checked));
    $("btnAbout")?.addEventListener("click", async () => {
      await fillAbout();
      const dlg = $("aboutDialog");
      if (dlg && typeof dlg.showModal === "function") dlg.showModal();
    });
    $("btnCopyRepo")?.addEventListener("click", async () => {
      const bridge = api();
      const hint = $("aboutCopyHint");
      try {
        const res = bridge && bridge.copy_repo_url ? await bridge.copy_repo_url() : null;
        if (hint) hint.hidden = !(res && res.ok);
      } catch (_) {}
    });
    $("legalLang")?.addEventListener("click", async (ev) => {
      const btn = ev.target.closest("[data-lang]");
      if (!btn) return;
      const next = btn.dataset.lang === "en" ? "en" : "fr";
      if (next === legalLang) return;
      legalLang = next;
      paintLegalLang();
      const bridge = api();
      try {
        if (bridge && bridge.set_suite_language) await bridge.set_suite_language(next);
      } catch (_) {}
      if (openDoc) await showLegal(openDoc);
    });
    document.querySelector(".about-legal-links")?.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-doc]");
      if (!btn) return;
      showLegal(btn.dataset.doc || "");
    });
  }

  function boot() {
    document.querySelectorAll(".mode-tab").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
    window.Dash.system.boot();
    window.Dash.storage.boot();
    window.Dash.network.boot();
    window.Dash.connections.boot();
    showTab(localStorage.getItem(PREF_TAB));
    wireAbout();
    const bridge = api();
    if (bridge && bridge.get_version) {
      bridge.get_version().then((r) => r && r.ok && ($("version").textContent = `v${r.version}`));
    }
    if (bridge && bridge.get_update_check_pref) {
      bridge.get_update_check_pref().then((pref) => {
        if (pref) setUpdateBoxes(pref.checkGithubUpdates !== false);
      }).catch(() => {});
    }
    void checkRelease(bridge);
  }

  window.Dash.bootPrivacy();
  if (api()) boot();
  else window.addEventListener("pywebviewready", boot, { once: true });
})();
