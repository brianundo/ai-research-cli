# 🔬 AI Research CLI

A multi-model AI research assistant that automatically searches the web, gathers context, and generates comprehensive research reports — all from your terminal.

## ✨ Features

- 🌐 **Auto Web Search** — Automatically searches the web for context before answering
- 🤖 **Multi-Model Support** — Route to different AI models via OpenAI-compatible API
- 📄 **Markdown Reports** — Generates clean, structured research reports
- 💾 **History** — Saves past research sessions
- ⚡ **Fast** — Parallel search + AI synthesis

## 🚀 Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Set your API endpoint (OpenAI-compatible)
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"

# Run research
python research.py "What are the latest advances in quantum computing?"
```

## 📖 Usage

```bash
# Basic research
python research.py "Impact of AI on Southeast Asian economies"

# Use a specific model
python research.py --model "claude-sonnet-4.6" "Climate change policies in Indonesia"

# Save report to file
python research.py --output report.md "Future of renewable energy in 2030"

# Quick mode (shorter report)
python research.py --quick "What is quantum entanglement?"
```

## 🏗️ How It Works

1. **Search Phase** — Takes your query and performs web searches for relevant context
2. **Context Assembly** — Extracts and summarizes key information from search results
3. **Synthesis Phase** — Sends enriched context to an LLM for comprehensive analysis
4. **Report Generation** — Formats the output as a clean Markdown report

## ⚙️ Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | API key for LLM provider | Required |
| `OPENAI_BASE_URL` | API base URL (OpenAI-compatible) | `https://api.openai.com/v1` |
| `SEARCH_API_KEY` | Tavily Search API key (optional) | Falls back to DuckDuckGo |

## 📋 Requirements

- Python 3.9+
- `requests`
- `beautifulsoup4`

## 📄 License

MIT

---

Built with 🤖 by [brianundo](https://github.com/brianundo) using AI agents (Hermes Agent + 9Router)
