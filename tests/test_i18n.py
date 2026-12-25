# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""French and English carry exactly the same keys, and the page uses no unknown key."""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"
_KEY = re.compile(r"^\s+([A-Za-z_][A-Za-z0-9_]*)\s*:", re.M)


def _block(src: str, start: int) -> str:
    """Text between the brace at `start` and its matching brace (strings skipped)."""
    depth = 0
    quote = ""
    i = start
    while i < len(src):
        c = src[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start + 1 : i]
        i += 1
    raise AssertionError("unbalanced braces")


def _lang_keys(src: str, table: str) -> dict[str, set[str]]:
    at = src.index(f"const {table} = {{")
    body = _block(src, src.index("{", at))
    out: dict[str, set[str]] = {}
    for lang in ("fr", "en"):
        m = re.search(rf"^\s+{lang}:\s*\{{", body, re.M)
        assert m, f"{table}.{lang} missing"
        inner = _block(body, m.end() - 1)
        out[lang] = set(_KEY.findall(inner))
    return out


class I18nTests(unittest.TestCase):
    def test_dictionaries_have_the_same_keys(self) -> None:
        for path, table in (("i18n.js", "DICT"), ("support-crypto.js", "I18N"), ("support-crypto.js", "NOTE_LABELS")):
            keys = _lang_keys((UI / path).read_text(encoding="utf-8"), table)
            with self.subTest(file=path, table=table):
                self.assertTrue(keys["fr"])
                self.assertEqual(sorted(keys["fr"] - keys["en"]), [], "only in fr")
                self.assertEqual(sorted(keys["en"] - keys["fr"]), [], "only in en")

    def test_page_uses_only_known_keys(self) -> None:
        keys = _lang_keys((UI / "i18n.js").read_text(encoding="utf-8"), "DICT")["fr"]
        html = (UI / "index.html").read_text(encoding="utf-8")
        used = set(re.findall(r'data-i18n(?:-placeholder|-title|-aria)?="([^"]+)"', html))
        self.assertTrue(used)
        self.assertEqual(sorted(used - keys), [])

    def test_only_a_language_change_translates_the_whole_page(self) -> None:
        """applyDom() writes the waiting texts over live values. setLang() runs it before the tabs put their
        values back; any later call would leave "Reading counters…" on screen."""
        callers = [p.name for p in sorted(UI.glob("*.js"))
                   if p.name != "i18n.js" and "applyDom(" in p.read_text(encoding="utf-8")]
        self.assertEqual(callers, [])

    def test_the_fan_speed_unit_comes_from_the_dictionary(self) -> None:
        """"tr/min" written in a tab stays French when the app is in English."""
        writers = [p.name for p in sorted(UI.glob("*.js"))
                   if p.name != "i18n.js" and "tr/min" in p.read_text(encoding="utf-8")]
        self.assertEqual(writers, [])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_diagnostic_counts_agree_in_number(self) -> None:
        script = (
            "global.window = {};"
            "global.document = {documentElement: {}, querySelectorAll: () => [], dispatchEvent() {}};"
            "require(process.argv[1]);"
            "const i = window.DashI18n, out = {};"
            "for (const l of ['fr', 'en']) { i.setLang(l);"
            " out[l] = [0, 1, 2].map((n) => i.t('diagDone', {sensors: n, gpus: n, fans: n})); }"
            "console.log(JSON.stringify(out));"
        )
        run = subprocess.run(["node", "-e", script, str(UI / "i18n.js")],
                             capture_output=True, encoding="utf-8", check=True)
        out = json.loads(run.stdout)
        self.assertEqual(out["en"], [
            "Diagnostic saved: 0 sensors, 0 GPUs, 0 fans. Send this file.",
            "Diagnostic saved: 1 sensor, 1 GPU, 1 fan. Send this file.",
            "Diagnostic saved: 2 sensors, 2 GPUs, 2 fans. Send this file.",
        ])
        self.assertEqual(out["fr"][2], "Diagnostic enregistré : 2 capteurs, 2 GPU, 2 ventilateurs. Envoie ce fichier.")

    def test_texts_added_for_the_gpl_release_exist_in_both_languages(self) -> None:
        keys = _lang_keys((UI / "i18n.js").read_text(encoding="utf-8"), "DICT")
        for key in ("aboutLicense", "aboutGeo", "aboutRepo", "aboutRepoAria", "cxCredit"):
            for lang in ("fr", "en"):
                with self.subTest(key=key, lang=lang):
                    self.assertIn(key, keys[lang])

    def test_french_texts_of_the_host_have_an_english_version(self) -> None:
        """The host answers in French; the page translates what it shows (HOST_EN, HOST_EN_RULES, ids)."""
        ui = (UI / "i18n.js").read_text(encoding="utf-8")
        french = re.compile(r"[éèàêçôùÉ]|\b(attendu|invalide|introuvable|absente?|requise?|indisponibles?|trop)\b", re.I)
        # Not shown as they are: about_info has i18n keys, gpu and lhm labels go by id (tested below).
        skipped = {"about_info.py": None, "gpu.py": None, "blackbox.py": {"absent"}, "connmon.py": {"(fermée)"}}
        labels = {"Décodage vidéo", "Encodage vidéo", "Traitement vidéo"}
        for path in sorted((UI.parent / "host").glob("*.py")):
            if skipped.get(path.name, ()) is None:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)) or id(node) in docs:
                    continue
                text = node.value.strip()
                if not french.search(text) or text in labels or text in skipped.get(path.name, ()):
                    continue
                with self.subTest(file=path.name, text=text):
                    known = f'"{text}": "' in ui or re.sub(r"([().])", r"\\\1", text) in ui
                    self.assertTrue(known, "add it to HOST_EN in ui/i18n.js")

    def test_every_gpu_label_has_a_name_in_both_languages(self) -> None:
        keys = _lang_keys((UI / "i18n.js").read_text(encoding="utf-8"), "DICT")
        gpu = (UI.parent / "host" / "gpu.py").read_text(encoding="utf-8")
        ids = [f"thr_{i}" for i in re.findall(r'^    \(0x[0-9a-f]+, "(\w+)", ', gpu, re.M)]
        engines = re.search(r"_ENGINE_LABELS = \{(.*?)\}", gpu, re.S)
        assert engines
        ids += [f"eng_{i}" for i in re.findall(r'"(\w+)": ', engines.group(1))]
        self.assertEqual(len(ids), 16)
        for lang in ("fr", "en"):
            self.assertEqual(sorted(set(ids) - keys[lang]), [], lang)

    def test_legal_texts_exist_in_both_languages(self) -> None:
        names = {p.name for p in (UI / "legal").glob("*.md")}
        for doc in ("terms", "privacy", "mentions", "notices"):
            for lang in ("fr", "en"):
                with self.subTest(doc=doc, lang=lang):
                    self.assertIn(f"{doc}.{lang}.md", names)


if __name__ == "__main__":
    unittest.main()
