#!/usr/bin/env python3
"""
Tests for AI Research CLI.

Run with: pytest tests/ -v
"""

import json
import os
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from research import (
    Config,
    SearchResult,
    ResearchSession,
    SearchCache,
    LLMClient,
    ReportExporter,
    ResearchEngine,
    list_history,
    build_parser,
    __version__,
)


# ── Config Tests ─────────────────────────────────────────────────────────────

class TestConfig:
    """Tests for the Config dataclass."""

    def test_default_values(self) -> None:
        config = Config()
        assert config.openai_api_key == ""
        assert config.openai_base_url == "https://api.openai.com/v1"
        assert config.default_model == "gpt-4o-mini"
        assert config.max_search_results == 5
        assert config.parallel_workers == 4

    def test_from_env(self) -> None:
        with patch.dict(os.environ, {
            "OPENAI_API_KEY": "test-key",
            "OPENAI_BASE_URL": "https://custom.api.com/v1",
            "TAVILY_API_KEY": "tavily-key",
            "RESEARCH_MODEL": "gpt-4o",
        }):
            config = Config.from_env()
            assert config.openai_api_key == "test-key"
            assert config.openai_base_url == "https://custom.api.com/v1"
            assert config.tavily_api_key == "tavily-key"
            assert config.default_model == "gpt-4o"

    def test_get_cost_estimate(self) -> None:
        config = Config()
        costs = config.get_cost_estimate("gpt-4o-mini")
        assert "input" in costs
        assert "output" in costs
        assert costs["input"] > 0

    def test_get_cost_estimate_unknown_model(self) -> None:
        config = Config()
        costs = config.get_cost_estimate("unknown-model")
        # Should fall back to default
        assert costs == config.get_cost_estimate("default")


# ── SearchResult Tests ──────────────────────────────────────────────────────

class TestSearchResult:
    """Tests for the SearchResult dataclass."""

    def test_creation(self) -> None:
        result = SearchResult(
            title="Test Title",
            content="Test content",
            url="https://example.com",
            source="tavily",
        )
        assert result.title == "Test Title"
        assert result.content == "Test content"
        assert result.url == "https://example.com"

    def test_to_context_string(self) -> None:
        result = SearchResult(
            title="Test Title",
            content="Test content here",
            url="https://example.com",
            source="tavily",
        )
        context = result.to_context_string(1)
        assert "[Source 1]" in context
        assert "Test Title" in context
        assert "https://example.com" in context
        assert "Test content here" in context

    def test_empty_content(self) -> None:
        result = SearchResult(title="Title", content="", source="test")
        context = result.to_context_string(5)
        assert "[Source 5]" in context
        assert "Title" in context


# ── ResearchSession Tests ───────────────────────────────────────────────────

class TestResearchSession:
    """Tests for the ResearchSession dataclass."""

    def test_creation(self) -> None:
        session = ResearchSession(query="test query", model="gpt-4o-mini")
        assert session.query == "test query"
        assert session.model == "gpt-4o-mini"
        assert session.timestamp != ""
        assert session.results == []

    def test_to_dict(self) -> None:
        session = ResearchSession(
            query="test",
            model="gpt-4o",
            report="Test report",
            tokens_used=100,
        )
        d = session.to_dict()
        assert d["query"] == "test"
        assert d["model"] == "gpt-4o"
        assert d["report"] == "Test report"

    def test_from_dict(self) -> None:
        data = {
            "query": "test query",
            "model": "gpt-4o-mini",
            "timestamp": "2024-01-01T00:00:00",
            "results": [
                {"title": "Result 1", "content": "Content 1", "url": "", "score": 0.5, "source": "tavily"},
            ],
            "report": "Test report",
        }
        session = ResearchSession.from_dict(data)
        assert session.query == "test query"
        assert len(session.results) == 1
        assert session.results[0].title == "Result 1"


# ── SearchCache Tests ───────────────────────────────────────────────────────

class TestSearchCache:
    """Tests for the SearchCache class."""

    def test_set_and_get(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = SearchCache(Path(tmpdir), ttl=3600)
            results = [
                SearchResult(title="Test", content="Content", url="https://example.com", source="test"),
            ]
            cache.set("test query", results)

            retrieved = cache.get("test query")
            assert retrieved is not None
            assert len(retrieved) == 1
            assert retrieved[0].title == "Test"

    def test_cache_miss(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = SearchCache(Path(tmpdir), ttl=3600)
            result = cache.get("nonexistent query")
            assert result is None

    def test_cache_expired(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = SearchCache(Path(tmpdir), ttl=0)  # Instant expiry
            results = [SearchResult(title="Test", content="Content", source="test")]
            cache.set("test query", results)

            time.sleep(0.01)
            result = cache.get("test query")
            assert result is None

    def test_clear(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = SearchCache(Path(tmpdir), ttl=3600)
            results = [SearchResult(title="Test", content="Content", source="test")]
            cache.set("query1", results)
            cache.set("query2", results)

            count = cache.clear()
            assert count == 2
            assert cache.get("query1") is None


# ── ReportExporter Tests ────────────────────────────────────────────────────

class TestReportExporter:
    """Tests for the ReportExporter class."""

    def test_to_markdown(self) -> None:
        report = "## Summary\n\nThis is a test report."
        md = ReportExporter.to_markdown(report, "Test Query", {"model": "gpt-4o"})
        assert "# Test Query" in md
        assert "gpt-4o" in md
        assert "## Summary" in md

    def test_to_markdown_no_metadata(self) -> None:
        report = "Test content"
        md = ReportExporter.to_markdown(report, "Query")
        assert "# Query" in md
        assert "Test content" in md

    def test_to_html(self) -> None:
        report = "## Summary\n\n**Bold text** and `code`."
        html = ReportExporter.to_html(report, "Test Query")
        assert "<html" in html
        assert "Test Query" in html
        assert "<!DOCTYPE html>" in html


# ── Parser Tests ─────────────────────────────────────────────────────────────

class TestParser:
    """Tests for the CLI argument parser."""

    def test_basic_query(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["test query"])
        assert args.query == "test query"
        assert args.quick is False
        assert args.model is None

    def test_all_options(self) -> None:
        parser = build_parser()
        args = parser.parse_args([
            "test query",
            "--model", "gpt-4o",
            "--output", "report.md",
            "--format", "html",
            "--quick",
            "--verbose",
        ])
        assert args.query == "test query"
        assert args.model == "gpt-4o"
        assert args.output == "report.md"
        assert args.format == "html"
        assert args.quick is True
        assert args.verbose is True

    def test_history_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--history"])
        assert args.history is True
        assert args.query is None

    def test_interactive_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--interactive"])
        assert args.interactive is True

    def test_version_flag(self) -> None:
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--version"])
        assert exc_info.value.code == 0


# ── Version Tests ────────────────────────────────────────────────────────────

class TestVersion:
    """Basic sanity checks."""

    def test_version_string(self) -> None:
        assert isinstance(__version__, str)
        parts = __version__.split(".")
        assert len(parts) == 3
        assert all(p.isdigit() for p in parts)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
