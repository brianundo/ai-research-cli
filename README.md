<p align="center">
  <br>
  <img src="https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/License-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/PRs-Welcome-orange" alt="PRs Welcome">
  <img src="https://img.shields.io/badge/Version-2.0.0-red" alt="Version">
  <img src="https://img.shields.io/github/stars/brianundo/ai-research-cli?style=social" alt="Stars">
</p>

<h1 align="center">🔬 AI Research CLI</h1>

<p align="center">
  <strong>Multi-model AI research assistant with web search integration</strong><br>
  <em>Research anything from your terminal — powered by AI agents</em>
</p>

<p align="center">
  <a href="#-features">Features</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-installation">Installation</a> •
  <a href="#-usage">Usage</a> •
  <a href="#-configuration">Configuration</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-contributing">Contributing</a>
</p>

---

## 🎬 Demo

> **Note:** Replace this placeholder with an animated GIF showing the CLI in action.

```
$ ai-research "What are the latest breakthroughs in fusion energy?"

🔬 Researching: What are the latest breakthroughs in fusion energy?
📋 Generating search queries... ✓
🌐 Searching the web... ✓ Found 12 results
🤖 Synthesizing report... ✓

╭────────── Research Report ──────────╮
│ ## TL;DR                           │
│ Fusion energy saw major milestones │
│ in 2024-2025 with NIF achieving... │
│ ...                                │
╰────────────────────────────────────╯

⏱  Duration: 8.2s
🔍 Sources: 12
📊 Tokens: ~2,100
💰 Est. Cost: $0.0018
```

## ✨ Features

- 🔍 **Multi-Backend Search** — Tavily, DuckDuckGo, and SerpAPI with automatic fallback
- 🤖 **Multi-Model Support** — Use GPT-4o, Claude, DeepSeek, or any OpenAI-compatible model
- ⚡ **Parallel Search** — Queries execute simultaneously for maximum speed
- 📊 **Rich Terminal Output** — Beautiful colored output with progress bars and panels
- 💾 **Session History** — Save and replay past research sessions
- 🌐 **Web Interface** — Flask-based UI for non-terminal users
- 📄 **Multiple Export Formats** — Markdown, HTML, and PDF output
- 💰 **Cost Estimation** — See approximate API costs per query
- 🔄 **Smart Caching** — Avoid redundant API calls with TTL-based caching
- 💬 **Interactive Mode** — Chat follow-up questions on your research
- 🐳 **Docker Ready** — One command to deploy the web interface
- 📦 **Pip Installable** — `pip install ai-research-cli`

## 🚀 Quick Start

```bash
# Install
pip install -r requirements.txt

# Set your API key
export OPENAI_API_KEY="your-api-key"

# Research anything!
python research.py "Impact of AI on healthcare in 2025"
```

## 📦 Installation

### Option 1: Pip (Recommended)

```bash
git clone https://github.com/brianundo/ai-research-cli.git
cd ai-research-cli
pip install -e ".[all]"
```

### Option 2: Docker

```bash
git clone https://github.com/brianundo/ai-research-cli.git
cd ai-research-cli
docker build -t ai-research .
docker run -p 5000:5000 -e OPENAI_API_KEY="your-key" ai-research
```

Then open `http://localhost:5000` in your browser.

### Option 3: Manual

```bash
git clone https://github.com/brianundo/ai-research-cli.git
cd ai-research-cli
pip install -r requirements.txt
```

## 📖 Usage

### CLI Commands

```bash
# Basic research
python research.py "Future of quantum computing"

# Use a specific model
python research.py -m gpt-4o "Climate change solutions"

# Quick mode (shorter report)
python research.py -q "What is CRISPR?"

# Save to file
python research.py -o report.md "AI safety research"

# Export as HTML
python research.py -f html -o report.html "Neural networks 2025"

# Interactive chat mode
python research.py --interactive

# View research history
python research.py --history

# Replay a past session
python research.py --replay <session-file>

# Clear search cache
python research.py --cache-clear
```

### Web Interface

```bash
# Start the web server
python research_web.py

# Or with custom port
python research_web.py --port 8080

# Or via Docker
docker run -p 5000:5000 -e OPENAI_API_KEY="your-key" ai-research
```

## ⚙️ Configuration

| Variable | Description | Default | Required |
|---|---|---|---|
| `OPENAI_API_KEY` | API key for your LLM provider | — | ✅ |
| `OPENAI_BASE_URL` | OpenAI-compatible API endpoint | `https://api.openai.com/v1` | ❌ |
| `TAVILY_API_KEY` | Tavily Search API key (better results) | Falls back to DuckDuckGo | ❌ |
| `SERPAPI_KEY` | SerpAPI key (Google results) | Falls back to DuckDuckGo | ❌ |
| `RESEARCH_MODEL` | Default model name | `gpt-4o-mini` | ❌ |

### Supported Models

Any OpenAI-compatible API works. Tested with:

- `gpt-4o-mini` — Fast, affordable (default)
- `gpt-4o` — Best quality
- `gpt-3.5-turbo` — Budget option
- `claude-3-5-sonnet` — Anthropic (via proxy)
- `claude-3-haiku` — Fast Anthropic
- `deepseek-chat` — DeepSeek (very cheap)

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     AI Research CLI                      │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  ┌──────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │  CLI /   │───▶│   Research   │───▶│   Report     │  │
│  │  Web UI  │    │   Engine     │    │   Exporter   │  │
│  └──────────┘    └──────┬───────┘    └──────────────┘  │
│                         │                                │
│              ┌──────────┼──────────┐                    │
│              ▼          ▼          ▼                     │
│         ┌─────────┐ ┌────────┐ ┌─────────┐            │
│         │ Search  │ │  LLM   │ │ Search  │            │
│         │ Cache   │ │ Client │ │ Backends│            │
│         └─────────┘ └────────┘ └────┬────┘            │
│                                      │                  │
│                    ┌─────────────────┼──────────┐      │
│                    ▼                 ▼          ▼      │
│              ┌──────────┐  ┌──────────┐  ┌────────┐  │
│              │  Tavily  │  │DuckDuckGo│  │SerpAPI │  │
│              └──────────┘  └──────────┘  └────────┘  │
│                                                          │
└─────────────────────────────────────────────────────────┘

Pipeline Flow:
  1. Query → LLM generates optimized search queries
  2. Search queries → Parallel web search across backends
  3. Results → LLM synthesizes comprehensive report
  4. Report → Export to Markdown/HTML/PDF + save history
```

## 🧪 Development

```bash
# Install dev dependencies
pip install -e ".[all]"

# Run tests
pytest tests/ -v

# Run tests with coverage
pytest tests/ --cov=research --cov-report=term-missing

# Type checking
mypy research.py

# Linting
ruff check research.py research_web.py
```

## 📁 Project Structure

```
ai-research-cli/
├── research.py          # Core CLI tool with full pipeline
├── research_web.py      # Flask web interface
├── pyproject.toml       # Package configuration
├── requirements.txt     # Python dependencies
├── Dockerfile           # Docker deployment
├── README.md            # This file
├── LICENSE              # MIT License
├── .gitignore           # Git ignore rules
├── examples/            # Example outputs
│   ├── quantum_computing_report.md
│   └── sample_session.json
└── tests/               # Test suite
    ├── __init__.py
    └── test_research.py
```

## 🤝 Contributing

Contributions are welcome! Here's how:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

### Ideas for Contributions

- 🔌 New search backend integrations (Bing, Brave, etc.)
- 📊 Data visualization of search results
- 🔗 Link preview and content extraction
- 🌍 Internationalization support
- 📱 Mobile-friendly web interface
- 🧠 Memory/context across research sessions
- 📈 Research analytics dashboard

## 📊 Star History

[![Star History Chart](https://api.star-history.com/svg?repos=brianundo/ai-research-cli&type=Date)](https://star-history.com/#brianundo/ai-research-cli&Date)

## 📄 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with 🤖 by [brianundo](https://github.com/brianundo)
- Powered by AI agents (Hermes Agent + 9Router)
- Search APIs: [Tavily](https://tavily.com/), [DuckDuckGo](https://duckduckgo.com/), [SerpAPI](https://serpapi.com/)
- Terminal UI: [Rich](https://github.com/Textualize/rich)
- Web framework: [Flask](https://flask.palletsprojects.com/)

---

<p align="center">
  If you found this useful, please consider giving it a ⭐ on GitHub!
</p>
