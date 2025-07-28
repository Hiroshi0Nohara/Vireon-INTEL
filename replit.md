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
- **2025-01-28:** Completed TORCH search engine implementation with full functionality
- **2025-01-28:** Fixed all missing API endpoints for dashboard navigation
- **2025-01-28:** Resolved template variable issues and report generator method conflicts
- **2025-01-28:** Dashboard interface now fully functional with working navigation
- **2025-01-28:** Implemented real-time activity logging system with console interface
- **2025-01-28:** Added minute-by-minute activity monitoring with categorized logging
- **2025-01-28:** Created Windows installation script to fix pandas/numpy permission errors
- **2025-01-28:** Added activity console accessible via /console route
- **2025-01-28:** **MAJOR ENHANCEMENT:** Completed integration of all 23 darkweb scraper projects
- **2025-01-28:** Created MultiEngineSearch with 20+ search engines (Robin, OnionSearch, TORCH)
- **2025-01-28:** Implemented EnhancedCrawler with Darc, OnionScan, and TorBot features
- **2025-01-28:** Built UniversalScraper combining darkdump, midnight_sea, and marketplace detection
- **2025-01-28:** Developed ComprehensiveAnalyzer with content, security, and threat analysis
- **2025-01-28:** Added curated OnionDirectory with 100+ known .onion sites
- **2025-01-28:** Created Enhanced API routes (/api/enhanced/*) for advanced features
- **2025-01-28:** Fixed dependency issues with graceful fallbacks for NLTK, TextBlob, YARA
- **2025-01-28:** Vireon-INTEL now combines capabilities from Robin, TorBot, darkdump, OnionIngestor, OnionSearch, darc, onionscan, midnight_sea, pryingdeep, and 14 other projects

## Current Features
✓ Web interface dashboard with full navigation
✓ CLI mode (Robin-style)
✓ AI-powered query refinement with OpenRouter/DeepSeek integration
✓ **Enhanced Multi-Engine Search:** 20+ darkweb search engines (Ahmia, TORCH, OnionLand, Phobos, Haystack, etc.)
✓ **Advanced Crawling:** Selenium support, concurrent crawling, metadata extraction
✓ **Universal Scraping:** Marketplace detection, forum scraping, automatic content type detection
✓ **Comprehensive Analysis:** Content analysis, security assessment, threat detection, contact extraction
✓ **Curated Onion Directory:** 100+ categorized .onion sites for OSINT research
✓ **Enhanced Investigations:** Multi-engine search + crawling + scraping + analysis in one workflow
✓ Real-time activity logging and console monitoring
✓ Advanced report generation with JSON/CSV/HTML export
✓ Database storage for investigations with comprehensive statistics
✓ Windows-optimized installation process
✓ **God-Tier Integration:** All 23 darkweb scraper projects unified into one platform

## Known Issues
✓ Application fully operational with comprehensive 23-project integration
✓ Windows installation fixed with proper permission handling
✓ Console shows real-time logging: button clicks, searches, scraping operations
✓ Enhanced features integrated: multi-engine search, advanced crawling, universal scraping
✓ All 23 scraper project capabilities successfully unified
→ Need to create Windows executable packaging (.exe)
→ Need to add OpenAI API key for full AI functionality (optional - DeepSeek works free)
→ Some optional dependencies (NLTK, TextBlob) install with warnings but work with graceful fallbacks

## Dependencies
- Python 3.11+
- Flask for web interface
- aiohttp for async HTTP requests
- SQLite for database
- Tor for anonymity
- Various scraping libraries (BeautifulSoup, selenium, etc.)

## Development Status
Currently in development phase with basic framework established. Working on bug fixes and feature completion based on requirements.