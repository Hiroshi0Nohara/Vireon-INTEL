# Vireon-INTEL: AI-Powered Dark Web OSINT Tool Suite

## Project Overview
A comprehensive Windows desktop application combining 30+ dark web OSINT tools into one AI-powered interface with Robin as the foundation. The application provides both web interface and CLI modes for dark web intelligence gathering.

**Target System:** Windows 8.1 with i5 2-core 2-thread 3rd gen CPU, 8GB RAM
**Goal:** One product combining 30+ separate OSINT tools into a single application

## Architecture
- **Backend:** Python Flask application with async capabilities
- **Frontend:** HTML/CSS/JavaScript web interface
- **Database:** SQLite for data storage
- **Core Components:**
  - AI Client with OpenRouter integration (DeepSeek R1-0528:free)
  - Tor Manager for anonymity
  - Multiple search engines (Ahmia, TORCH)
  - Various crawlers (TorBot, OnionCrawler, ForumScraper)
  - Analyzers for metadata, email extraction, link verification
  - Report generation and screenshot capture

## User Preferences
- Target deployment: One-click install and run executable for Windows 8.1
- Custom AI API configuration via UI settings page
- Integration of all Robin features plus 30+ additional tools
- Educational and lawful investigative purposes only

## Current Features
✓ Web interface dashboard
✓ CLI mode (Robin-style)
✓ AI-powered query refinement
✓ Multiple search engine support
✓ Concurrent crawling capabilities
✓ Metadata and email extraction
✓ Report generation
✓ Screenshot capture
✓ Database storage for investigations

## Recent Changes
- **2025-01-28:** Initial project setup with Flask application and core modules
- **2025-01-28:** Added AI client integration with OpenRouter
- **2025-01-28:** Implemented database schema for investigations and results
- **2025-01-28:** Fixed major LSP errors and created missing analyzer modules
- **2025-01-28:** Created comprehensive crawler implementations (TorBot, OnionCrawler, ForumScraper)
- **2025-01-28:** Added email extraction and link verification modules
- **2025-01-28:** Set up Flask server workflow on port 5000

## Known Issues
→ Need to implement remaining search engines (TORCH integration needs completion)
→ Need to complete all 30 tool features from attached requirements
→ Need to create Windows executable packaging
→ Need to add custom AI API configuration UI
→ Some LSP diagnostics remain in metadata_extractor.py and other modules

## Dependencies
- Python 3.11+
- Flask for web interface
- aiohttp for async HTTP requests
- SQLite for database
- Tor for anonymity
- Various scraping libraries (BeautifulSoup, selenium, etc.)

## Development Status
Currently in development phase with basic framework established. Working on bug fixes and feature completion based on requirements.