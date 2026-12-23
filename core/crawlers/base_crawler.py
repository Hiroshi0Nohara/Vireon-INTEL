"""
Base crawler class for all OSINT crawlers
"""

import asyncio
import aiohttp
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
import time
import random
from datetime import datetime

from config import Config
from core.tor_manager import TorManager

class BaseCrawler(ABC):
    """Base class for all crawlers"""
    
    def __init__(self, tor_manager: Optional[TorManager] = None):
        self.config = Config()
        self.tor_manager = tor_manager or TorManager()
        self.session = None
        self.results = []
        self.visited_urls = set()
        self.failed_urls = set()
        
        # Rate limiting
        self.last_request_time = 0
        self.min_delay = self.config.DELAY_BETWEEN_REQUESTS
        
        # Retry settings
        self.max_retries = self.config.MAX_RETRIES
        
    async def get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session"""
        if self.session is None or self.session.closed:
            connector = aiohttp.TCPConnector(
                limit=self.config.DEFAULT_THREADS,
                limit_per_host=2,
                ttl_dns_cache=300,
                ssl=False  # Often needed for .onion sites
            )
            
            timeout = aiohttp.ClientTimeout(
                total=self.config.REQUEST_TIMEOUT,
                connect=10
            )
            
            # Random user agent
            user_agent = random.choice(self.config.USER_AGENTS)
            
            headers = {
                'User-Agent': user_agent,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive'
            }
            
            self.session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers=headers
            )
        
        return self.session
    
    async def close_session(self):
        """Close HTTP session"""
        if self.session:
            await self.session.close()
            self.session = None
    
    async def rate_limit(self):
        """Implement rate limiting (cross-verified adaptive pacing, midnight_sea)."""
        # Random delay within an adaptive window (not a fixed interval) so the
        # request cadence is not machine-gun regular.
        try:
            from core.crawlers.pacing import get_pacer
            return await get_pacer(min_delay=self.min_delay).pace()
        except Exception:
            elapsed = time.time() - self.last_request_time
            if elapsed < self.min_delay:
                await asyncio.sleep(self.min_delay - elapsed)
        self.last_request_time = time.time()
    
    async def fetch_page(self, url: str, retries: int = 0) -> Optional[Dict[str, Any]]:
        """
        Fetch a webpage with error handling and retries
        """
        if url in self.visited_urls or url in self.failed_urls:
            return None
        
        await self.rate_limit()
        
        try:
            # Use Tor manager if available
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url)
            
            async with response:
                if response.status == 200:
                    content = await response.text()
                    self.visited_urls.add(url)
                    
                    return {
                        'url': url,
                        'status_code': response.status,
                        'content': content,
                        'headers': dict(response.headers),
                        'fetched_at': datetime.utcnow()
                    }
                else:
                    print(f"HTTP {response.status} for {url}")
                    if retries < self.max_retries:
                        await asyncio.sleep(2 ** retries)  # Exponential backoff
                        return await self.fetch_page(url, retries + 1)
                    else:
                        self.failed_urls.add(url)
                        return None
                    
        except asyncio.TimeoutError:
            print(f"Timeout fetching {url}")
            if retries < self.max_retries:
                await asyncio.sleep(2 ** retries)
                return await self.fetch_page(url, retries + 1)
            else:
                self.failed_urls.add(url)
                return None
                
        except Exception as e:
            print(f"Error fetching {url}: {e}")
            if retries < self.max_retries:
                await asyncio.sleep(2 ** retries)
                return await self.fetch_page(url, retries + 1)
            else:
                self.failed_urls.add(url)
                return None
    
    def is_onion_url(self, url: str) -> bool:
        """Check if URL is a .onion address"""
        parsed = urlparse(url)
        return parsed.hostname and parsed.hostname.endswith('.onion')
    
    def clean_url(self, url: str, base_url: str = '') -> str:
        """Clean and normalize URL"""
        if not url:
            return ''
        
        # Remove fragments and clean whitespace
        url = url.split('#')[0].strip()
        
        # Handle relative URLs
        if url.startswith('/') and base_url:
            url = urljoin(base_url, url)
        elif not url.startswith(('http://', 'https://')):
            if base_url:
                url = urljoin(base_url, url)
            else:
                return ''
        
        return url
    
    def extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            return parsed.netloc
        except:
            return ''
    
    @abstractmethod
    async def crawl(self, url: str, max_depth: int = 2, max_pages: int = 50) -> List[Dict[str, Any]]:
        """
        Crawl starting from a URL
        Must be implemented by subclasses
        """
        pass
    
    @abstractmethod
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        Search for content
        Must be implemented by subclasses
        """
        pass
    
    async def extract_links(self, content: str, base_url: str) -> List[str]:
        """Extract links from HTML content"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content, 'html.parser')
            
            links = []
            for link in soup.find_all('a', href=True):
                href = link['href']
                full_url = self.clean_url(href, base_url)
                if full_url and full_url not in links:
                    links.append(full_url)
            
            return links
            
        except Exception as e:
            print(f"Error extracting links: {e}")
            return []
    
    async def extract_metadata(self, content: str, url: str) -> Dict[str, Any]:
        """Extract metadata from HTML content"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content, 'html.parser')
            
            metadata = {
                'url': url,
                'title': '',
                'description': '',
                'keywords': '',
                'author': '',
                'language': '',
                'charset': '',
                'links_count': 0,
                'images_count': 0,
                'forms_count': 0
            }
            
            # Title
            title_tag = soup.find('title')
            if title_tag:
                metadata['title'] = title_tag.get_text().strip()
            
            # Meta tags
            for meta in soup.find_all('meta'):
                name = meta.get('name', '').lower()
                content = meta.get('content', '')
                
                if name == 'description':
                    metadata['description'] = content
                elif name == 'keywords':
                    metadata['keywords'] = content
                elif name == 'author':
                    metadata['author'] = content
                elif name == 'language':
                    metadata['language'] = content
                elif meta.get('charset'):
                    metadata['charset'] = meta.get('charset')
            
            # Count elements
            metadata['links_count'] = len(soup.find_all('a'))
            metadata['images_count'] = len(soup.find_all('img'))
            metadata['forms_count'] = len(soup.find_all('form'))
            
            return metadata
            
        except Exception as e:
            print(f"Error extracting metadata: {e}")
            return {'url': url, 'error': str(e)}
    
    def get_stats(self) -> Dict[str, int]:
        """Get crawler statistics"""
        return {
            'visited_urls': len(self.visited_urls),
            'failed_urls': len(self.failed_urls),
            'results_count': len(self.results)
        }
