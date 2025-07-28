#!/usr/bin/env python3
"""
Vireon-INTEL Core Engine
Main orchestration engine combining Robin's functionality with 30+ OSINT tools
"""

import sys
import os
import json
import argparse
import asyncio
import logging
import signal
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path

# Add project root to Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from Core.TorManager import TorManager
from Core.OnionCrawler import OnionCrawler
from Core.AiAnalyzer import AiAnalyzer
from Core.DatabaseManager import DatabaseManager
from Scrapers.TorBotScraper import TorBotScraper
from Scrapers.OnionSearchScraper import OnionSearchScraper
from Scrapers.DarkdumpScraper import DarkdumpScraper
from Scrapers.ForumScraper import ForumScraper
from Utils.ProxyRotator import ProxyRotator
from Utils.EmailExtractor import EmailExtractor
from Utils.ScreenshotCapture import ScreenshotCapture

class VireonEngine:
    """Main engine orchestrating all OSINT operations"""
    
    def __init__(self, config_path: str = None):
        self.config = self._load_config(config_path)
        self.logger = self._setup_logging()
        self.is_running = False
        self.stop_requested = False
        
        # Initialize components
        self.tor_manager = TorManager(self.config.get('tor', {}))
        self.crawler = OnionCrawler(self.config.get('crawler', {}))
        self.ai_analyzer = AiAnalyzer(self.config.get('ai', {}))
        self.db_manager = DatabaseManager(self.config.get('database', {}))
        self.proxy_rotator = ProxyRotator(self.config.get('proxy', {}))
        self.email_extractor = EmailExtractor()
        self.screenshot_capture = ScreenshotCapture(self.config.get('screenshots', {}))
        
        # Initialize scrapers
        self.scrapers = {
            'torbot': TorBotScraper(self.config.get('scrapers', {}).get('torbot', {})),
            'onionsearch': OnionSearchScraper(self.config.get('scrapers', {}).get('onionsearch', {})),
            'darkdump': DarkdumpScraper(self.config.get('scrapers', {}).get('darkdump', {})),
            'forum': ForumScraper(self.config.get('scrapers', {}).get('forum', {}))
        }
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _load_config(self, config_path: str = None) -> Dict[str, Any]:
        """Load configuration from file"""
        if config_path is None:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'Config', 'default_config.json')
        
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            self.logger.warning(f"Config file not found: {config_path}, using defaults")
            return self._get_default_config()
        except json.JSONDecodeError as e:
            self.logger.error(f"Invalid JSON in config file: {e}")
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Get default configuration"""
        return {
            "tor": {
                "socks_port": 9050,
                "control_port": 9051,
                "auto_start": True
            },
            "crawler": {
                "max_threads": 5,
                "max_depth": 3,
                "max_pages": 1000,
                "request_delay": 1.0,
                "timeout": 30
            },
            "ai": {
                "provider": "openrouter",
                "base_url": "https://openrouter.ai/api/v1",
                "model": "deepseek/deepseek-r1-0528:free",
                "api_key": os.getenv("OPENROUTER_API_KEY", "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"),
                "max_tokens": 4000,
                "temperature": 0.7
            },
            "database": {
                "path": "Database/vireon.db",
                "auto_backup": True
            },
            "scrapers": {
                "torbot": {"enabled": True},
                "onionsearch": {"enabled": True},
                "darkdump": {"enabled": True},
                "forum": {"enabled": True}
            }
        }
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging configuration"""
        log_dir = os.path.join(os.path.dirname(__file__), '..', 'Logs')
        os.makedirs(log_dir, exist_ok=True)
        
        log_file = os.path.join(log_dir, f'vireon_engine_{datetime.now().strftime("%Y%m%d")}.log')
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        
        return logging.getLogger('VireonEngine')
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.stop_requested = True
    
    async def initialize(self) -> bool:
        """Initialize all components"""
        try:
            self.logger.info("Initializing Vireon-INTEL Engine...")
            
            # Initialize database
            await self.db_manager.initialize()
            
            # Start Tor if configured
            if self.config.get('tor', {}).get('auto_start', True):
                await self.tor_manager.start()
            
            # Initialize scrapers
            for name, scraper in self.scrapers.items():
                if self.config.get('scrapers', {}).get(name, {}).get('enabled', True):
                    await scraper.initialize()
            
            self.logger.info("Engine initialized successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize engine: {e}")
            return False
    
    async def investigate_target(self, target: str, search_type: str = "deep_crawl", 
                               **kwargs) -> List[Dict[str, Any]]:
        """Main investigation entry point"""
        self.logger.info(f"Starting investigation: {target} (type: {search_type})")
        self.is_running = True
        results = []
        
        try:
            # Prepare investigation parameters
            params = {
                'target': target,
                'search_type': search_type,
                'max_depth': kwargs.get('max_depth', self.config['crawler']['max_depth']),
                'max_pages': kwargs.get('max_pages', self.config['crawler']['max_pages']),
                'extract_emails': kwargs.get('extract_emails', True),
                'take_screenshots': kwargs.get('take_screenshots', False),
                'keywords': kwargs.get('keywords', [])
            }
            
            # Route to appropriate investigation method
            if search_type == "deep_crawl":
                results = await self._deep_crawl_investigation(params)
            elif search_type == "quick_search":
                results = await self._quick_search_investigation(params)
            elif search_type == "forum_analysis":
                results = await self._forum_analysis_investigation(params)
            elif search_type == "market_research":
                results = await self._market_research_investigation(params)
            elif search_type == "email_mining":
                results = await self._email_mining_investigation(params)
            elif search_type == "link_discovery":
                results = await self._link_discovery_investigation(params)
            else:
                results = await self._comprehensive_investigation(params)
            
            # Save results to database
            for result in results:
                await self.db_manager.save_result(result)
                # Output result as JSON for C# frontend
                print(json.dumps(result))
                sys.stdout.flush()
            
            self.logger.info(f"Investigation completed: {len(results)} results found")
            
        except Exception as e:
            self.logger.error(f"Investigation failed: {e}")
            error_result = {
                'url': target,
                'title': 'Investigation Error',
                'description': str(e),
                'timestamp': datetime.now().isoformat(),
                'is_active': False,
                'response_code': 0,
                'source': 'VireonEngine',
                'emails': [],
                'links': [],
                'keywords': []
            }
            results.append(error_result)
            print(json.dumps(error_result))
        
        finally:
            self.is_running = False
        
        return results
    
    async def _deep_crawl_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Deep crawling investigation using multiple scrapers"""
        results = []
        
        # Use OnionCrawler for comprehensive crawling
        crawler_results = await self.crawler.crawl_target(
            params['target'], 
            max_depth=params['max_depth'],
            max_pages=params['max_pages']
        )
        results.extend(crawler_results)
        
        # Enhance with TorBot scraper
        if 'torbot' in self.scrapers and not self.stop_requested:
            torbot_results = await self.scrapers['torbot'].scrape_target(params['target'])
            results.extend(torbot_results)
        
        # Extract emails if requested
        if params['extract_emails']:
            for result in results:
                if result.get('content'):
                    emails = self.email_extractor.extract_emails(result['content'])
                    result['emails'] = emails
        
        # Take screenshots if requested
        if params['take_screenshots']:
            for result in results:
                if result.get('url') and result.get('is_active'):
                    screenshot_path = await self.screenshot_capture.capture_url(result['url'])
                    if screenshot_path:
                        result['screenshot_path'] = screenshot_path
        
        return results
    
    async def _quick_search_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Quick search using search engines"""
        results = []
        
        # Use OnionSearch scraper for quick results
        if 'onionsearch' in self.scrapers:
            search_results = await self.scrapers['onionsearch'].search_keywords(params['target'])
            results.extend(search_results)
        
        # Use Darkdump for additional search results
        if 'darkdump' in self.scrapers and not self.stop_requested:
            darkdump_results = await self.scrapers['darkdump'].search_ahmia(params['target'])
            results.extend(darkdump_results)
        
        return results
    
    async def _forum_analysis_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Forum-specific analysis"""
        results = []
        
        if 'forum' in self.scrapers:
            forum_results = await self.scrapers['forum'].analyze_forums(
                params['target'], 
                keywords=params.get('keywords', [])
            )
            results.extend(forum_results)
        
        return results
    
    async def _market_research_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Marketplace research investigation"""
        results = []
        
        # Use specialized marketplace scrapers
        market_keywords = ['market', 'shop', 'vendor', 'product', 'bitcoin', 'crypto']
        enhanced_keywords = params.get('keywords', []) + market_keywords
        
        # Search for marketplace-related content
        search_results = await self._quick_search_investigation({
            **params,
            'keywords': enhanced_keywords
        })
        results.extend(search_results)
        
        return results
    
    async def _email_mining_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Email extraction focused investigation"""
        results = []
        
        # First get basic results
        basic_results = await self._quick_search_investigation(params)
        
        # Enhanced email extraction
        for result in basic_results:
            if result.get('content'):
                emails = self.email_extractor.extract_emails(result['content'])
                result['emails'] = emails
                
                # Additional analysis for email patterns
                email_analysis = self.email_extractor.analyze_email_patterns(emails)
                result['email_analysis'] = email_analysis
        
        results.extend(basic_results)
        return results
    
    async def _link_discovery_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Link discovery and verification"""
        results = []
        
        # Use crawler for link discovery
        crawler_results = await self.crawler.discover_links(
            params['target'],
            max_depth=2  # Shallow depth for link discovery
        )
        
        # Verify each link
        for result in crawler_results:
            verified = await self.crawler.verify_link(result['url'])
            result['is_active'] = verified
            result['verification_timestamp'] = datetime.now().isoformat()
        
        results.extend(crawler_results)
        return results
    
    async def _comprehensive_investigation(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Comprehensive investigation using all available tools"""
        results = []
        
        # Run all investigation types
        investigations = [
            self._quick_search_investigation(params),
            self._deep_crawl_investigation(params),
            self._forum_analysis_investigation(params)
        ]
        
        # Execute investigations concurrently
        for investigation in investigations:
            if not self.stop_requested:
                investigation_results = await investigation
                results.extend(investigation_results)
        
        # Deduplicate results
        seen_urls = set()
        unique_results = []
        for result in results:
            if result['url'] not in seen_urls:
                seen_urls.add(result['url'])
                unique_results.append(result)
        
        return unique_results
    
    async def analyze_results_with_ai(self, results: List[Dict[str, Any]]) -> str:
        """Analyze results using AI"""
        try:
            analysis = await self.ai_analyzer.analyze_investigation_results(results)
            return analysis
        except Exception as e:
            self.logger.error(f"AI analysis failed: {e}")
            return f"AI analysis failed: {str(e)}"
    
    async def shutdown(self):
        """Clean shutdown of all components"""
        self.logger.info("Shutting down Vireon-INTEL Engine...")
        self.stop_requested = True
        
        # Stop scrapers
        for scraper in self.scrapers.values():
            await scraper.shutdown()
        
        # Stop Tor
        await self.tor_manager.stop()
        
        # Close database connections
        await self.db_manager.close()
        
        self.logger.info("Engine shutdown complete")

async def main():
    """Main entry point for CLI usage"""
    parser = argparse.ArgumentParser(description='Vireon-INTEL Dark Web OSINT Engine')
    parser.add_argument('--target', '-t', required=True, help='Target URL, domain, or keyword')
    parser.add_argument('--search-type', '-s', default='deep_crawl',
                       choices=['deep_crawl', 'quick_search', 'forum_analysis', 'market_research', 
                               'email_mining', 'link_discovery', 'comprehensive'],
                       help='Type of investigation to perform')
    parser.add_argument('--max-depth', '-d', type=int, default=3, help='Maximum crawl depth')
    parser.add_argument('--max-pages', '-p', type=int, default=1000, help='Maximum pages to crawl')
    parser.add_argument('--extract-emails', action='store_true', help='Extract email addresses')
    parser.add_argument('--take-screenshots', action='store_true', help='Take screenshots')
    parser.add_argument('--keywords', '-k', nargs='+', default=[], help='Additional keywords to search for')
    parser.add_argument('--config', '-c', help='Path to configuration file')
    parser.add_argument('--ai-analysis', action='store_true', help='Perform AI analysis of results')
    
    args = parser.parse_args()
    
    # Initialize engine
    engine = VireonEngine(args.config)
    
    try:
        # Initialize components
        if not await engine.initialize():
            sys.exit(1)
        
        # Run investigation
        results = await engine.investigate_target(
            target=args.target,
            search_type=args.search_type,
            max_depth=args.max_depth,
            max_pages=args.max_pages,
            extract_emails=args.extract_emails,
            take_screenshots=args.take_screenshots,
            keywords=args.keywords
        )
        
        # AI analysis if requested
        if args.ai_analysis and results:
            analysis = await engine.analyze_results_with_ai(results)
            print("\n" + "="*50)
            print("AI ANALYSIS:")
            print("="*50)
            print(analysis)
        
        print(f"\nInvestigation complete: {len(results)} results found")
        
    except KeyboardInterrupt:
        print("\nInvestigation interrupted by user")
    except Exception as e:
        print(f"Investigation failed: {e}")
        sys.exit(1)
    finally:
        await engine.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
