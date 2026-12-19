"""
local_proxy.py — Embedded Local OpenAI-Compatible Proxy Server (127.0.0.1:11435/v1)
& 1-Click Handy v0.9.7 Zero-Click Post-Processor Bridge.

Turns Handy + Handy Enhancer into a 1-step Wispr Flow pipeline:
  Speak in Handy -> Handy calls POST http://127.0.0.1:11435/v1/chat/completions
  -> Handy Enhancer profiles active window, applies dictionary + memory + LLM
  -> Handy pastes polished text ONCE cleanly (zero Ctrl+A / Ctrl+C!).
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import shutil
import subprocess
import threading
import time
from typing import Any, Callable
import psutil

from app_context import AppContext, capture_active_context
from config import logger, settings
from dashboard import DASHBOARD_HTML
from dictionary import HANDY_SETTINGS_PATH, dictionary
from ollama_client import enhance_text_pipeline
from prompt_history import clear_history, load_history

PROXY_MODEL_ID = "handy-enhancer-v2"
HANDY_PROMPT_ID = "handy_enhancer_v2_bridge"

_enabled_checker: Callable[[], bool] = lambda: True
_toggle_handler: Callable[[bool | None], bool] | None = None
_hud_notifier: Callable[[str, str, int], None] | None = None
_server_instance: ThreadingHTTPServer | None = None


def set_proxy_callbacks(
    is_enabled_fn: Callable[[], bool],
    hud_notify_fn: Callable[[str, str, int], None] | None = None,
    toggle_enabled_fn: Callable[[bool | None], bool] | None = None,
) -> None:
    global _enabled_checker, _hud_notifier, _toggle_handler
    _enabled_checker = is_enabled_fn
    _hud_notifier = hud_notify_fn
    _toggle_handler = toggle_enabled_fn


def _extract_transcript_from_messages(messages: list[dict[str, Any]]) -> str:
    """
    Extracts raw voice transcript whether Handy used our `${output}` bridge prompt
    or Handy's built-in 'Improve Transcriptions' prompt ending in 'Transcript:\\n${output}'.
    """
    if not messages:
        return ""
    user_content = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            user_content = content if isinstance(content, str) else str(content)
            break
    if not user_content:
        user_content = str(messages[-1].get("content", ""))

    marker = "Transcript:\n"
    if marker in user_content:
        return user_content.split(marker, 1)[1].strip()
    return user_content.strip()


class _OpenAIProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Silence noisy stderr HTTP logs under pythonw.exe
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: str) -> None:
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0].rstrip("/")
        if path in ("", "/dashboard"):
            self._send_html(200, DASHBOARD_HTML)
            return

        if path == "/health":
            self._send_json(200, {"status": "ok", "enabled": _enabled_checker(), "model": PROXY_MODEL_ID})
            return

        if path == "/api/history":
            items = load_history()
            self._send_json(
                200,
                {
                    "items": items,
                    "count": len(items),
                    "enabled": _enabled_checker(),
                    "model": str(settings.get("ollama_model", "qwen2.5:3b")),
                    "retention_hours": float(settings.get("history_retention_hours", 24)),
                },
            )
            return

        if path in ("/v1/models", "/models"):
            self._send_json(
                200,
                {
                    "object": "list",
                    "data": [
                        {
                            "id": PROXY_MODEL_ID,
                            "object": "model",
                            "created": 1729252000,
                            "owned_by": "handy-enhancer-local",
                        }
                    ],
                },
            )
            return

        self._send_json(404, {"error": {"message": f"Not found: {path}"}})

    def do_DELETE(self) -> None:
        path = self.path.split("?", 1)[0].rstrip("/")
        if path == "/api/history":
            clear_history()
            self._send_json(200, {"status": "cleared"})
            return
        self._send_json(404, {"error": {"message": f"Not found: {path}"}})

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0].rstrip("/")
        if path == "/api/toggle":
            new_state = _toggle_handler(None) if _toggle_handler else _enabled_checker()
            self._send_json(200, {"enabled": bool(new_state)})
            return

        if path == "/api/enhance":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                req = json.loads(raw_body.decode("utf-8"))
            except Exception as exc:
                self._send_json(400, {"error": {"message": f"Invalid JSON: {exc}"}})
                return

            raw_text = str(req.get("text", "")).strip()
            req_mode = str(req.get("mode", "auto")).strip()
            override = req_mode if req_mode in ("clean_dictation", "prompt_architect", "structured_notes") else None
            ctx = AppContext(0, "dashboard", "Web Dashboard", "general", "Web Dashboard", override or "prompt_architect", False)
            res = enhance_text_pipeline(raw_text, ctx=ctx, source="dashboard", override_mode=override)
            self._send_json(200, res)
            return

        if path not in ("/v1/chat/completions", "/chat/completions"):
            self._send_json(404, {"error": {"message": f"Unsupported endpoint: {path}"}})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            req = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            self._send_json(400, {"error": {"message": f"Invalid JSON: {exc}"}})
            return

        messages = req.get("messages") or []
        raw_transcript = _extract_transcript_from_messages(messages)
        wants_stream = bool(req.get("stream", False))

        # Fail-safe passthrough when enhancer is toggled off in tray or transcript is empty
        if not _enabled_checker() or not raw_transcript:
            final_text = raw_transcript
        else:
            ctx = capture_active_context()
            if _hud_notifier:
                _hud_notifier(f"🎙️ Enhancing · {ctx.app_name}...", "enhancing", 8000)

            result = enhance_text_pipeline(raw_transcript, ctx=ctx, source="handy_zero_click")
            final_text = result["text"] or raw_transcript
            ms = result["latency_ms"]
            badge = "⚡" if result.get("fast_path") else "✨"
            if _hud_notifier:
                _hud_notifier(f"{badge} {ctx.app_name} · {ms} ms", "success", 1600)

        now = int(time.time())
        if wants_stream:
            chunk = {
                "id": f"chatcmpl-{now}",
                "object": "chat.completion.chunk",
                "created": now,
                "model": PROXY_MODEL_ID,
                "choices": [
                    {"index": 0, "delta": {"role": "assistant", "content": final_text}, "finish_reason": "stop"}
                ],
            }
            sse = f"data: {json.dumps(chunk, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(sse)))
            self.end_headers()
            self.wfile.write(sse)
            return

        resp_payload = {
            "id": f"chatcmpl-{now}",
            "object": "chat.completion",
            "created": now,
            "model": PROXY_MODEL_ID,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": final_text},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }
        self._send_json(200, resp_payload)


def start_local_proxy() -> ThreadingHTTPServer | None:
    """Starts the localhost-only OpenAI proxy server in a daemon thread."""
    global _server_instance
    if _server_instance is not None:
        return _server_instance

    host = str(settings.get("proxy_host", "127.0.0.1"))
    port = int(settings.get("proxy_port", 11435))
    try:
        server = ThreadingHTTPServer((host, port), _OpenAIProxyHandler)
        server.daemon_threads = True
        _server_instance = server
        t = threading.Thread(target=server.serve_forever, name="HandyOpenAIProxy", daemon=True)
        t.start()
        logger.info("Local OpenAI Zero-Click Proxy listening on http://%s:%d/v1", host, port)
        return server
    except Exception as exc:
        logger.error("Failed to bind local proxy on %s:%d: %s", host, port, exc)
        return None


def stop_local_proxy() -> None:
    global _server_instance
    if _server_instance is not None:
        try:
            _server_instance.shutdown()
            _server_instance.server_close()
        except Exception:
            pass
        _server_instance = None


# ──────────────────────────────────────────────
#  Handy v0.9.7 Zero-Click Bridge Auto-Configurer
# ──────────────────────────────────────────────
def _find_handy_exe() -> str | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidate = os.path.join(local_app, "Handy", "handy.exe")
    if os.path.exists(candidate):
        return candidate
    for proc in psutil.process_iter(["name", "exe"]):
        try:
            if (proc.info.get("name") or "").lower() == "handy.exe" and proc.info.get("exe"):
                return proc.info["exe"]
        except Exception:
            continue
    return None


def get_handy_bridge_status(handy_settings_path: str = HANDY_SETTINGS_PATH) -> tuple[bool, str]:
    """Checks whether Handy v0.9.7 is currently routed through Handy Enhancer's Zero-Click proxy."""
    if not os.path.exists(handy_settings_path):
        return False, "Handy not detected"
    try:
        with open(handy_settings_path, "r", encoding="utf-8") as f:
            s = json.load(f).get("settings", {})
        enabled = bool(s.get("post_process_enabled"))
        provider_id = s.get("post_process_provider_id")
        port = int(settings.get("proxy_port", 11435))
        expected_url = f"http://127.0.0.1:{port}/v1"
        custom_url = ""
        for p in s.get("post_process_providers", []):
            if p.get("id") == "custom":
                custom_url = p.get("base_url", "")
                break
        if enabled and provider_id == "custom" and str(port) in custom_url:
            return True, f"Connected ({expected_url})"
        return False, "Disconnected (Manual Hotkey Only)"
    except Exception as exc:
        return False, f"Status error: {exc}"


def configure_handy_bridge(
    enable: bool = True,
    restart_handy: bool = True,
    handy_settings_path: str = HANDY_SETTINGS_PATH,
) -> tuple[bool, str]:
    """
    Safely wires (or unwires) Handy v0.9.7's Custom Post-Processing provider
    to Handy Enhancer's local proxy (http://127.0.0.1:11435/v1).
    Stops Handy briefly before editing settings_store.json so Tauri's in-memory store
    does not overwrite changes, then relaunches Handy silently.
    """
    if not os.path.exists(handy_settings_path):
        return False, f"Handy settings not found at {handy_settings_path}"

    handy_exe = _find_handy_exe()
    was_running = False

    try:
        if restart_handy:
            for proc in psutil.process_iter(["name"]):
                try:
                    if (proc.info.get("name") or "").lower() == "handy.exe":
                        was_running = True
                        proc.terminate()
                except Exception:
                    pass
            if was_running:
                time.sleep(0.8)

        with open(handy_settings_path, "r", encoding="utf-8") as f:
            store = json.load(f)

        shutil.copy2(handy_settings_path, handy_settings_path + ".bak")
        s = store.setdefault("settings", {})
        port = int(settings.get("proxy_port", 11435))
        proxy_url = f"http://127.0.0.1:{port}/v1"

        if enable:
            # 1. Point custom provider to our local proxy
            providers = s.setdefault("post_process_providers", [])
            found_custom = False
            for p in providers:
                if p.get("id") == "custom":
                    p["base_url"] = proxy_url
                    found_custom = True
                    break
            if not found_custom:
                providers.append(
                    {
                        "allow_base_url_edit": True,
                        "base_url": proxy_url,
                        "id": "custom",
                        "label": "Custom",
                        "models_endpoint": "/models",
                        "supports_structured_output": False,
                    }
                )

            s["post_process_enabled"] = True
            s["post_process_provider_id"] = "custom"
            s.setdefault("post_process_models", {})["custom"] = PROXY_MODEL_ID
            s.setdefault("post_process_api_keys", {})["custom"] = "local-no-key-needed"

            # 2. Ensure raw passthrough prompt `${output}` is selected so Handy Enhancer receives clean raw speech
            prompts = s.setdefault("post_process_prompts", [])
            if not any(pr.get("id") == HANDY_PROMPT_ID for pr in prompts):
                prompts.append(
                    {
                        "id": HANDY_PROMPT_ID,
                        "name": "Handy Enhancer v2 (Context-Aware)",
                        "prompt": "${output}",
                    }
                )
            s["post_process_selected_prompt_id"] = HANDY_PROMPT_ID

            # 3. Separate Handy shortcuts cleanly:
            #    - Handy ONLY (raw speech): Left Ctrl + Left Shift (`ctrl_left+shift_left`)
            #    - Handy + Enhancer (AI):   Left Ctrl + Left Alt + Left Shift (`ctrl_left+alt_left+shift_left`)
            bindings = s.setdefault("bindings", {})
            t_raw = bindings.get("transcribe")
            t_pp = bindings.get("transcribe_with_post_process")
            if isinstance(t_raw, dict) and isinstance(t_pp, dict):
                t_raw["current_binding"] = "ctrl_left+shift_left"
                t_pp["current_binding"] = "ctrl_left+alt_left+shift_left"

            # 4. Also sync dictionary custom_words into Handy's ASR vocabulary
            snap = dictionary.snapshot()
            existing_words = s.get("custom_words") or []
            canonical = snap.get("canonical_terms") or []
            s["custom_words"] = list(dict.fromkeys([*existing_words, *canonical]))
        else:
            s["post_process_enabled"] = False
            bindings = s.get("bindings", {})
            t_raw = bindings.get("transcribe")
            t_pp = bindings.get("transcribe_with_post_process")
            if isinstance(t_raw, dict) and isinstance(t_pp, dict):
                t_raw["current_binding"] = "ctrl_left+shift_left"
                t_pp["current_binding"] = "ctrl+shift+space"

        tmp = handy_settings_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2, ensure_ascii=False)
        os.replace(tmp, handy_settings_path)

        if restart_handy and was_running and handy_exe and os.path.exists(handy_exe):
            # Spawn via WMI Win32_Process.Create so Handy is 100% detached from any parent Job Object
            escaped_exe = handy_exe.replace("'", "''")
            subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    f"([wmiclass]'Win32_Process').Create('\"{escaped_exe}\"') | Out-Null",
                ],
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                timeout=8,
            )

        action_str = "enabled" if enable else "disabled"
        logger.info("Handy Zero-Click Bridge %s (%s)", action_str, proxy_url)
        return True, f"Zero-Click Handy Bridge {action_str} ({proxy_url})."
    except Exception as exc:
        logger.error("Failed configuring Handy bridge: %s", exc)
        return False, f"Failed configuring Handy bridge: {exc}"
