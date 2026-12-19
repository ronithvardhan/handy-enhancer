"""
dashboard.py — Self-contained Dark-Mode Local Web Dashboard for Handy Enhancer v2.0.
Served at http://127.0.0.1:11435/dashboard
  - Live Prompt Playground (type/paste prompt, pick mode, enhance, inspect latency/errors)
  - 24h Auto-Expiring Enhancement Feed (Raw vs Enhanced, search, filter errors/sources, copy)
"""

from __future__ import annotations

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Handy Enhancer v3.0 — Dashboard</title>
<style>
  :root {
    --bg: #11111b;
    --surface: #181825;
    --card: #1e1e2e;
    --border: #313244;
    --text: #cdd6f4;
    --sub: #a6adc8;
    --accent: #89b4fa;
    --green: #a6e3a1;
    --yellow: #f9e2af;
    --red: #f38ba8;
    --mauve: #cba6f7;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    line-height: 1.5;
    padding: 24px;
    max-width: 1120px;
    margin: 0 auto;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 20px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border);
  }
  .title-wrap h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.3px; }
  .title-wrap p { color: var(--sub); font-size: 13px; }
  .badges { display: flex; flex-wrap: wrap; gap: 8px; }
  .badge {
    font-size: 12px;
    padding: 4px 10px;
    border-radius: 999px;
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--sub);
  }
  .badge.ok { border-color: rgba(166,227,161,0.45); color: var(--green); }
  .badge.err { border-color: rgba(243,139,168,0.5); color: var(--red); }
  .badge.ttl { border-color: rgba(249,226,175,0.45); color: var(--yellow); }

  .playground {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 24px;
  }
  .pg-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
    gap: 10px;
    flex-wrap: wrap;
  }
  .pg-top h2 { font-size: 15px; font-weight: 600; }
  .controls { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  select, input[type="search"], textarea {
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    outline: none;
  }
  select:focus, input:focus, textarea:focus { border-color: var(--accent); }
  textarea {
    width: 100%;
    min-height: 82px;
    resize: vertical;
    font-family: inherit;
    margin-bottom: 10px;
  }
  button {
    background: var(--accent);
    color: #11111b;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.15s;
  }
  button:hover { opacity: 0.9; }
  button:disabled { opacity: 0.5; cursor: wait; }
  button.secondary {
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    font-weight: 500;
  }
  button.danger {
    background: rgba(243,139,168,0.12);
    color: var(--red);
    border: 1px solid rgba(243,139,168,0.4);
  }
  .pg-out {
    margin-top: 12px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    display: none;
  }
  .pg-out.visible { display: block; }
  .pg-meta {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 12px;
    color: var(--sub);
    margin-bottom: 6px;
  }
  .pg-text { white-space: pre-wrap; font-size: 14px; }

  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
  }
  .tabs { display: flex; gap: 6px; flex-wrap: wrap; }
  .tab {
    background: var(--surface);
    color: var(--sub);
    border: 1px solid var(--border);
    padding: 6px 12px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
  }
  .tab.active {
    background: var(--card);
    color: var(--accent);
    border-color: var(--accent);
  }
  .feed { display: grid; gap: 12px; }
  .entry {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px;
  }
  .entry.has-error { border-color: rgba(243,139,168,0.65); }
  .entry-head {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    color: var(--sub);
    margin-bottom: 10px;
  }
  .pill {
    padding: 2px 8px;
    border-radius: 6px;
    background: var(--card);
    border: 1px solid var(--border);
    font-size: 11px;
    color: var(--text);
  }
  .pill.mode { color: var(--mauve); }
  .pill.err { color: var(--red); border-color: rgba(243,139,168,0.5); }
  .grid-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }
  @media (max-width: 720px) { .grid-2 { grid-template-columns: 1fr; } }
  .box {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
  }
  .box-label {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    color: var(--sub);
    margin-bottom: 6px;
  }
  .box-text { white-space: pre-wrap; font-size: 13px; color: var(--text); word-break: break-word; }
  .err-banner {
    margin-top: 10px;
    padding: 8px 10px;
    border-radius: 8px;
    background: rgba(243,139,168,0.1);
    color: var(--red);
    font-size: 12px;
  }
  .empty {
    text-align: center;
    color: var(--sub);
    padding: 40px 20px;
    background: var(--surface);
    border: 1px dashed var(--border);
    border-radius: 12px;
    font-size: 14px;
  }
</style>
</head>
<body>
  <header>
    <div class="title-wrap">
      <h1>🎙️ Handy Enhancer v3.0 — Dashboard</h1>
      <p>Inspect enhancements, test prompts directly, and catch errors. All entries auto-delete after 24 hours.</p>
    </div>
    <div class="badges" style="align-items:center;">
      <button id="btn-toggle" class="secondary" onclick="toggleEnhancer()" style="padding:5px 12px;border-radius:999px;font-size:12px;">⏸ Pause Enhancer</button>
      <span class="badge ok" id="b-status">● Active</span>
      <span class="badge" id="b-model">model: …</span>
      <span class="badge" id="b-count">0 items</span>
      <span class="badge" id="b-errors">0 errors</span>
      <span class="badge ttl">🕒 Auto-delete: 24h</span>
    </div>
  </header>

  <section class="playground">
    <div class="pg-top">
      <h2>⚡ Prompt Playground</h2>
      <div class="controls">
        <select id="pg-mode">
          <option value="auto">Mode: Auto</option>
          <option value="clean_dictation">Clean Dictation (Wispr)</option>
          <option value="prompt_architect">Prompt Architect (IDE/AI)</option>
          <option value="structured_notes">Structured Notes (MD)</option>
        </select>
        <button id="pg-btn" onclick="runEnhance()">Enhance Prompt</button>
      </div>
    </div>
    <textarea id="pg-input" placeholder="Type or paste a messy prompt here… (Ctrl+Enter to enhance)"></textarea>
    <div class="pg-out" id="pg-out">
      <div class="pg-meta">
        <span id="pg-meta-text">—</span>
        <button class="secondary" onclick="copyText(lastPgOutput, this)">Copy Enhanced</button>
      </div>
      <div class="pg-text" id="pg-out-text"></div>
    </div>
  </section>

  <section class="toolbar">
    <div class="tabs">
      <button class="tab active" data-filter="all" onclick="setFilter('all', this)">All</button>
      <button class="tab" data-filter="errors" onclick="setFilter('errors', this)">Errors / Fallbacks</button>
      <button class="tab" data-filter="handy_zero_click" onclick="setFilter('handy_zero_click', this)">Zero-Click</button>
      <button class="tab" data-filter="selection_hotkey" onclick="setFilter('selection_hotkey', this)">Hotkey</button>
      <button class="tab" data-filter="dashboard" onclick="setFilter('dashboard', this)">Dashboard</button>
    </div>
    <div class="controls">
      <input type="search" id="search" placeholder="Search raw or enhanced…" oninput="renderFeed()" />
      <button class="secondary" onclick="fetchHistory()">Refresh</button>
      <button class="danger" onclick="clearAllHistory()">Clear All</button>
    </div>
  </section>

  <main class="feed" id="feed"></main>

<script>
  let allItems = [];
  let activeFilter = 'all';
  let lastPgOutput = '';

  function escapeHtml(s) {
    return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  function formatExpiry(tsSec, retentionHours) {
    const expSec = tsSec + retentionHours * 3600;
    const rem = Math.max(0, expSec - Math.floor(Date.now() / 1000));
    const h = Math.floor(rem / 3600);
    const m = Math.floor((rem % 3600) / 60);
    return `expires in ${h}h ${m}m`;
  }

  async function copyText(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(() => btn.textContent = prev, 1000);
    } catch {}
  }

  async function fetchHistory() {
    try {
      const res = await fetch('/api/history');
      const data = await res.json();
      allItems = (data.items || []).slice().reverse();
      document.getElementById('b-model').textContent = `model: ${data.model || 'unknown'}`;
      document.getElementById('b-count').textContent = `${allItems.length} item${allItems.length === 1 ? '' : 's'}`;
      const errCount = allItems.filter(it => it.error || it.backend === 'fallback_regex').length;
      const errBadge = document.getElementById('b-errors');
      errBadge.textContent = `${errCount} error${errCount === 1 ? '' : 's'}`;
      errBadge.className = 'badge ' + (errCount > 0 ? 'err' : 'ok');
      const statusBadge = document.getElementById('b-status');
      statusBadge.textContent = data.enabled ? '● Active' : '⏸ Paused';
      statusBadge.className = 'badge ' + (data.enabled ? 'ok' : 'ttl');
      const toggleBtn = document.getElementById('btn-toggle');
      toggleBtn.textContent = data.enabled ? '⏸ Turn Off Enhancer' : '▶ Turn On Enhancer';
      toggleBtn.className = data.enabled ? 'danger' : '';
      window._retentionHours = data.retention_hours || 24;
      renderFeed();
    } catch (e) {
      document.getElementById('b-status').textContent = '● Offline';
      document.getElementById('b-status').className = 'badge err';
    }
  }

  async function toggleEnhancer() {
    const btn = document.getElementById('btn-toggle');
    btn.disabled = true;
    try {
      await fetch('/api/toggle', { method: 'POST' });
      await fetchHistory();
    } finally {
      btn.disabled = false;
    }
  }

  function setFilter(filter, btn) {
    activeFilter = filter;
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
    renderFeed();
  }

  function renderFeed() {
    const q = (document.getElementById('search').value || '').toLowerCase().trim();
    const feed = document.getElementById('feed');
    const filtered = allItems.filter(it => {
      if (activeFilter === 'errors' && !(it.error || it.backend === 'fallback_regex')) return false;
      if (['handy_zero_click', 'selection_hotkey', 'dashboard'].includes(activeFilter) && it.source !== activeFilter) return false;
      if (q && !`${it.raw} ${it.enhanced} ${it.app} ${it.error || ''}`.toLowerCase().includes(q)) return false;
      return true;
    });

    if (!filtered.length) {
      feed.innerHTML = `<div class="empty">No enhancements match this filter in the last ${window._retentionHours || 24}h.</div>`;
      return;
    }

    feed.innerHTML = filtered.map((it, idx) => {
      const ts = new Date((it.timestamp || 0) * 1000).toLocaleString();
      const hasErr = Boolean(it.error || it.backend === 'fallback_regex');
      const expiry = formatExpiry(it.timestamp || 0, window._retentionHours || 24);
      return `
        <article class="entry ${hasErr ? 'has-error' : ''}">
          <div class="entry-head">
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
              <span class="pill">${escapeHtml(it.app || 'App')}</span>
              <span class="pill mode">${escapeHtml(it.mode || 'auto')}</span>
              <span class="pill">${escapeHtml(it.source || 'hotkey')}</span>
              <span class="pill">${it.latency_ms || 0} ms</span>
              ${it.backend ? `<span class="pill">${escapeHtml(it.backend)}</span>` : ''}
              ${hasErr ? `<span class="pill err">ERROR</span>` : ''}
            </div>
            <div>${escapeHtml(ts)} · ${expiry}</div>
          </div>
          <div class="grid-2">
            <div class="box">
              <div class="box-label"><span>Raw Input</span><button class="secondary" style="padding:2px 8px;font-size:11px;" onclick="copyText(allItems[${allItems.indexOf(it)}].raw, this)">Copy</button></div>
              <div class="box-text">${escapeHtml(it.raw)}</div>
            </div>
            <div class="box">
              <div class="box-label"><span>Enhanced Output</span><button class="secondary" style="padding:2px 8px;font-size:11px;" onclick="copyText(allItems[${allItems.indexOf(it)}].enhanced, this)">Copy</button></div>
              <div class="box-text">${escapeHtml(it.enhanced)}</div>
            </div>
          </div>
          ${it.error ? `<div class="err-banner">⚠️ ${escapeHtml(it.error)}</div>` : ''}
        </article>
      `;
    }).join('');
  }

  async function runEnhance() {
    const input = document.getElementById('pg-input').value.trim();
    if (!input) return;
    const mode = document.getElementById('pg-mode').value;
    const btn = document.getElementById('pg-btn');
    btn.disabled = true;
    btn.textContent = 'Enhancing…';
    try {
      const res = await fetch('/api/enhance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: input, mode })
      });
      const data = await res.json();
      lastPgOutput = data.text || '';
      document.getElementById('pg-out').classList.add('visible');
      document.getElementById('pg-out-text').textContent = lastPgOutput;
      const errNote = data.error ? ` · ⚠️ ${data.error}` : '';
      document.getElementById('pg-meta-text').textContent = `${data.mode} · ${data.backend} · ${data.latency_ms} ms${errNote}`;
      await fetchHistory();
    } catch (e) {
      document.getElementById('pg-out').classList.add('visible');
      document.getElementById('pg-meta-text').textContent = 'Request failed';
      document.getElementById('pg-out-text').textContent = String(e);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Enhance Prompt';
    }
  }

  async function clearAllHistory() {
    await fetch('/api/history', { method: 'DELETE' });
    fetchHistory();
  }

  document.getElementById('pg-input').addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key === 'Enter') runEnhance();
  });

  fetchHistory();
  setInterval(fetchHistory, 10000);
</script>
</body>
</html>
"""
