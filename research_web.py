#!/usr/bin/env python3
"""
AI Research CLI — Web Interface

A lightweight Flask-based web UI for the AI Research CLI tool.
Provides a user-friendly interface for conducting research sessions.

Features:
    - Real-time research with progress updates
    - Rich formatted results with Markdown rendering
    - Research history sidebar
    - Export options
    - Model selection

Usage:
    python research_web.py
    python research_web.py --port 8080 --host 0.0.0.0

Author: brianundo
License: MIT
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import threading
from pathlib import Path
from typing import Any

try:
    from flask import Flask, render_template_string, request, jsonify, Response  # type: ignore[import-untyped]
except ImportError:
    print("❌ Flask required. Install with: pip install flask")
    sys.exit(1)

try:
    import markdown2  # type: ignore[import-untyped]
except ImportError:
    markdown2 = None  # type: ignore[assignment]

from research import (
    Config,
    ResearchEngine,
    ResearchSession,
    list_history,
    HISTORY_DIR,
    __version__,
)

# ── Flask App ────────────────────────────────────────────────────────────────

app = Flask(__name__)
config = Config.from_env()

# ── Templates ────────────────────────────────────────────────────────────────

BASE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🔬 AI Research CLI — Web Interface</title>
    <style>
        :root {
            --bg: #0f0f1a;
            --bg-card: #1a1a2e;
            --bg-input: #16213e;
            --text: #e0e0e0;
            --text-muted: #888;
            --accent: #e94560;
            --accent-hover: #ff6b81;
            --border: #2a2a4a;
            --success: #2ecc71;
            --code-bg: #1e1e3f;
        }

        * { box-sizing: border-box; margin: 0; padding: 0; }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            min-height: 100vh;
        }

        .layout {
            display: grid;
            grid-template-columns: 300px 1fr;
            min-height: 100vh;
        }

        @media (max-width: 768px) {
            .layout { grid-template-columns: 1fr; }
            .sidebar { display: none; }
        }

        .sidebar {
            background: var(--bg-card);
            border-right: 1px solid var(--border);
            padding: 1.5rem;
            overflow-y: auto;
        }

        .sidebar h2 {
            color: var(--accent);
            font-size: 1rem;
            margin-bottom: 1rem;
            padding-bottom: 0.5rem;
            border-bottom: 1px solid var(--border);
        }

        .history-item {
            padding: 0.75rem;
            border-radius: 8px;
            margin-bottom: 0.5rem;
            background: var(--bg-input);
            cursor: pointer;
            transition: background 0.2s;
        }

        .history-item:hover { background: var(--border); }

        .history-item .query {
            font-size: 0.85rem;
            font-weight: 500;
            color: var(--text);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .history-item .meta {
            font-size: 0.7rem;
            color: var(--text-muted);
            margin-top: 0.25rem;
        }

        .main {
            padding: 2rem;
            max-width: 900px;
            margin: 0 auto;
        }

        .header {
            text-align: center;
            margin-bottom: 2rem;
        }

        .header h1 {
            font-size: 1.8rem;
            color: var(--accent);
        }

        .header p {
            color: var(--text-muted);
            margin-top: 0.5rem;
        }

        .input-area {
            background: var(--bg-card);
            border-radius: 12px;
            padding: 1.5rem;
            margin-bottom: 2rem;
            border: 1px solid var(--border);
        }

        .input-row {
            display: flex;
            gap: 1rem;
            margin-bottom: 1rem;
        }

        input[type="text"], select {
            flex: 1;
            padding: 0.75rem 1rem;
            border: 1px solid var(--border);
            border-radius: 8px;
            background: var(--bg-input);
            color: var(--text);
            font-size: 1rem;
        }

        input[type="text"]:focus, select:focus {
            outline: none;
            border-color: var(--accent);
        }

        select { max-width: 200px; }

        button {
            padding: 0.75rem 1.5rem;
            background: var(--accent);
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 1rem;
            cursor: pointer;
            transition: background 0.2s;
        }

        button:hover { background: var(--accent-hover); }
        button:disabled { opacity: 0.5; cursor: not-allowed; }

        .options {
            display: flex;
            gap: 1rem;
            align-items: center;
        }

        .options label {
            font-size: 0.85rem;
            color: var(--text-muted);
            display: flex;
            align-items: center;
            gap: 0.5rem;
            cursor: pointer;
        }

        .progress-area {
            display: none;
            background: var(--bg-card);
            border-radius: 12px;
            padding: 1.5rem;
            margin-bottom: 2rem;
            border: 1px solid var(--border);
        }

        .progress-area.active { display: block; }

        .progress-bar {
            width: 100%;
            height: 6px;
            background: var(--border);
            border-radius: 3px;
            overflow: hidden;
            margin-top: 1rem;
        }

        .progress-fill {
            height: 100%;
            background: linear-gradient(90deg, var(--accent), var(--accent-hover));
            border-radius: 3px;
            transition: width 0.5s ease;
            width: 0%;
        }

        .progress-text {
            font-size: 0.85rem;
            color: var(--text-muted);
        }

        .result-area {
            display: none;
            background: var(--bg-card);
            border-radius: 12px;
            padding: 2rem;
            border: 1px solid var(--border);
        }

        .result-area.active { display: block; }

        .result-area h2 {
            color: var(--accent);
            margin-bottom: 1rem;
            padding-bottom: 0.5rem;
            border-bottom: 1px solid var(--border);
        }

        .result-content {
            line-height: 1.7;
        }

        .result-content h1, .result-content h2, .result-content h3 {
            color: var(--text);
            margin-top: 1.5rem;
            margin-bottom: 0.5rem;
        }

        .result-content h1 { font-size: 1.5rem; }
        .result-content h2 { font-size: 1.3rem; color: var(--accent); }
        .result-content h3 { font-size: 1.1rem; }

        .result-content p { margin-bottom: 1rem; }

        .result-content ul, .result-content ol {
            margin-left: 1.5rem;
            margin-bottom: 1rem;
        }

        .result-content code {
            background: var(--code-bg);
            padding: 0.2rem 0.4rem;
            border-radius: 3px;
            font-size: 0.9em;
        }

        .result-content pre {
            background: var(--code-bg);
            padding: 1rem;
            border-radius: 6px;
            overflow-x: auto;
            margin-bottom: 1rem;
        }

        .result-content blockquote {
            border-left: 4px solid var(--accent);
            padding-left: 1rem;
            color: var(--text-muted);
            margin-bottom: 1rem;
        }

        .result-content a { color: var(--accent-hover); }

        .result-meta {
            margin-top: 1.5rem;
            padding-top: 1rem;
            border-top: 1px solid var(--border);
            display: flex;
            gap: 2rem;
            flex-wrap: wrap;
        }

        .result-meta .stat {
            font-size: 0.8rem;
            color: var(--text-muted);
        }

        .result-meta .stat strong {
            color: var(--text);
        }

        .export-btns {
            margin-top: 1rem;
            display: flex;
            gap: 0.5rem;
        }

        .export-btn {
            padding: 0.4rem 0.8rem;
            font-size: 0.8rem;
            background: var(--border);
        }

        .export-btn:hover { background: var(--accent); }

        .error {
            background: #2c1810;
            border: 1px solid var(--accent);
            border-radius: 8px;
            padding: 1rem;
            color: var(--accent);
            margin-bottom: 1rem;
            display: none;
        }

        .error.active { display: block; }

        .footer {
            text-align: center;
            margin-top: 3rem;
            padding-top: 1rem;
            border-top: 1px solid var(--border);
            color: var(--text-muted);
            font-size: 0.8rem;
        }

        .footer a { color: var(--accent); text-decoration: none; }
        .footer a:hover { color: var(--accent-hover); }

        .empty-state {
            text-align: center;
            padding: 2rem;
            color: var(--text-muted);
        }

        .spinner {
            display: inline-block;
            width: 16px;
            height: 16px;
            border: 2px solid var(--border);
            border-top: 2px solid var(--accent);
            border-radius: 50%;
            animation: spin 1s linear infinite;
            margin-right: 0.5rem;
            vertical-align: middle;
        }

        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
    </style>
</head>
<body>
    <div class="layout">
        <aside class="sidebar">
            <h2>📚 History</h2>
            <div id="history-list">
                {{ history_html | safe }}
            </div>
        </aside>
        <main class="main">
            <div class="header">
                <h1>🔬 AI Research CLI</h1>
                <p>Ask any question — get a comprehensive research report</p>
            </div>

            <div class="error" id="error"></div>

            <div class="input-area">
                <div class="input-row">
                    <input type="text" id="query" placeholder="What would you like to research?"
                           autofocus>
                    <button id="research-btn" onclick="startResearch()">🔬 Research</button>
                </div>
                <div class="options">
                    <select id="model">
                        <option value="gpt-4o-mini">gpt-4o-mini</option>
                        <option value="gpt-4o">gpt-4o</option>
                        <option value="gpt-3.5-turbo">gpt-3.5-turbo</option>
                        <option value="claude-3-5-sonnet">claude-3-5-sonnet</option>
                        <option value="claude-3-haiku">claude-3-haiku</option>
                        <option value="deepseek-chat">deepseek-chat</option>
                    </select>
                    <label>
                        <input type="checkbox" id="quick"> Quick mode
                    </label>
                </div>
            </div>

            <div class="progress-area" id="progress-area">
                <span class="spinner"></span>
                <span class="progress-text" id="progress-text">Initializing...</span>
                <div class="progress-bar">
                    <div class="progress-fill" id="progress-fill"></div>
                </div>
            </div>

            <div class="result-area" id="result-area">
                <h2 id="result-title"></h2>
                <div class="result-content" id="result-content"></div>
                <div class="result-meta" id="result-meta"></div>
                <div class="export-btns">
                    <button class="export-btn" onclick="exportReport('markdown')">📄 Markdown</button>
                    <button class="export-btn" onclick="exportReport('html')">🌐 HTML</button>
                </div>
            </div>

            <div class="footer">
                <p>AI Research CLI v{{ version }} &middot;
                   Built by <a href="https://github.com/brianundo">brianundo</a></p>
            </div>
        </main>
    </div>

    <script>
        let currentReport = '';

        function showError(msg) {
            const el = document.getElementById('error');
            el.textContent = '❌ ' + msg;
            el.classList.add('active');
        }

        function hideError() {
            document.getElementById('error').classList.remove('active');
        }

        function updateProgress(text, percent) {
            document.getElementById('progress-text').textContent = text;
            document.getElementById('progress-fill').style.width = percent + '%';
        }

        async function startResearch() {
            const query = document.getElementById('query').value.trim();
            if (!query) return;

            hideError();
            document.getElementById('result-area').classList.remove('active');

            const progressArea = document.getElementById('progress-area');
            progressArea.classList.add('active');

            const btn = document.getElementById('research-btn');
            btn.disabled = true;
            btn.textContent = '⏳ Researching...';

            const model = document.getElementById('model').value;
            const quick = document.getElementById('quick').checked;

            try {
                updateProgress('📋 Generating search queries...', 15);

                const resp = await fetch('/api/research', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({query, model, quick})
                });

                updateProgress('🌐 Searching the web...', 40);

                const data = await resp.json();

                if (!resp.ok) {
                    throw new Error(data.error || 'Research failed');
                }

                updateProgress('🤖 Synthesizing report...', 70);

                // Simulate synthesis time for UX
                await new Promise(r => setTimeout(r, 500));
                updateProgress('📄 Finalizing...', 90);
                await new Promise(r => setTimeout(r, 300));
                updateProgress('✅ Complete!', 100);

                await new Promise(r => setTimeout(r, 300));
                progressArea.classList.remove('active');

                // Display results
                document.getElementById('result-title').textContent = data.query;
                document.getElementById('result-content').innerHTML = data.html;
                document.getElementById('result-meta').innerHTML = `
                    <div class="stat"><strong>Model:</strong> ${data.model}</div>
                    <div class="stat"><strong>Sources:</strong> ${data.sources}</div>
                    <div class="stat"><strong>Duration:</strong> ${data.duration.toFixed(1)}s</div>
                    <div class="stat"><strong>Tokens:</strong> ~${data.tokens.toLocaleString()}</div>
                `;
                document.getElementById('result-area').classList.add('active');
                currentReport = data.report;

                // Refresh history
                loadHistory();

            } catch (err) {
                progressArea.classList.remove('active');
                showError(err.message);
            } finally {
                btn.disabled = false;
                btn.textContent = '🔬 Research';
            }
        }

        async function loadHistory() {
            try {
                const resp = await fetch('/api/history');
                const data = await resp.json();
                const container = document.getElementById('history-list');
                if (data.length === 0) {
                    container.innerHTML = '<div class="empty-state">No history yet</div>';
                    return;
                }
                container.innerHTML = data.map(h => `
                    <div class="history-item" onclick="replayHistory('${h.file}')">
                        <div class="query">${escapeHtml(h.query)}</div>
                        <div class="meta">${h.timestamp.slice(0, 10)} · ${h.model} · ${h.sources} sources</div>
                    </div>
                `).join('');
            } catch (e) {}
        }

        async function replayHistory(file) {
            try {
                const resp = await fetch('/api/history/' + file);
                const data = await resp.json();
                document.getElementById('result-title').textContent = data.query;
                document.getElementById('result-content').innerHTML = data.html;
                document.getElementById('result-meta').innerHTML = `
                    <div class="stat"><strong>Model:</strong> ${data.model}</div>
                    <div class="stat"><strong>Sources:</strong> ${data.sources}</div>
                    <div class="stat"><strong>Duration:</strong> ${data.duration.toFixed(1)}s</div>
                `;
                document.getElementById('result-area').classList.add('active');
                currentReport = data.report;
            } catch (e) {
                showError('Failed to load history entry');
            }
        }

        function exportReport(format) {
            if (!currentReport) return;
            const blob = new Blob([currentReport], {type: 'text/plain'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `research-report.${format === 'html' ? 'html' : 'md'}`;
            a.click();
            URL.revokeObjectURL(url);
        }

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        document.getElementById('query').addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                startResearch();
            }
        });
    </script>
</body>
</html>
"""


def render_markdown_html(text: str) -> str:
    """Convert Markdown to HTML for display."""
    if markdown2:
        return markdown2.markdown(text, extras=["tables", "fenced-code-blocks"])
    # Fallback: very basic conversion
    import re
    html = text
    html = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html, flags=re.MULTILINE)
    html = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html, flags=re.MULTILINE)
    html = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html, flags=re.MULTILINE)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html)
    html = re.sub(r"`(.+?)`", r"<code>\1</code>", html)
    html = html.replace("\n\n", "</p><p>").replace("\n", "<br>")
    return f"<p>{html}</p>"


# ── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index() -> str:
    """Main page."""
    history_entries = list_history(limit=20)
    history_html = ""
    if history_entries:
        for h in history_entries:
            query_escaped = h["query"].replace("'", "&#39;").replace('"', "&quot;")
            history_html += (
                f'<div class="history-item" onclick="replayHistory(\'{h["file"]}\')">'
                f'<div class="query">{h["query"][:60]}</div>'
                f'<div class="meta">{h["timestamp"][:10]} · {h["model"]} · {h["sources"]} sources</div>'
                f'</div>'
            )
    else:
        history_html = '<div class="empty-state">No history yet</div>'

    return render_template_string(BASE_TEMPLATE, version=__version__, history_html=history_html)


@app.route("/api/research", methods=["POST"])
def api_research() -> tuple[Response, int]:
    """API endpoint for research requests."""
    data = request.get_json()
    if not data or not data.get("query"):
        return jsonify({"error": "No query provided"}), 400

    query = data["query"]
    model = data.get("model", config.default_model)
    quick = data.get("quick", False)

    if not config.openai_api_key:
        return jsonify({"error": "OPENAI_API_KEY not configured on server"}), 500

    try:
        engine = ResearchEngine(config)
        session = engine.run(query=query, model=model, quick=quick)
        html = render_markdown_html(session.report)

        return jsonify({
            "query": session.query,
            "report": session.report,
            "html": html,
            "model": session.model,
            "sources": len(session.results),
            "duration": session.duration_seconds,
            "tokens": session.tokens_used,
            "cost": session.cost_estimate,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/history")
def api_history() -> Response:
    """API endpoint for research history."""
    entries = list_history(limit=30)
    return jsonify(entries)


@app.route("/api/history/<path:filename>")
def api_history_entry(filename: str) -> tuple[Response, int]:
    """API endpoint for a specific history entry."""
    from research import replay_history

    session = replay_history(filename)
    if not session:
        return jsonify({"error": "Not found"}), 404

    html = render_markdown_html(session.report)
    return jsonify({
        "query": session.query,
        "report": session.report,
        "html": html,
        "model": session.model,
        "sources": len(session.results),
        "duration": session.duration_seconds,
        "tokens": session.tokens_used,
    })


@app.route("/api/cache/clear", methods=["POST"])
def api_cache_clear() -> Response:
    """Clear the search cache."""
    from research import SearchCache, CACHE_DIR
    cache = SearchCache(CACHE_DIR)
    count = cache.clear()
    return jsonify({"cleared": count})


@app.route("/health")
def health() -> Response:
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "version": __version__,
        "api_key_configured": bool(config.openai_api_key),
    })


# ── Entry Point ──────────────────────────────────────────────────────────────

def main() -> None:
    """Start the web server."""
    parser = argparse.ArgumentParser(description="AI Research CLI — Web Interface")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", "-p", type=int, default=5000, help="Port (default: 5000)")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    args = parser.parse_args()

    print(f"🔬 AI Research CLI — Web Interface v{__version__}")
    print(f"   Server starting at http://{args.host}:{args.port}")
    print(f"   API key configured: {'✅ Yes' if config.openai_api_key else '❌ No'}")
    print()

    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
