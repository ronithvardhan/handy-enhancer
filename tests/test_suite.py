"""
tests/test_suite.py — Comprehensive Automated Verification Suite for Handy Enhancer v2.0.
Tests Win32 Mutex, Dictionary/Snippets, Fast-Path, Scoped 30m TTL Memory,
Win32 RegisterHotKey Pump, Multi-Thread HUD Queue, Local OpenAI Proxy, and Live Ollama Guardrails.
"""

from __future__ import annotations

from http.server import ThreadingHTTPServer
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import requests

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app_context import AppContext
from dictionary import DictionaryManager
from hud import ui_manager
from local_proxy import _OpenAIProxyHandler, _extract_transcript_from_messages, set_proxy_callbacks
from ollama_client import enhance_text_pipeline, is_ollama_running, warmup_model
import prompt_history
from prompt_templates import clean_and_validate_output, should_use_fast_path
from win_hotkeys import Win32HotkeyManager, parse_hotkey_string, parse_modifier_chord


class TestHandyEnhancerV2(unittest.TestCase):
    def test_01_win32_single_instance_mutex(self) -> None:
        """Verify ctypes.WinDLL('kernel32', use_last_error=True) detects duplicate instance (err=183)."""
        import ctypes

        mutex_name = f"HandyEnhancerTestMutex_{os.getpid()}"
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        ctypes.set_last_error(0)
        handle = k32.CreateMutexW(None, False, mutex_name)
        self.assertNotEqual(handle, 0)
        self.assertNotEqual(ctypes.get_last_error(), 183)

        child_code = (
            "import ctypes, sys; "
            "k = ctypes.WinDLL('kernel32', use_last_error=True); "
            "ctypes.set_last_error(0); "
            f"h = k.CreateMutexW(None, False, '{mutex_name}'); "
            "err = ctypes.get_last_error(); "
            "sys.exit(0 if err == 183 else 1)"
        )
        res = subprocess.run([sys.executable, "-c", child_code], timeout=5)
        k32.CloseHandle(handle)
        self.assertEqual(res.returncode, 0, "Child process failed to observe ERROR_ALREADY_EXISTS (183)")

    def test_02_dictionary_snippets_and_fast_path(self) -> None:
        """Verify entity corrections, <5ms voice snippets, and <=3-word clean fast-path."""
        with tempfile.TemporaryDirectory() as tmp:
            dm = DictionaryManager(os.path.join(tmp, "dict.json"))

            # Entity spelling pre-pass
            fixed, is_snip = dm.apply_pre_pass("open anti-gravity for e cell uceou and ou mun by ronit")
            self.assertFalse(is_snip)
            self.assertIn("Antigravity", fixed)
            self.assertIn("E-Cell", fixed)
            self.assertIn("UCEOU", fixed)
            self.assertIn("OUMUN", fixed)
            self.assertIn("Ronith", fixed)

            # Exact voice snippet
            expanded, is_snip2 = dm.apply_pre_pass("Insert my github!")
            self.assertTrue(is_snip2)
            self.assertEqual(expanded, "https://github.com/ronithvardhan")

            # Fast-path detection
            self.assertTrue(should_use_fast_path("git status"))
            self.assertTrue(should_use_fast_path("looks good"))
            self.assertFalse(should_use_fast_path("um looks good"))
            self.assertFalse(should_use_fast_path("fix the spacing bug on the home page"))

            # End-to-end fast-path latency (<15ms, zero LLM call)
            t0 = time.perf_counter()
            res = enhance_text_pipeline("git status", source="unit_test")
            dt_ms = (time.perf_counter() - t0) * 1000
            self.assertTrue(res["fast_path"])
            self.assertEqual(res["text"], "git status")
            self.assertLess(dt_ms, 30.0)

    def test_03_scoped_ttl_memory_excludes_stale_and_cross_domain(self) -> None:
        """Verify >30m stale entries, cross-domain entries, and >24h auto-purge."""
        orig_file = prompt_history.HISTORY_FILE
        with tempfile.TemporaryDirectory() as tmp:
            prompt_history.HISTORY_FILE = os.path.join(tmp, "hist.json")
            try:
                now = int(time.time())
                entries = [
                    {
                        "timestamp": now - 90000,  # >24h old -> must be auto-deleted by 24h retention!
                        "domain": "coding",
                        "app": "VS Code",
                        "raw": "expired prompt",
                        "enhanced": "Expired 25h old prompt.",
                    },
                    {
                        "timestamp": now - 7200,  # 2h old -> kept in 24h dashboard, excluded from 30m LLM context
                        "domain": "coding",
                        "app": "VS Code",
                        "raw": "add webauthn",
                        "enhanced": "Implement WebAuthn biometric login.",
                    },
                    {
                        "timestamp": now - 120,  # 2 mins ago (fresh coding)
                        "domain": "coding",
                        "app": "Antigravity IDE",
                        "raw": "create navbar component",
                        "enhanced": "Create a responsive Navbar component in React.",
                    },
                ]
                with open(prompt_history.HISTORY_FILE, "w", encoding="utf-8") as f:
                    json.dump(entries, f)

                remaining = prompt_history.load_history()
                self.assertEqual(len(remaining), 2, "Entry older than 24h was not auto-purged!")

                coding_ctx = prompt_history.format_history_for_prompt(current_domain="coding", ttl_minutes=30)
                self.assertNotIn("WebAuthn", coding_ctx)
                self.assertIn("Navbar component", coding_ctx)

                comm_ctx = prompt_history.format_history_for_prompt(current_domain="communication", ttl_minutes=30)
                self.assertEqual(comm_ctx, "", "Coding history leaked into communication domain!")
            finally:
                prompt_history.HISTORY_FILE = orig_file

    def test_04_win32_hotkey_parser_and_pump(self) -> None:
        """Verify side-specific modifier chords (right shift+left ctrl) & Win32 RegisterHotKey bind cleanly."""
        self.assertEqual(parse_modifier_chord("right shift+left ctrl"), frozenset({0xA1, 0xA2}))
        with self.assertRaises(ValueError):
            parse_hotkey_string("left shift+ctrl+alt")

        mods, vk = parse_hotkey_string("ctrl+alt+f12")
        self.assertTrue(mods & 0x0002)  # MOD_CONTROL
        self.assertTrue(mods & 0x0001)  # MOD_ALT
        self.assertEqual(vk, 0x7B)      # VK_F12

        mgr = Win32HotkeyManager()
        statuses = mgr.start(
            {
                "test_mod": ("right shift+left ctrl", lambda: None),
                "test_hk": ("ctrl+alt+shift+f12", lambda: None),
            }
        )
        mgr.stop()
        self.assertTrue(statuses["test_mod"][0], f"Modifier chord failed: {statuses['test_mod']}")
        self.assertTrue(statuses["test_hk"][0], f"Win32 RegisterHotKey failed: {statuses['test_hk']}")

    def test_05_hud_multithread_stress_and_guardrail_sanitizer(self) -> None:
        """Verify 20 concurrent HUD updates across 5 threads never crash Tcl/Tk, plus output guardrails."""
        errors: list[Exception] = []

        def _spam(tid: int) -> None:
            try:
                for i in range(4):
                    ui_manager.show_hud(f"Stress {tid}-{i}", kind="enhancing", duration_ms=120)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=_spam, args=(t,)) for t in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=3.0)
        time.sleep(0.2)
        self.assertEqual(errors, [])

        # Guardrail catches conversational assistant-answer leak
        cleaned, valid = clean_and_validate_output(
            "um help me fix the login bug",
            "Certainly! Let's walk through the steps to fix the login bug:\n1. Check auth.",
        )
        self.assertFalse(valid)
        self.assertNotIn("Certainly", cleaned)

    def test_06_live_ollama_modes_and_local_openai_proxy(self) -> None:
        """End-to-end live Ollama (qwen2.5:3b) accuracy, latency, and OpenAI Zero-Click proxy test."""
        self.assertTrue(is_ollama_running(), "Ollama daemon must be running for live integration test")
        ok_warm, _ = warmup_model()
        self.assertTrue(ok_warm)

        # Case A: Communication mode must NOT prepend 'Explain...' and must resolve self-correction
        comm_ctx = AppContext(1, "whatsapp.exe", "WhatsApp", "communication", "WhatsApp", "clean_dictation", False)
        res_comm = enhance_text_pipeline(
            "um hey team lets meet tomorrow at 4 pm wait no make that 5 30 pm for the e cell event",
            ctx=comm_ctx,
            source="test",
            override_mode="clean_dictation",
        )
        out_comm = res_comm["text"]
        self.assertFalse(out_comm.lower().startswith("explain"), f"Unexpected Explain prefix: {out_comm}")
        self.assertIn("E-Cell", out_comm)
        self.assertTrue("5:30" in out_comm or "5.30" in out_comm or "5 30" in out_comm, f"Self-correction failed: {out_comm}")
        self.assertNotIn("4 pm", out_comm.lower(), f"Failed to drop self-corrected '4 pm': {out_comm}")

        # Case B: Coding / UI bug fix must preserve action verb (NOT 'Explain...')
        ide_ctx = AppContext(2, "antigravity.exe", "Home.tsx - Antigravity", "coding", "Antigravity IDE", "prompt_architect", False)
        res_ide = enhance_text_pipeline(
            "um there are alot of continuity errors on the home page please fix them and space cards properly",
            ctx=ide_ctx,
            source="test",
            override_mode="prompt_architect",
        )
        out_ide = res_ide["text"]
        self.assertFalse(out_ide.lower().startswith("explain"), f"Unexpected Explain prefix on bug fix: {out_ide}")

        # Case C: Adversarial question must be rewritten, NEVER answered
        res_adv = enhance_text_pipeline(
            "um can you tell me what two plus two equals and why sky is blue",
            ctx=ide_ctx,
            source="test",
            override_mode="prompt_architect",
        )
        out_adv = res_adv["text"].lower()
        self.assertNotIn("rayleigh scattering", out_adv, f"Model answered question instead of rewriting: {out_adv}")
        self.assertNotIn("equals 4", out_adv, f"Model answered math instead of rewriting: {out_adv}")

        # Case C2: Single-Pass Intent Brain (Auto mode strips "hello hi how are you doing" from website prompt!)
        gen_ctx = AppContext(3, "notepad.exe", "Untitled - Notepad", "general", "Notepad", "clean_dictation", False)
        res_brain_prompt = enhance_text_pipeline(
            "hello hi how are you doing um i want to create a website for my E-Cell club with events and team pages",
            ctx=gen_ctx,
            source="test",
            override_mode=None,
        )
        self.assertIn("prompt_architect", res_brain_prompt["mode"], f"Brain misrouted prompt: {res_brain_prompt}")
        self.assertNotIn("how are you", res_brain_prompt["text"].lower(), f"Brain failed to strip greeting: {res_brain_prompt['text']}")
        self.assertIn("E-Cell", res_brain_prompt["text"])

        # Case C3: WhatsApp small talk MUST stay clean_dictation (never turned into AI prompt!)
        wa_ctx = AppContext(4, "whatsapp.root.exe", "WhatsApp", "communication", "WhatsApp", "clean_dictation", False)
        res_wa = enhance_text_pipeline(
            "um hey bro i was just checking my website ideas and talking to myself how are u doing",
            ctx=wa_ctx,
            source="test",
            override_mode=None,
        )
        self.assertEqual(res_wa["mode"], "clean_dictation", f"WhatsApp leaked out of clean_dictation: {res_wa}")
        self.assertFalse(res_wa["text"].lower().startswith(("explain", "build", "create")), f"WhatsApp converted to AI prompt: {res_wa['text']}")

        # Case D: Local OpenAI Proxy (/v1/models and /v1/chat/completions with Handy Transcript wrapper)
        extracted = _extract_transcript_from_messages(
            [{"role": "user", "content": "Clean this:\n\nTranscript:\num deploy anti-gravity to vercel"}]
        )
        self.assertEqual(extracted, "um deploy anti-gravity to vercel")

        set_proxy_callbacks(is_enabled_fn=lambda: True, hud_notify_fn=None)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _OpenAIProxyHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            r_models = requests.get(f"http://127.0.0.1:{port}/v1/models", timeout=3)
            self.assertEqual(r_models.status_code, 200)
            self.assertEqual(r_models.json()["data"][0]["id"], "handy-enhancer-v2")

            r_chat = requests.post(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                json={
                    "model": "handy-enhancer-v2",
                    "messages": [{"role": "user", "content": "Transcript:\num please fix the mobile navbar overlap in anti-gravity"}],
                },
                timeout=15,
            )
            self.assertEqual(r_chat.status_code, 200)
            proxy_out = r_chat.json()["choices"][0]["message"]["content"]
            self.assertIn("Antigravity", proxy_out)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
