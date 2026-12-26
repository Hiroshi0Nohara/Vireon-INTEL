
# Vireon-INTEL 🕵️‍♂️

**AI-Powered Dark Web OSINT Tool Suite**

A comprehensive Open Source Intelligence (OSINT) platform combining 30+ integrated tools with advanced AI analysis capabilities for dark web investigations. Built on the foundation of Robin by Apurv Singh Gautam with extensive enhancements.

![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-green.svg)
![License](https://img.shields.io/badge/license-MIT-orange.svg)
![Status](https://img.shields.io/badge/status-Active-brightgreen.svg)

## ⚠️ IMPORTANT DISCLAIMER

**FOR EDUCATIONAL AND LAWFUL INVESTIGATIVE PURPOSES ONLY**

This tool is designed for:
- Academic research
- Cybersecurity professionals
- Law enforcement investigations
- Authorized penetration testing
- Legal OSINT gathering

Users must comply with all applicable laws and regulations. The developers are not responsible for misuse.

## 🚀 Features

### Deep-Research Engine ("Perplexity for the onion web")
Ask a natural-language question and Vireon-INTEL produces a synthesized, **cited
answer** — the literal Perplexity experience for the onion web:

1. **Classify** the query (dark-web / forum / general) + standalone follow-up.
2. **Gather evidence** across offline FTS index, seed directory, Ahmia, and
   multi-engine dark-web search.
3. **Deep-crawl** JS-heavy/anti-bot pages with a browser-use-style rendered agent.
4. **Extract dense facts** (Perplexica "extracted_facts" technique).
5. **Re-rank** results by relevance (embedding cosine similarity).
6. **Synthesize** a cited answer with inline `[n]` citations, streamed live (SSE).

This fuses techniques ported from **scira**, **Perplexica**, **browser-use**, and
**cua** into one core pipeline (no separate tools/services). Endpoints:
`POST /api/research`, `POST /api/research/stream` (SSE), `GET /api/research/engines`.
UI: **Deep Research** section.

### Core Capabilities
- **AI-Powered Analysis**: Advanced LLM integration for intelligent query refinement and result analysis
- **Multi-Engine Search**: Ahmia, TORCH, and custom search engines
- **Tor Integration**: Built-in Tor management with identity rotation
- **Comprehensive Crawling**: TorBot, OnionCrawler, and specialized forum scrapers
- **Advanced Analytics**: Metadata extraction, email discovery, link verification
- **Automated Reporting**: PDF, JSON, and HTML report generation
- **Screenshot Capture**: Visual documentation of dark web sites
- **Real-time Monitoring**: Keyword alerts and continuous monitoring

### AI Integration
- **OpenRouter**: DeepSeek R1, GPT-4, Claude 3.5 Sonnet
- **OpenAI**: GPT-4o, GPT-4 Turbo
- **Anthropic**: Claude 3.5 Sonnet, Claude 3 Opus
- **Google**: Gemini 2.0 Flash, Gemini Pro
- **Local Models**: Support for local LLM deployment

### Search Engines
- **Ahmia**: Tor hidden service search
- **TORCH**: Deep web search engine
- **Custom Scrapers**: Specialized forum and marketplace scrapers

### Analysis Tools
- **Metadata Extractor**: Page metadata, SEO data, technical information
- **Email Extractor**: Email addresses and contact information
- **Link Verifier**: Active/inactive link verification
- **Forum Scraper**: Specialized forum content extraction
- **Screenshot Capture**: Visual documentation

## 🛠️ Installation

### Prerequisites
- Python 3.11+
- Tor Browser or standalone Tor
- Git

### Quick Start on Replit
1. Fork this repository on Replit
2. Install dependencies (automatic)
3. Configure API keys in Secrets
4. Run the application

### Local Installation
```bash
# Clone repository
git clone https://github.com/yourusername/vireon-intel.git
cd vireon-intel

# Install dependencies
pip install -r requirements.txt

# Install Tor (Ubuntu/Debian)
sudo apt-get install tor

# Install Tor (macOS)
brew install tor

# Install Tor (Windows)
# Download from https://www.torproject.org/
```

### Configuration
1. **API Keys** (Required for AI features):
   ```bash
   export OPENROUTER_API_KEY="your-openrouter-key"
   export OPENAI_API_KEY="your-openai-key"
   export ANTHROPIC_API_KEY="your-anthropic-key"
   export GOOGLE_API_KEY="your-google-key"
   ```

2. **Tor Configuration**:
   ```bash
   export TOR_PROXY_HOST="127.0.0.1"
   export TOR_PROXY_PORT="9050"
   export TOR_CONTROL_PORT="9051"
   ```

## 🎯 Usage

### Web Interface
```bash
python main.py
# Access at http://localhost:5000
```

### CLI Mode (Robin-style)
```bash
# Basic search
python main.py --cli --query "bitcoin marketplace"

# Advanced search with custom model
python main.py --cli --query "dark web forums" --model "openai/gpt-4o" --threads 10

# Generate report
python main.py --cli --query "cybercrime forums" --output "investigation_report"
```

### Command Line Options
```
Options:
  --port, -p          Port to run web interface (default: 5000)
  --host              Host to bind to (default: 0.0.0.0)
  --debug             Enable debug mode
  --cli               Run in CLI mode
  --query, -q         Search query for CLI mode
  --model, -m         AI model to use
  --threads, -t       Number of concurrent threads (default: 5)
  --output, -o        Output filename for reports
```

## 📊 API Endpoints

### Investigation Management
- `POST /api/investigate` - Start new investigation
- `GET /api/investigations` - List all investigations
- `GET /api/investigations/{id}` - Get investigation details
- `GET /api/investigations/{id}/report` - Download report

### AI Configuration
- `GET /api/ai/models` - List available AI models
- `GET /api/ai/config` - Get AI configuration
- `POST /api/ai/config` - Update AI configuration

### System Status
- `GET /api/status` - System status
- `GET /api/tor/status` - Tor connection status
- `POST /api/tor/new-identity` - Request new Tor identity

## 🏗️ Architecture

```
vireon-intel/
├── core/                   # Core functionality
│   ├── ai_client.py       # AI integration
│   ├── tor_manager.py     # Tor management
│   ├── analyzers/         # Analysis tools
│   ├── crawlers/          # Web crawlers
│   └── search/            # Search engines
├── utils/                 # Utilities
│   ├── database.py        # Database operations
│   ├── report_generator.py# Report generation
│   └── screenshot_capture.py # Screenshot functionality
├── static/                # Web assets
├── templates/             # HTML templates
├── app.py                 # Flask application
├── main.py               # Main entry point
├── config.py             # Configuration
└── models.py             # Data models
```

## 🤖 AI Models

### Supported Providers
- **OpenRouter**: Access to multiple models via single API
- **OpenAI**: GPT-4o, GPT-4 Turbo, GPT-3.5 Turbo
- **Anthropic**: Claude 3.5 Sonnet, Claude 3 Opus
- **Google**: Gemini 2.0 Flash, Gemini Pro

### Default Configuration
```python
DEFAULT_AI_MODEL = 'deepseek/deepseek-r1-0528:free'
DEFAULT_AI_PROVIDER = 'openrouter'
DEFAULT_BASE_URL = 'https://openrouter.ai/api/v1'
```

## 🔒 Security Features

- **Tor Integration**: All dark web requests through Tor
- **Identity Rotation**: Automatic Tor identity changes
- **Rate Limiting**: Configurable request throttling
- **Secure Storage**: Encrypted API key storage
- **CORS Protection**: Cross-origin request protection
- **Input Validation**: Comprehensive input sanitization

## 📈 Monitoring & Logging

- **Real-time Logs**: Comprehensive logging system
- **Performance Metrics**: Request timing and success rates
- **Error Tracking**: Detailed error reporting
- **Investigation History**: Complete audit trail

## ✅ Gold Master Verification (2026-12-26)

The Dec-2026 gold-master blueprint (`docs/blueprint/vireon_gold_master_2027.md`,
original Jan-2026 text preserved alongside) is enforced by execution, not prose:

```bash
python verify_gold_master.py   # compile gate + 12 deterministic blueprint gates (offline mock ecosystem) — exit 0 iff all PASS
python -m pytest tests -q      # full regression suite, includes the harness
python verify_install.py       # install smoke checks
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Guidelines
- Follow PEP 8 style guide
- Add comprehensive tests
- Update documentation
- Ensure security best practices

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## ⚡ Performance

- **Concurrent Processing**: Multi-threaded crawling
- **Async Operations**: Non-blocking I/O operations
- **Caching**: Intelligent result caching
- **Resource Management**: Memory and connection pooling

## 🔧 Configuration Options

### Environment Variables
```bash
# Application
SECRET_KEY=your-secret-key
DEBUG=false

# Database
DATABASE_PATH=data/vireon_intel.db

# AI APIs
OPENROUTER_API_KEY=your-key
OPENAI_API_KEY=your-key
ANTHROPIC_API_KEY=your-key
GOOGLE_API_KEY=your-key

# Tor Configuration
TOR_PROXY_HOST=127.0.0.1
TOR_PROXY_PORT=9050
TOR_CONTROL_PORT=9051

# Crawling Settings
DEFAULT_THREADS=5
REQUEST_TIMEOUT=30
MAX_RETRIES=3
DELAY_BETWEEN_REQUESTS=1.0
```

## 📚 Documentation

- [Installation Guide](docs/installation.md)
- [User Manual](docs/user-guide.md)
- [API Documentation](docs/api.md)
- [Developer Guide](docs/development.md)
- [Security Guidelines](docs/security.md)

## 🆘 Support

- **Issues**: [GitHub Issues](https://github.com/yourusername/vireon-intel/issues)
- **Discussions**: [GitHub Discussions](https://github.com/yourusername/vireon-intel/discussions)
- **Wiki**: [Project Wiki](https://github.com/yourusername/vireon-intel/wiki)

## 🏆 Acknowledgments

- **Robin OSINT Tool** by Apurv Singh Gautam - Original foundation
- **Tor Project** - Anonymous network infrastructure
- **OpenRouter** - AI model access platform
- **Dark Web Research Community** - Ongoing research and tools

## 📊 Statistics

- **30+ Integrated Tools**
- **5+ AI Providers Supported**
- **10+ Search Engines**
- **Multi-format Reporting**
- **Real-time Analysis**

---

**Remember**: This tool is for educational and authorized investigative purposes only. Always comply with applicable laws and ethical guidelines.

Made with ❤️ for the cybersecurity and research community.
