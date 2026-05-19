#!/usr/bin/env python3
"""
AI Research CLI — Multi-model research assistant with web search integration.
"""

import argparse
import json
import os
import sys
import datetime
from pathlib import Path

try:
    import requests
except ImportError:
    print("Install dependencies: pip install requests beautifulsoup4")
    sys.exit(1)

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None


# ── Config ──────────────────────────────────────────────────────────────────

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
HISTORY_DIR = Path.home() / ".research-cli" / "history"


# ── Web Search ──────────────────────────────────────────────────────────────

def search_tavily(query: str, max_results: int = 5) -> list[dict]:
    """Search using Tavily API."""
    if not TAVILY_API_KEY:
        return []
    resp = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": TAVILY_API_KEY,
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        },
        timeout=15,
    )
    if resp.ok:
        return resp.json().get("results", [])
    return []


def search_duckduckgo(query: str, max_results: int = 5) -> list[dict]:
    """Fallback search using DuckDuckGo HTML scraping."""
    resp = requests.get(
        "https://html.duckduckgo.com/html/",
        params={"q": query},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15,
    )
    results = []
    if BeautifulSoup and resp.ok:
        soup = BeautifulSoup(resp.text, "html.parser")
        for r in soup.select(".result")[:max_results]:
            title_el = r.select_one(".result__a")
            snippet_el = r.select_one(".result__snippet")
            if title_el:
                results.append({
                    "title": title_el.get_text(strip=True),
                    "content": snippet_el.get_text(strip=True) if snippet_el else "",
                })
    return results


def web_search(query: str, max_results: int = 5) -> list[dict]:
    """Search the web with automatic provider fallback."""
    results = search_tavily(query, max_results)
    if results:
        print(f"  🔍 Found {len(results)} results (Tavily)")
        return results
    results = search_duckduckgo(query, max_results)
    if results:
        print(f"  🔍 Found {len(results)} results (DuckDuckGo)")
    else:
        print("  ⚠️  No web results found")
    return results


# ── LLM ─────────────────────────────────────────────────────────────────────

def ask_llm(prompt: str, model: str = "gpt-4o-mini", system: str = "") -> str:
    """Send prompt to an OpenAI-compatible LLM endpoint."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    resp = requests.post(
        f"{OPENAI_BASE_URL.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json",
        },
        json={"model": model, "messages": messages, "temperature": 0.3},
        timeout=120,
    )
    if resp.ok:
        return resp.json()["choices"][0]["message"]["content"]
    raise RuntimeError(f"LLM API error {resp.status_code}: {resp.text[:200]}")


# ── Research Pipeline ───────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a research assistant. Given web search results and a research question,
write a comprehensive, well-structured research report in Markdown format.

Rules:
- Start with a clear summary/TL;DR
- Use headers (##) to organize sections
- Include key facts, statistics, and recent developments
- Cite sources when possible
- Be thorough but concise
- End with a conclusion or key takeaways"""


def research(query: str, model: str = "gpt-4o-mini", quick: bool = False) -> str:
    """Run the full research pipeline."""
    print(f"\n🔬 Researching: {query}\n")

    # Step 1: Generate search queries
    print("📋 Step 1/3: Generating search queries...")
    search_prompt = f"Generate 3 search queries to thoroughly research: {query}. Return only the queries, one per line, no numbering."
    search_queries = ask_llm(search_prompt, model=model).strip().split("\n")
    search_queries = [q.strip().lstrip("0123456789.-) ") for q in search_queries if q.strip()]
    print(f"  ✅ Queries: {search_queries}")

    # Step 2: Search the web
    print("\n🌐 Step 2/3: Searching the web...")
    all_results = []
    for sq in search_queries[:3]:
        results = web_search(sq, max_results=3)
        all_results.extend(results)

    if not all_results:
        print("  ⚠️  Proceeding without web results...")

    # Step 3: Synthesize
    context_parts = []
    for i, r in enumerate(all_results[:8], 1):
        title = r.get("title", "Untitled")
        content = r.get("content", "")
        url = r.get("url", "")
        context_parts.append(f"[Source {i}] {title}\n{content}\nURL: {url}")

    context = "\n\n".join(context_parts) if context_parts else "No web results available."

    length_guide = "Write a brief 300-500 word summary." if quick else "Write a comprehensive 800-1500 word report with multiple sections."

    prompt = f"""Research Question: {query}

Web Search Context:
{context}

{length_guide}
Format as clean Markdown."""

    print(f"\n🤖 Step 3/3: Synthesizing with {model}...")
    report = ask_llm(prompt, model=model, system=SYSTEM_PROMPT)
    print("  ✅ Report generated!\n")

    return report


# ── History ──────────────────────────────────────────────────────────────────

def save_history(query: str, report: str) -> Path:
    """Save research to history."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_query = "".join(c if c.isalnum() or c in "- " else "" for c in query)[:50]
    filepath = HISTORY_DIR / f"{timestamp}_{safe_query.replace(' ', '_')}.md"
    content = f"# {query}\n\n*Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}*\n\n---\n\n{report}"
    filepath.write_text(content)
    return filepath


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="AI Research CLI — Research anything from your terminal",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("query", help="Research question")
    parser.add_argument("--model", "-m", default="gpt-4o-mini", help="LLM model name")
    parser.add_argument("--output", "-o", help="Save report to file")
    parser.add_argument("--quick", "-q", action="store_true", help="Quick mode (shorter report)")
    parser.add_argument("--no-search", action="store_true", help="Skip web search")
    parser.add_argument("--history", action="store_true", help="Show past research")
    args = parser.parse_args()

    if args.history:
        if not HISTORY_DIR.exists():
            print("No research history yet.")
            return
        files = sorted(HISTORY_DIR.glob("*.md"), reverse=True)[:10]
        for f in files:
            print(f"  📄 {f.stem}")
        return

    if not OPENAI_API_KEY:
        print("❌ Set OPENAI_API_KEY environment variable first.")
        sys.exit(1)

    report = research(args.query, model=args.model, quick=args.quick)

    # Print
    print("=" * 60)
    print(report)
    print("=" * 60)

    # Save to history
    hist_path = save_history(args.query, report)
    print(f"\n💾 Saved to history: {hist_path}")

    # Save to output file if specified
    if args.output:
        Path(args.output).write_text(report)
        print(f"📄 Saved to: {args.output}")


if __name__ == "__main__":
    main()
