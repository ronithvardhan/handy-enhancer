"""
dictionary.py — Personal Vocabulary, Entity Corrections, Voice Snippets & Handy ASR Sync.
Closes the personalization gap with Wispr Flow's Personal Dictionary & Snippets.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import threading
from typing import Any

from config import BASE_DIR, logger

DICTIONARY_FILE = os.path.join(BASE_DIR, "dictionary.json")
HANDY_SETTINGS_PATH = os.path.join(
    os.environ.get("APPDATA", ""), "com.pais.handy", "settings_store.json"
)

DEFAULT_DICTIONARY: dict[str, Any] = {
    # Misheard spoken variants -> exact canonical spelling
    "replacements": {
        "anti-gravity": "Antigravity",
        "anti gravity": "Antigravity",
        "antigravity": "Antigravity",
        "e cell": "E-Cell",
        "ecell": "E-Cell",
        "u c e o u": "UCEOU",
        "uceou": "UCEOU",
        "ou mun": "OUMUN",
        "oumum": "OUMUN",
        "osmania university": "Osmania University",
        "ronit": "Ronith",
        "ronith vardhan": "Ronith Vardhan",
        "gati sense": "GatiSense",
        "gatisense": "GatiSense",
        "docu mind": "DocuMind",
        "documind": "DocuMind",
        "loot box": "LOOT BOX",
        "omninode": "OMNINODE",
        "omni node": "OMNINODE",
        "handy enhancer": "Handy Enhancer",
        "wispr flow": "Wispr Flow",
        "whisper flow": "Wispr Flow",
        "ollama": "Ollama",
        "web authn": "WebAuthn",
        "webauthn": "WebAuthn",
        "m c p": "MCP",
        "fast api": "FastAPI",
        "supabase": "Supabase",
        "firebase": "Firebase",
        "vercel": "Vercel",
    },
    # Voice trigger phrase -> expanded snippet text
    "snippets": {
        "insert my github": "https://github.com/ronithvardhan",
        "my github link": "https://github.com/ronithvardhan",
        "insert handy repo": "https://github.com/ronithvardhan/handy-enhancer",
    },
    # Canonical terms hinted to LLM & synced to Handy ASR custom_words
    "canonical_terms": [
        "Antigravity",
        "Ronith Vardhan",
        "Osmania University",
        "E-Cell",
        "UCEOU",
        "OUMUN",
        "GatiSense",
        "DocuMind",
        "OMNINODE",
        "Ollama",
        "WebAuthn",
        "MCP",
    ],
}


class DictionaryManager:
    """Thread-safe personal dictionary & voice snippet engine."""

    def __init__(self, path: str = DICTIONARY_FILE):
        self._path = path
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}
        self._compiled_patterns: list[tuple[re.Pattern, str]] = []
        self.reload()

    def reload(self) -> dict[str, Any]:
        with self._lock:
            merged = json.loads(json.dumps(DEFAULT_DICTIONARY))
            if os.path.exists(self._path):
                try:
                    with open(self._path, "r", encoding="utf-8") as f:
                        disk = json.load(f)
                    if isinstance(disk, dict):
                        for key in ("replacements", "snippets"):
                            if isinstance(disk.get(key), dict):
                                merged[key] = disk[key]
                        if isinstance(disk.get("canonical_terms"), list):
                            merged["canonical_terms"] = disk["canonical_terms"]
                except Exception as exc:
                    logger.warning("Failed to load dictionary.json: %s", exc)
            self._data = merged
            self._compile()
            if not os.path.exists(self._path):
                self.save()
            return self.snapshot()

    def _compile(self) -> None:
        patterns: list[tuple[re.Pattern, str]] = []
        replacements: dict[str, str] = self._data.get("replacements", {})
        # Sort longest phrases first so multi-word entities match before substrings
        for spoken in sorted(replacements.keys(), key=len, reverse=True):
            target = replacements[spoken]
            if not spoken.strip():
                continue
            escaped = re.escape(spoken.strip())
            # Match flexible whitespace/hyphens between words on word boundaries
            escaped = escaped.replace(r"\ ", r"[\s\-]+")
            regex = re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)
            patterns.append((regex, target))
        self._compiled_patterns = patterns

    def save(self) -> None:
        with self._lock:
            tmp = self._path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, indent=2, ensure_ascii=False)
                os.replace(tmp, self._path)
            except Exception as exc:
                logger.error("Failed to save dictionary.json: %s", exc)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self._data))

    def update_all(
        self,
        replacements: dict[str, str],
        snippets: dict[str, str],
        canonical_terms: list[str] | None = None,
    ) -> None:
        with self._lock:
            self._data["replacements"] = {
                k.strip().lower(): v.strip()
                for k, v in replacements.items()
                if k.strip() and v.strip()
            }
            self._data["snippets"] = {
                k.strip().lower(): v.strip()
                for k, v in snippets.items()
                if k.strip() and v.strip()
            }
            if canonical_terms is not None:
                self._data["canonical_terms"] = [t.strip() for t in canonical_terms if t.strip()]
            else:
                # Auto-derive unique canonical terms from replacement targets
                seen = list(dict.fromkeys(self._data["replacements"].values()))
                self._data["canonical_terms"] = seen
            self._compile()
            self.save()

    def apply_pre_pass(self, text: str) -> tuple[str, bool]:
        """
        Applies voice snippets and exact vocabulary replacements in <1ms.
        Returns (processed_text, matched_exact_snippet).
        """
        if not text:
            return text, False

        with self._lock:
            cleaned_key = re.sub(r"[^\w\s]", "", text.strip().lower())
            cleaned_key = re.sub(r"\s+", " ", cleaned_key)
            snippets: dict[str, str] = self._data.get("snippets", {})

            # 1. Exact snippet trigger match (e.g. "insert my github")
            if cleaned_key in snippets:
                return snippets[cleaned_key], True

            # 2. Inline snippet expansion + entity replacements
            out = text
            for trigger, expansion in sorted(snippets.items(), key=lambda kv: len(kv[0]), reverse=True):
                if not trigger:
                    continue
                trig_re = re.compile(rf"(?<!\w){re.escape(trigger)}(?!\w)", re.IGNORECASE)
                out = trig_re.sub(lambda _m, rep=expansion: rep, out)

            for regex, target in self._compiled_patterns:
                out = regex.sub(lambda _m, rep=target: rep, out)

            return out, False

    def get_glossary_hint(self) -> str:
        """Compact 1-line glossary hint for the LLM system prompt."""
        with self._lock:
            terms = self._data.get("canonical_terms", [])
            if not terms:
                return ""
            return "Preferred vocabulary spellings: " + ", ".join(terms[:25]) + "."

    def sync_to_handy_asr(self, handy_settings_path: str = HANDY_SETTINGS_PATH) -> tuple[bool, str]:
        """
        Syncs canonical vocabulary terms into Handy v0.9.7's `custom_words` list
        so the local ASR engine recognizes custom names accurately.
        """
        if not os.path.exists(handy_settings_path):
            return False, f"Handy settings not found at {handy_settings_path}"

        try:
            with self._lock:
                terms = list(self._data.get("canonical_terms", []))
                for target in self._data.get("replacements", {}).values():
                    if target not in terms:
                        terms.append(target)

            with open(handy_settings_path, "r", encoding="utf-8") as f:
                store = json.load(f)

            settings_obj = store.setdefault("settings", {})
            existing = settings_obj.get("custom_words") or []
            merged_words = list(dict.fromkeys([*existing, *terms]))
            settings_obj["custom_words"] = merged_words

            shutil.copy2(handy_settings_path, handy_settings_path + ".bak")
            tmp = handy_settings_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(store, f, indent=2, ensure_ascii=False)
            os.replace(tmp, handy_settings_path)
            logger.info("Synced %d custom words to Handy settings_store.json", len(merged_words))
            return True, f"Synced {len(merged_words)} terms to Handy ASR (restart Handy to apply)."
        except Exception as exc:
            logger.error("Failed syncing custom words to Handy: %s", exc)
            return False, f"Sync error: {exc}"


dictionary = DictionaryManager()
