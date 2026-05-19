#!/usr/bin/env python3
"""
AI Research CLI — Multi-model research assistant with web search integration.

A powerful command-line tool that combines web search with LLM synthesis
to generate comprehensive research reports on any topic.

Features:
    - Multiple search backends (Tavily, DuckDuckGo, SerpAPI)
    - Multi-model support via OpenAI-compatible API
    - Rich terminal output with progress tracking
    - Report export (Markdown, HTML, PDF)
    - Research session history with replay
    - Parallel search queries for speed
    - Interactive follow-up mode
    - Search result caching
    - Cost estimation

Author: brianundo
License: MIT
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional, Any

# ── Dependency Checks ────────────────────────────────────────────────────────

try:
    import requests
except ImportError:
    print("❌ Missing dependency. Run: pip install rich requests beautifulsoup4")
    sys.exit(1)

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment,misc]

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.progress import (
        Progress,
        SpinnerColumn,
        TextColumn,
        BarColumn,
        TimeElapsedColumn,
    )
    from rich.markdown import Markdown
    from rich.table import Table
    from rich.live import Live
    from rich.text import Text
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False


# ── Constants ────────────────────────────────────────────────────────────────

__version__ = "2.0.0"
__author__ = "brianundo"

APP_NAME = "ai-research-cli"
APP_DIR = Path.home() / ".research-cli"
HISTORY_DIR = APP_DIR / "history"
CACHE_DIR = APP_DIR / "cache"

# Cost estimates per 1K tokens (approximate)
MODEL_COSTS: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4o": {"input": 0.005, "output": 0.015},
    "gpt-4-turbo": {"input": 0.01, "output": 0.03},
    "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
    "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
    "claude-3-haiku": {"input": 0.00025, "output": 0.00125},
    "deepseek-chat": {"input": 0.00014, "output": 0.00028},
    "default": {"input": 0.001, "output": 0.003},
}

# ── Configuration ────────────────────────────────────────────────────────────

@dataclass
class Config:
    """Application configuration loaded from environment variables."""

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    tavily_api_key: str = ""
    serpapi_key: str = ""
    default_model: str = "gpt-4o-mini"
    max_search_results: int = 5
    max_context_results: int = 8
    cache_ttl_seconds: int = 3600
    parallel_workers: int = 4

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables."""
        return cls(
            openai_api_key=os.environ.get("OPENAI_API_KEY", ""),
            openai_base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            tavily_api_key=os.environ.get("TAVILY_API_KEY", ""),
            serpapi_key=os.environ.get("SERPAPI_KEY", ""),
            default_model=os.environ.get("RESEARCH_MODEL", "gpt-4o-mini"),
        )

    def get_cost_estimate(self, model: str) -> dict[str, float]:
        """Get cost per 1K tokens for a model."""
        return MODEL_COSTS.get(model, MODEL_COSTS["default"])


# ── Data Models ──────────────────────────────────────────────────────────────

@dataclass
class SearchResult:
    """A single search result from any backend."""

    title: str
    content: str
    url: str = ""
    score: float = 0.0
    source: str = ""

    def to_context_string(self, index: int) -> str:
        """Format as context for the LLM prompt."""
        parts = [f"[Source {index}] {self.title}"]
        if self.url:
            parts.append(f"URL: {self.url}")
        if self.content:
            parts.append(self.content)
        return "\n".join(parts)


@dataclass
class ResearchSession:
    """A complete research session with metadata."""

    query: str
    model: str
    timestamp: str = ""
    search_queries: list[str] = field(default_factory=list)
    results: list[SearchResult] = field(default_factory=list)
    report: str = ""
    duration_seconds: float = 0.0
    tokens_used: int = 0
    cost_estimate: float = 0.0

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.datetime.now().isoformat()

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        data = asdict(self)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResearchSession:
        """Deserialize from dictionary."""
        results = [SearchResult(**r) for r in data.pop("results", [])]
        return cls(results=results, **data)


# ── Search Backends ──────────────────────────────────────────────────────────

class SearchBackend:
    """Base class for search backends."""

    name: str = "base"

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        raise NotImplementedError


class TavilySearch(SearchBackend):
    """Search using Tavily API — optimized for AI agents."""

    name = "Tavily"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not self.api_key:
            return []
        try:
            resp = requests.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self.api_key,
                    "query": query,
                    "max_results": max_results,
                    "search_depth": "advanced",
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            return [
                SearchResult(
                    title=r.get("title", ""),
                    content=r.get("content", ""),
                    url=r.get("url", ""),
                    score=r.get("score", 0.0),
                    source="tavily",
                )
                for r in data.get("results", [])
            ]
        except Exception:
            return []


class DuckDuckGoSearch(SearchBackend):
    """Fallback search using DuckDuckGo HTML scraping."""

    name = "DuckDuckGo"

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if BeautifulSoup is None:
            return []
        try:
            resp = requests.get(
                "https://html.duckduckgo.com/html/",
                params={"q": query},
                headers={"User-Agent": "Mozilla/5.0 (Research CLI)"},
                timeout=15,
            )
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            results: list[SearchResult] = []
            for r in soup.select(".result")[:max_results]:
                title_el = r.select_one(".result__a")
                snippet_el = r.select_one(".result__snippet")
                url_el = r.select_one(".result__url")
                if title_el:
                    href = title_el.get("href", "")
                    if isinstance(href, str) and "uddg=" in href:
                        from urllib.parse import unquote, parse_qs, urlparse
                        parsed = urlparse(href)
                        qs = parse_qs(parsed.query)
                        href = unquote(qs.get("uddg", [href])[0])
                    results.append(
                        SearchResult(
                            title=title_el.get_text(strip=True),
                            content=snippet_el.get_text(strip=True) if snippet_el else "",
                            url=str(href),
                            source="duckduckgo",
                        )
                    )
            return results
        except Exception:
            return []


class SerpAPISearch(SearchBackend):
    """Search using SerpAPI (Google results)."""

    name = "SerpAPI"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not self.api_key:
            return []
        try:
            resp = requests.get(
                "https://serpapi.com/search",
                params={
                    "q": query,
                    "api_key": self.api_key,
                    "num": max_results,
                    "engine": "google",
                },
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            return [
                SearchResult(
                    title=r.get("title", ""),
                    content=r.get("snippet", ""),
                    url=r.get("link", ""),
                    source="serpapi",
                )
                for r in data.get("organic_results", [])[:max_results]
            ]
        except Exception:
            return []


# ── Search Cache ─────────────────────────────────────────────────────────────

class SearchCache:
    """Disk-based cache for search results with TTL expiration."""

    def __init__(self, cache_dir: Path, ttl: int = 3600) -> None:
        self.cache_dir = cache_dir
        self.ttl = ttl
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key(self, query: str) -> Path:
        """Generate cache file path from query hash."""
        h = hashlib.sha256(query.lower().encode()).hexdigest()[:16]
        return self.cache_dir / f"{h}.json"

    def get(self, query: str) -> Optional[list[SearchResult]]:
        """Retrieve cached results if not expired."""
        path = self._key(query)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text())
            cached_time = data.get("timestamp", 0)
            if time.time() - cached_time > self.ttl:
                return None
            return [SearchResult(**r) for r in data.get("results", [])]
        except Exception:
            return None

    def set(self, query: str, results: list[SearchResult]) -> None:
        """Store results in cache."""
        path = self._key(query)
        data = {
            "timestamp": time.time(),
            "results": [asdict(r) for r in results],
        }
        path.write_text(json.dumps(data, indent=2))

    def clear(self) -> int:
        """Clear all cached results. Returns count of cleared entries."""
        count = 0
        for f in self.cache_dir.glob("*.json"):
            f.unlink()
            count += 1
        return count


# ── LLM Client ───────────────────────────────────────────────────────────────

class LLMClient:
    """OpenAI-compatible LLM client with multi-model support."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def chat(
        self,
        prompt: str,
        model: str = "gpt-4o-mini",
        system: str = "",
        temperature: float = 0.3,
    ) -> tuple[str, int]:
        """
        Send a chat completion request.

        Returns:
            Tuple of (response text, estimated tokens used).
        """
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = requests.post(
            f"{self.config.openai_base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": temperature,
            },
            timeout=120,
        )

        if not resp.ok:
            raise RuntimeError(
                f"LLM API error {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        content = data["choices"][0]["message"]["content"]

        # Estimate tokens from usage or response length
        usage = data.get("usage", {})
        if usage:
            tokens = usage.get("total_tokens", 0)
        else:
            # Rough estimate: ~4 chars per token
            tokens = len(content) // 4

        return content, tokens


# ── Report Exporters ─────────────────────────────────────────────────────────

class ReportExporter:
    """Export research reports to various formats."""

    @staticmethod
    def to_markdown(report: str, query: str, metadata: dict[str, Any] | None = None) -> str:
        """Export as standalone Markdown."""
        header = f"# {query}\n\n"
        header += f"*Generated by AI Research CLI v{__version__}*  \n"
        if metadata:
            if "model" in metadata:
                header += f"*Model: {metadata['model']}*  \n"
            if "timestamp" in metadata:
                header += f"*Date: {metadata['timestamp']}*  \n"
            if "sources" in metadata:
                header += f"*Sources: {metadata['sources']}*  \n"
        header += "\n---\n\n"
        return header + report

    @staticmethod
    def to_html(report: str, query: str, metadata: dict[str, Any] | None = None) -> str:
        """Export as styled HTML."""
        try:
            import markdown2  # type: ignore[import-untyped]
            html_body = markdown2.markdown(
                report,
                extras=["tables", "fenced-code-blocks", "code-friendly"],
            )
        except ImportError:
            # Fallback: basic markdown to HTML
            import re
            html_body = report
            html_body = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html_body, flags=re.MULTILINE)
            html_body = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html_body, flags=re.MULTILINE)
            html_body = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html_body, flags=re.MULTILINE)
            html_body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html_body)
            html_body = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html_body)
            html_body = html_body.replace("\n", "<br>\n")

        meta_html = ""
        if metadata:
            items = []
            if "model" in metadata:
                items.append(f"Model: {metadata['model']}")
            if "timestamp" in metadata:
                items.append(f"Generated: {metadata['timestamp']}")
            if items:
                meta_html = f"<p><em>{' &middot; '.join(items)}</em></p>"

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{query} — AI Research Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
               max-width: 800px; margin: 2rem auto; padding: 0 1rem; line-height: 1.6;
               color: #333; }}
        h1 {{ color: #1a1a2e; border-bottom: 2px solid #e94560; padding-bottom: 0.5rem; }}
        h2 {{ color: #16213e; margin-top: 2rem; }}
        h3 {{ color: #0f3460; }}
        code {{ background: #f4f4f4; padding: 0.2rem 0.4rem; border-radius: 3px; }}
        pre {{ background: #f4f4f4; padding: 1rem; border-radius: 6px; overflow-x: auto; }}
        blockquote {{ border-left: 4px solid #e94560; margin-left: 0; padding-left: 1rem;
                      color: #555; }}
        a {{ color: #0f3460; }}
        .footer {{ margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #ddd;
                   color: #888; font-size: 0.9rem; }}
    </style>
</head>
<body>
    <h1>{query}</h1>
    {meta_html}
    {html_body}
    <div class="footer">
        Generated by <strong>AI Research CLI</strong> v{__version__} &middot;
        <a href="https://github.com/brianundo/ai-research-cli">GitHub</a>
    </div>
</body>
</html>"""

    @staticmethod
    def to_pdf(report: str, query: str, output_path: str) -> bool:
        """Export as PDF using weasyprint."""
        try:
            from weasyprint import HTML  # type: ignore[import-untyped]
            html_content = ReportExporter.to_html(report, query)
            HTML(string=html_content).write_pdf(output_path)
            return True
        except ImportError:
            return False
        except Exception:
            return False


# ── Research Engine ──────────────────────────────────────────────────────────

RESEARCH_SYSTEM_PROMPT = """You are an expert research assistant. Given web search results and a research question,
write a comprehensive, well-structured research report in Markdown format.

Guidelines:
- Start with a clear TL;DR summary (2-3 sentences)
- Use ## headers to organize major sections
- Use ### subheaders for detailed topics
- Include key facts, statistics, and recent developments
- Cite sources using [Source N] notation where appropriate
- Use bullet points and numbered lists for clarity
- Include a "Key Takeaways" or "Conclusion" section at the end
- Be thorough but concise — aim for depth over breadth
- If search results conflict, note the different perspectives
- Highlight any recent developments or breaking news"""

FOLLOWUP_SYSTEM_PROMPT = """You are a research assistant continuing a conversation about a research topic.
The user is asking a follow-up question about a previous research report.
Use the previous report as context and provide a focused, helpful answer.
Be concise but thorough. Reference the original research when relevant."""


class ResearchEngine:
    """Core research pipeline engine."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.llm = LLMClient(config)
        self.cache = SearchCache(CACHE_DIR, config.cache_ttl_seconds)
        self.backends = self._init_backends()

    def _init_backends(self) -> list[SearchBackend]:
        """Initialize available search backends in priority order."""
        backends: list[SearchBackend] = []
        if self.config.tavily_api_key:
            backends.append(TavilySearch(self.config.tavily_api_key))
        if self.config.serpapi_key:
            backends.append(SerpAPISearch(self.config.serpapi_key))
        # DuckDuckGo is always available as fallback
        backends.append(DuckDuckGoSearch())
        return backends

    def _multi_backend_search(
        self, query: str, max_results: int = 5
    ) -> list[SearchResult]:
        """
        Search across multiple backends and merge results.

        Tries each backend in order. Returns results from the first
        backend that returns results.
        """
        # Check cache first
        cached = self.cache.get(query)
        if cached:
            return cached

        for backend in self.backends:
            try:
                results = backend.search(query, max_results)
                if results:
                    self.cache.set(query, results)
                    return results
            except Exception:
                continue

        return []

    def _parallel_search(
        self, queries: list[str], max_per_query: int = 3
    ) -> list[SearchResult]:
        """Execute multiple search queries in parallel."""
        all_results: list[SearchResult] = []
        seen_urls: set[str] = set()

        with ThreadPoolExecutor(max_workers=self.config.parallel_workers) as executor:
            future_to_query = {
                executor.submit(self._multi_backend_search, q, max_per_query): q
                for q in queries
            }
            for future in as_completed(future_to_query):
                try:
                    results = future.result()
                    for r in results:
                        if r.url and r.url not in seen_urls:
                            seen_urls.add(r.url)
                            all_results.append(r)
                except Exception:
                    continue

        return all_results

    def generate_search_queries(self, query: str, model: str) -> tuple[list[str], int]:
        """Use LLM to generate optimized search queries."""
        prompt = (
            f"Generate exactly 3 diverse search queries to thoroughly research: {query}\n\n"
            f"Return ONLY the queries, one per line, no numbering, no quotes, no extra text.\n"
            f"Each query should approach the topic from a different angle."
        )
        response, tokens = self.llm.chat(prompt, model=model)
        queries = [
            q.strip().strip("0123456789.-) ")
            for q in response.strip().split("\n")
            if q.strip()
        ]
        return queries[:3], tokens

    def synthesize_report(
        self,
        query: str,
        context: str,
        model: str,
        quick: bool = False,
    ) -> tuple[str, int]:
        """Synthesize search results into a research report."""
        length_guide = (
            "Write a brief 300-500 word summary."
            if quick
            else "Write a comprehensive 800-1500 word report with multiple sections."
        )

        prompt = f"""Research Question: {query}

Web Search Context:
{context}

{length_guide}
Format as clean Markdown with proper headers, lists, and structure."""

        return self.llm.chat(prompt, model=model, system=RESEARCH_SYSTEM_PROMPT)

    def followup(self, query: str, previous_report: str, question: str, model: str) -> tuple[str, int]:
        """Handle a follow-up question about a previous report."""
        prompt = f"""Previous Research Report:
---
{previous_report[:3000]}
---

Follow-up Question: {question}

Provide a focused answer that builds on the previous research."""

        return self.llm.chat(prompt, model=model, system=FOLLOWUP_SYSTEM_PROMPT)

    def run(
        self,
        query: str,
        model: str | None = None,
        quick: bool = False,
        output_file: str | None = None,
        output_format: str = "markdown",
    ) -> ResearchSession:
        """
        Execute the full research pipeline.

        Args:
            query: The research question.
            model: LLM model to use (overrides config default).
            quick: If True, generate a shorter report.
            output_file: Optional path to save the report.
            output_format: Output format (markdown, html, pdf).

        Returns:
            ResearchSession with all metadata and results.
        """
        model = model or self.config.default_model
        session = ResearchSession(query=query, model=model)
        start_time = time.time()

        if RICH_AVAILABLE:
            return self._run_with_rich(session, quick, output_file, output_format, start_time)
        else:
            return self._run_plain(session, quick, output_file, output_format, start_time)

    def _run_with_rich(
        self,
        session: ResearchSession,
        quick: bool,
        output_file: str | None,
        output_format: str,
        start_time: float,
    ) -> ResearchSession:
        """Run pipeline with rich terminal output."""
        console = Console()

        console.print()
        console.print(
            Panel(
                f"[bold cyan]🔬 Researching:[/] [white]{session.query}[/]",
                subtitle=f"[dim]Model: {session.model} | {'⚡ Quick' if quick else '📚 Full'} mode[/]",
                border_style="cyan",
                box=box.DOUBLE,
            )
        )
        console.print()

        stages = [
            "Generating search queries",
            "Searching the web",
            "Synthesizing report",
            "Exporting results",
        ]

        total_tokens = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[bold blue]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Research pipeline", total=100)

            # Step 1: Generate search queries
            progress.update(task, description="📋 Generating search queries...")
            progress.advance(task, 10)
            queries, tokens = self.generate_search_queries(session.query, session.model)
            session.search_queries = queries
            total_tokens += tokens
            progress.advance(task, 15)
            console.print(f"    [green]✓[/] Generated: {', '.join(queries)}")

            # Step 2: Search the web
            progress.update(task, description="🌐 Searching the web...")
            progress.advance(task, 10)
            results = self._parallel_search(queries, max_per_query=3)
            session.results = results
            progress.advance(task, 25)

            if results:
                backend_counts: dict[str, int] = {}
                for r in results:
                    backend_counts[r.source] = backend_counts.get(r.source, 0) + 1
                sources_str = ", ".join(f"{k}: {v}" for k, v in backend_counts.items())
                console.print(f"    [green]✓[/] Found {len(results)} results ({sources_str})")
            else:
                console.print("    [yellow]⚠[/] No web results found, proceeding with LLM knowledge")

            # Step 3: Synthesize report
            progress.update(task, description="🤖 Synthesizing report...")
            progress.advance(task, 15)

            context_parts = [
                r.to_context_string(i)
                for i, r in enumerate(session.results[: self.config.max_context_results], 1)
            ]
            context = "\n\n".join(context_parts) if context_parts else "No web results available."

            report, tokens = self.synthesize_report(session.query, context, session.model, quick)
            session.report = report
            total_tokens += tokens
            progress.advance(task, 30)
            console.print(f"    [green]✓[/] Report generated ({len(report)} chars)")

            # Step 4: Export
            progress.update(task, description="📄 Exporting results...")
            progress.advance(task, 5)

            # Save to history
            session.duration_seconds = time.time() - start_time
            session.tokens_used = total_tokens
            self._save_history(session)

            # Export to file if requested
            if output_file:
                self._export_report(session, output_file, output_format)
                console.print(f"    [green]✓[/] Saved to {output_file}")

            progress.advance(task, 5)

        # Cost estimation
        costs = self.config.get_cost_estimate(session.model)
        est_cost = (total_tokens / 1000) * (costs["input"] + costs["output"]) / 2
        session.cost_estimate = est_cost

        # Display report
        console.print()
        console.print(Panel(Markdown(session.report), title="Research Report", border_style="green", box=box.ROUNDED))

        # Stats footer
        console.print()
        stats = Table(show_header=False, box=None, padding=(0, 2))
        stats.add_column("Key", style="dim")
        stats.add_column("Value")
        stats.add_row("⏱  Duration", f"{session.duration_seconds:.1f}s")
        stats.add_row("🔍 Sources", str(len(session.results)))
        stats.add_row("📊 Tokens", f"~{total_tokens:,}")
        stats.add_row("💰 Est. Cost", f"${est_cost:.4f}")
        console.print(stats)
        console.print()

        return session

    def _run_plain(
        self,
        session: ResearchSession,
        quick: bool,
        output_file: str | None,
        output_format: str,
        start_time: float,
    ) -> ResearchSession:
        """Run pipeline with plain text output (no rich)."""
        print(f"\n🔬 Researching: {session.query}\n")

        # Step 1: Generate search queries
        print("📋 Step 1/3: Generating search queries...")
        queries, tokens = self.generate_search_queries(session.query, session.model)
        session.search_queries = queries
        print(f"  ✅ Queries: {queries}")

        # Step 2: Search the web
        print("\n🌐 Step 2/3: Searching the web...")
        results = self._parallel_search(queries, max_per_query=3)
        session.results = results
        print(f"  ✅ Found {len(results)} results")

        # Step 3: Synthesize
        context_parts = [
            r.to_context_string(i)
            for i, r in enumerate(session.results[: self.config.max_context_results], 1)
        ]
        context = "\n\n".join(context_parts) if context_parts else "No web results available."

        print(f"\n🤖 Step 3/3: Synthesizing with {session.model}...")
        report, tokens = self.synthesize_report(session.query, context, session.model, quick)
        session.report = report
        total_tokens = tokens
        print("  ✅ Report generated!\n")

        session.duration_seconds = time.time() - start_time
        session.tokens_used = total_tokens

        # Display
        print("=" * 60)
        print(session.report)
        print("=" * 60)

        # Save
        self._save_history(session)
        print(f"\n💾 Saved to history")

        if output_file:
            self._export_report(session, output_file, output_format)
            print(f"📄 Saved to: {output_file}")

        return session

    def _save_history(self, session: ResearchSession) -> Path:
        """Save a research session to history."""
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_query = "".join(c if c.isalnum() or c in "- " else "" for c in session.query)[:50]
        filename = f"{timestamp}_{safe_query.replace(' ', '_')}"

        # Save JSON metadata
        meta_path = HISTORY_DIR / f"{filename}.json"
        meta_path.write_text(json.dumps(session.to_dict(), indent=2, default=str))

        # Save Markdown report
        md_path = HISTORY_DIR / f"{filename}.md"
        md_content = ReportExporter.to_markdown(
            session.report,
            session.query,
            {
                "model": session.model,
                "timestamp": session.timestamp,
                "sources": str(len(session.results)),
            },
        )
        md_path.write_text(md_content)

        return md_path

    def _export_report(
        self,
        session: ResearchSession,
        output_file: str,
        output_format: str,
    ) -> None:
        """Export report to a file in the specified format."""
        path = Path(output_file)
        path.parent.mkdir(parents=True, exist_ok=True)

        metadata = {
            "model": session.model,
            "timestamp": session.timestamp,
            "sources": str(len(session.results)),
        }

        if output_format == "html" or path.suffix == ".html":
            content = ReportExporter.to_html(session.report, session.query, metadata)
            path.write_text(content)
        elif output_format == "pdf" or path.suffix == ".pdf":
            success = ReportExporter.to_pdf(session.report, session.query, str(path))
            if not success:
                # Fallback to HTML
                print("  ⚠️  PDF export requires weasyprint. Saving as HTML instead.")
                html_path = path.with_suffix(".html")
                content = ReportExporter.to_html(session.report, session.query, metadata)
                html_path.write_text(content)
        else:
            content = ReportExporter.to_markdown(session.report, session.query, metadata)
            path.write_text(content)


# ── History Management ───────────────────────────────────────────────────────

def list_history(limit: int = 10) -> list[dict[str, Any]]:
    """List recent research history entries."""
    if not HISTORY_DIR.exists():
        return []

    entries: list[dict[str, Any]] = []
    json_files = sorted(HISTORY_DIR.glob("*.json"), reverse=True)[:limit]

    for f in json_files:
        try:
            data = json.loads(f.read_text())
            entries.append({
                "file": f.name,
                "query": data.get("query", "Unknown"),
                "model": data.get("model", "Unknown"),
                "timestamp": data.get("timestamp", "Unknown"),
                "sources": len(data.get("results", [])),
                "duration": data.get("duration_seconds", 0),
            })
        except Exception:
            continue

    return entries


def replay_history(filename: str) -> Optional[ResearchSession]:
    """Load a previous research session from history."""
    path = HISTORY_DIR / filename
    if not path.exists():
        # Try adding .json extension
        path = HISTORY_DIR / f"{filename}.json"
    if not path.exists():
        return None

    try:
        data = json.loads(path.read_text())
        return ResearchSession.from_dict(data)
    except Exception:
        return None


# ── Interactive Mode ─────────────────────────────────────────────────────────

def interactive_mode(config: Config, model: str) -> None:
    """Run an interactive research chat session."""
    console = Console() if RICH_AVAILABLE else None

    if console:
        console.print(
            Panel(
                "[bold cyan]🔬 AI Research CLI — Interactive Mode[/]\n\n"
                "Ask research questions and follow up.\n"
                "Type [bold]/quit[/] to exit, [bold]/history[/] to see past sessions.",
                border_style="cyan",
                box=box.DOUBLE,
            )
        )
    else:
        print("\n🔬 AI Research CLI — Interactive Mode")
        print("Type /quit to exit, /history to see past sessions.\n")

    engine = ResearchEngine(config)
    current_report = ""

    while True:
        try:
            if console:
                query = console.input("[bold green]❯ Research question:[/] ").strip()
            else:
                query = input("❯ Research question: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n👋 Goodbye!")
            break

        if not query:
            continue
        if query.lower() in ("/quit", "/exit", "/q"):
            print("👋 Goodbye!")
            break
        if query.lower() == "/history":
            entries = list_history()
            if not entries:
                print("  No history yet.")
            for entry in entries:
                print(f"  📄 {entry['timestamp'][:10]} | {entry['query'][:60]}")
            continue

        # Check if this is a follow-up
        if current_report and not query.startswith("/new"):
            if console:
                console.print("[dim]💬 Follow-up mode[/]")
            response, tokens = engine.followup(query, current_report, query, model)
            if console:
                console.print(Markdown(response))
            else:
                print(response)
            continue

        # Full research
        session = engine.run(query, model=model)
        current_report = session.report


# ── CLI Entry Point ──────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="ai-research",
        description="🔬 AI Research CLI — Research anything from your terminal",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  %(prog)s "Latest advances in quantum computing"
  %(prog)s -m gpt-4o --output report.md "Impact of AI on healthcare"
  %(prog)s --interactive
  %(prog)s --history
  %(prog)s --cache-clear
""",
    )

    parser.add_argument("query", nargs="?", help="Research question")
    parser.add_argument(
        "--model", "-m",
        default=None,
        help="LLM model name (default: gpt-4o-mini)",
    )
    parser.add_argument(
        "--output", "-o",
        help="Save report to file (.md, .html, .pdf)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["markdown", "html", "pdf"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--quick", "-q",
        action="store_true",
        help="Quick mode (shorter report)",
    )
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Start interactive research chat",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Show past research sessions",
    )
    parser.add_argument(
        "--replay",
        metavar="FILE",
        help="Replay a past research session",
    )
    parser.add_argument(
        "--cache-clear",
        action="store_true",
        help="Clear search result cache",
    )
    parser.add_argument(
        "--version", "-v",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--no-search",
        action="store_true",
        help="Skip web search (use LLM knowledge only)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )

    return parser


def main() -> None:
    """Main entry point."""
    parser = build_parser()
    args = parser.parse_args()
    config = Config.from_env()

    # Handle special commands
    if args.history:
        entries = list_history()
        if not entries:
            print("📭 No research history yet.")
            return

        console = Console() if RICH_AVAILABLE else None
        if console:
            table = Table(title="📚 Research History", box=box.ROUNDED)
            table.add_column("Date", style="cyan")
            table.add_column("Query", style="white")
            table.add_column("Model", style="dim")
            table.add_column("Sources", justify="right")
            table.add_column("Duration", justify="right")

            for entry in entries:
                table.add_row(
                    entry["timestamp"][:10],
                    entry["query"][:50],
                    entry["model"],
                    str(entry["sources"]),
                    f"{entry['duration']:.1f}s",
                )
            console.print(table)
        else:
            print("\n📚 Research History:\n")
            for entry in entries:
                print(f"  📄 {entry['timestamp'][:10]} | {entry['query'][:60]} | {entry['model']}")
        return

    if args.replay:
        session = replay_history(args.replay)
        if not session:
            print(f"❌ Session not found: {args.replay}")
            return
        console = Console() if RICH_AVAILABLE else None
        if console:
            console.print(Panel(Markdown(session.report), title=session.query, border_style="green"))
        else:
            print(f"\n# {session.query}\n\n{session.report}")
        return

    if args.cache_clear:
        cache = SearchCache(CACHE_DIR)
        count = cache.clear()
        print(f"🗑️  Cleared {count} cached entries.")
        return

    # Interactive mode
    if args.interactive:
        if not config.openai_api_key:
            print("❌ Set OPENAI_API_KEY environment variable first.")
            sys.exit(1)
        interactive_mode(config, args.model or config.default_model)
        return

    # Regular research mode
    if not args.query:
        parser.print_help()
        return

    if not config.openai_api_key:
        print("❌ Set OPENAI_API_KEY environment variable first.")
        print("   export OPENAI_API_KEY='your-api-key'")
        sys.exit(1)

    engine = ResearchEngine(config)
    session = engine.run(
        query=args.query,
        model=args.model,
        quick=args.quick,
        output_file=args.output,
        output_format=args.format,
    )


if __name__ == "__main__":
    main()
