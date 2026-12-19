"""
ollama_client.py — Sub-Second Persistent-Session LLM Client, VRAM Pre-Warmer & Unified Pipeline.
Fixes Bug #3 (300-token truncation), Bug #8 (HTTP handshake/pre-check lag), and Bug #9 (60s cold boot).
"""

from __future__ import annotations

import time
from typing import Any
import requests

from app_context import AppContext, capture_active_context
from config import logger, settings
from dictionary import dictionary
from prompt_history import record_prompt
from prompt_templates import (
    apply_fast_path_polish,
    build_messages,
    clean_and_validate_output,
    deterministic_fallback_cleanup,
    extract_brain_mode,
    should_use_fast_path,
)

# Persistent HTTP connection pool (eliminates per-call TCP handshake overhead)
_session = requests.Session()


def _ollama_url() -> str:
    return str(settings.get("ollama_base_url", "http://127.0.0.1:11434")).rstrip("/")


def is_ollama_running(timeout: float = 1.5) -> bool:
    """Fast health check used at boot / UI status check (never blocks hot path)."""
    try:
        r = _session.get(f"{_ollama_url()}/api/tags", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def list_local_models() -> list[str]:
    """Return list of installed Ollama model tags for Control Center dropdown."""
    try:
        r = _session.get(f"{_ollama_url()}/api/tags", timeout=2.0)
        r.raise_for_status()
        models = [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
        return models or [str(settings.get("ollama_model", "qwen2.5:3b"))]
    except Exception:
        return [str(settings.get("ollama_model", "qwen2.5:3b"))]


def resolve_available_model(preferred: str | None = None) -> str:
    """Ensures target model exists in active Ollama daemon; auto-selects installed model on 404."""
    target = preferred or str(settings.get("ollama_model", "qwen2.5:3b"))
    installed = list_local_models()
    if not installed or target in installed:
        return target
    # Match prefix without tag if possible
    base = target.split(":", 1)[0]
    for m in installed:
        if m.startswith(base):
            return m
    logger.warning("Configured model %r not found in active Ollama %r; falling back to %r", target, installed, installed[0])
    return installed[0]


def warmup_model(model: str | None = None) -> tuple[bool, int]:
    """
    Pre-loads the model into GPU VRAM at app boot with keep_alive=-1.
    Eliminates 15s-60s cold-start timeout on the user's first dictation.
    """
    target_model = resolve_available_model(model)
    t0 = time.perf_counter()
    try:
        payload: dict[str, Any] = {
            "model": target_model,
            "messages": [{"role": "user", "content": "ok"}],
            "stream": False,
            "keep_alive": -1,
            "options": {
                "num_predict": 1,
                "num_ctx": int(settings.get("num_ctx", 2048)),
            },
        }
        if "qwen3" in target_model.lower():
            payload["think"] = False
        r = _session.post(f"{_ollama_url()}/api/chat", json=payload, timeout=120)
        r.raise_for_status()
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.info("VRAM warmup complete for %s in %d ms", target_model, elapsed_ms)
        return True, elapsed_ms
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        logger.warning("VRAM warmup failed for %s (%d ms): %s", target_model, elapsed_ms, exc)
        return False, elapsed_ms


def _call_cloud_turbo(messages: list[dict[str, str]]) -> tuple[str, int] | None:
    """Optional sub-250ms OpenAI-compatible cloud call (Groq / Gemini) with instant fallback."""
    api_key = str(settings.get("cloud_api_key", "")).strip()
    base_url = str(settings.get("cloud_base_url", "")).strip().rstrip("/")
    cloud_model = str(settings.get("cloud_model", "llama-3.3-70b-versatile")).strip()
    if not api_key or not base_url or not cloud_model:
        return None

    t0 = time.perf_counter()
    try:
        r = _session.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": cloud_model,
                "messages": messages,
                "temperature": float(settings.get("temperature", 0.1)),
                "max_tokens": int(settings.get("num_predict", 1024)),
                "stream": False,
            },
            timeout=6.0,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"].strip()
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return content, elapsed_ms
    except Exception as exc:
        logger.warning("Cloud turbo failed, falling back to local Ollama: %s", exc)
        return None


def generate_chat_completion(
    messages: list[dict[str, str]],
    model: str | None = None,
) -> tuple[str, str, int]:
    """
    Executes chat completion via Hybrid Cloud (if enabled) or Local Ollama.
    Returns (raw_output_text, backend_label, latency_ms).
    """
    if settings.get("provider") == "hybrid_cloud":
        cloud_res = _call_cloud_turbo(messages)
        if cloud_res is not None:
            content, ms = cloud_res
            return content, f"cloud:{settings.get('cloud_model')}", ms

    target_model = resolve_available_model(model)
    timeout_sec = float(settings.get("request_timeout_sec", 25))
    payload: dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "stream": False,
        "keep_alive": -1,
        "options": {
            "temperature": float(settings.get("temperature", 0.1)),
            "num_predict": int(settings.get("num_predict", 1024)),
            "num_ctx": int(settings.get("num_ctx", 2048)),
        },
    }
    if "qwen3" in target_model.lower():
        payload["think"] = False

    t0 = time.perf_counter()
    r = _session.post(f"{_ollama_url()}/api/chat", json=payload, timeout=timeout_sec)
    r.raise_for_status()
    content = r.json()["message"]["content"].strip()
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return content, f"ollama:{target_model}", elapsed_ms


def enhance_text_pipeline(
    raw_text: str,
    ctx: AppContext | None = None,
    source: str = "hotkey",
    override_mode: str | None = None,
) -> dict[str, Any]:
    """
    Full Wispr-grade enhancement pipeline shared by Zero-Click Proxy and Selection Hotkey:
      1. Active window & title profiling
      2. Personal dictionary & voice snippet pre-pass (<1ms)
      3. Smart fast-path bypass for <=3 clean words (<2ms)
      4. Mode-specific XML-sandboxed LLM rewrite + output guardrail
      5. Rolling 30-min domain-scoped history recording
    """
    t0 = time.perf_counter()
    active_ctx = ctx or capture_active_context()
    # Hard safety rule: Communication apps (WhatsApp, Slack, Discord, Gmail, etc.) ALWAYS stay in
    # `clean_dictation` so casual chat is NEVER converted into an AI prompt!
    is_comm_app = active_ctx.domain == "communication"
    use_auto_brain = (
        (override_mode is None)
        and (settings.get("active_mode", "auto") == "auto")
        and (not is_comm_app)
    )
    prompt_mode = "auto_brain" if use_auto_brain else (override_mode or active_ctx.effective_mode)
    mode = "clean_dictation" if (is_comm_app and override_mode is None) else (active_ctx.effective_mode if use_auto_brain else prompt_mode)

    if not raw_text or not raw_text.strip():
        return {
            "text": "",
            "raw": "",
            "changed": False,
            "mode": mode,
            "domain": active_ctx.domain,
            "app_name": active_ctx.app_name,
            "latency_ms": 0,
            "backend": "noop",
            "fast_path": True,
        }

    # Step 1: Personal dictionary & voice snippet pre-pass
    pre_text, matched_snippet = dictionary.apply_pre_pass(raw_text.strip())
    if matched_snippet:
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        record_prompt(
            raw_prompt=raw_text,
            enhanced_prompt=pre_text,
            domain=active_ctx.domain,
            app_name=active_ctx.app_name,
            mode="snippet",
            latency_ms=ms,
            source=source,
            hwnd=active_ctx.hwnd,
        )
        return {
            "text": pre_text,
            "raw": raw_text,
            "changed": pre_text.strip() != raw_text.strip(),
            "mode": "snippet",
            "domain": active_ctx.domain,
            "app_name": active_ctx.app_name,
            "latency_ms": ms,
            "backend": "snippet",
            "fast_path": True,
        }

    # Step 2: Fast-path for ultra-short clean utterances
    if should_use_fast_path(pre_text):
        polished = apply_fast_path_polish(pre_text)
        ms = max(1, int((time.perf_counter() - t0) * 1000))
        record_prompt(
            raw_prompt=raw_text,
            enhanced_prompt=polished,
            domain=active_ctx.domain,
            app_name=active_ctx.app_name,
            mode=f"{mode}:fast",
            latency_ms=ms,
            source=source,
            hwnd=active_ctx.hwnd,
        )
        return {
            "text": polished,
            "raw": raw_text,
            "changed": polished.strip() != raw_text.strip(),
            "mode": mode,
            "domain": active_ctx.domain,
            "app_name": active_ctx.app_name,
            "latency_ms": ms,
            "backend": "fast_path",
            "fast_path": True,
        }

    # Step 3: Contextual LLM generation (with single-pass AI Intent Brain when in Auto mode)
    messages = build_messages(
        raw_text=pre_text,
        mode=prompt_mode,
        domain=active_ctx.domain,
        app_name=active_ctx.app_name,
        window_title=active_ctx.window_title,
    )
    error_note = ""
    resolved_mode = mode
    try:
        llm_raw, backend_used, _llm_ms = generate_chat_completion(messages)
        if use_auto_brain:
            resolved_mode, llm_body = extract_brain_mode(llm_raw, fallback_mode=active_ctx.recommended_mode)
            mode_label = f"auto→{resolved_mode}"
        else:
            llm_body = llm_raw
            mode_label = resolved_mode
        validated, guardrail_ok = clean_and_validate_output(pre_text, llm_body)
        if not guardrail_ok:
            error_note = "Guardrail blocked assistant-answer leak; used deterministic cleanup."
        final_text, _ = dictionary.apply_pre_pass(validated or pre_text)
    except Exception as exc:
        logger.error("LLM inference failed (%s), using deterministic fallback: %s", source, exc)
        final_text = deterministic_fallback_cleanup(pre_text)
        backend_used = "fallback_regex"
        error_note = str(exc)
        mode_label = resolved_mode

    total_ms = max(1, int((time.perf_counter() - t0) * 1000))
    record_prompt(
        raw_prompt=raw_text,
        enhanced_prompt=final_text,
        domain=active_ctx.domain,
        app_name=active_ctx.app_name,
        mode=mode_label,
        latency_ms=total_ms,
        source=source,
        hwnd=active_ctx.hwnd,
        backend=backend_used,
        error=error_note,
    )
    logger.info(
        "[%s] app=%s mode=%s backend=%s latency=%dms err=%r | %r -> %r",
        source,
        active_ctx.app_name,
        mode_label,
        backend_used,
        total_ms,
        error_note,
        raw_text[:60],
        final_text[:60],
    )
    return {
        "text": final_text,
        "raw": raw_text,
        "changed": final_text.strip() != raw_text.strip(),
        "mode": mode_label,
        "domain": active_ctx.domain,
        "app_name": active_ctx.app_name,
        "latency_ms": total_ms,
        "backend": backend_used,
        "error": error_note,
        "fast_path": False,
    }


def benchmark_active_model() -> tuple[bool, int, str]:
    """Runs a realistic 12-word voice cleanup benchmark for the Control Center UI."""
    sample = "um so basically lets fix the login spacing bug on mobile"
    t0 = time.perf_counter()
    try:
        msgs = build_messages(sample, mode="prompt_architect", domain="coding", app_name="Benchmark")
        out, backend, _ = generate_chat_completion(msgs)
        clean_out, _ = clean_and_validate_output(sample, out)
        ms = int((time.perf_counter() - t0) * 1000)
        return True, ms, f"[{backend}] {ms} ms -> \"{clean_out}\""
    except Exception as exc:
        ms = int((time.perf_counter() - t0) * 1000)
        return False, ms, f"Error after {ms} ms: {exc}"


def enhance_prompt(raw_text: str, system_prompt: str, model: str | None = None) -> str:
    """Backward-compatible wrapper."""
    try:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"<raw_transcript>\n{raw_text}\n</raw_transcript>"},
        ]
        out, _, _ = generate_chat_completion(messages, model=model)
        cleaned, _ = clean_and_validate_output(raw_text, out)
        return cleaned or raw_text
    except Exception:
        return raw_text
