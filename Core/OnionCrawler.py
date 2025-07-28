"""
Onion Crawler - Advanced .onion site crawler with stealth capabilities
"""

import asyncio
import aiohttp
import re
import urllib.parse
from typing import List, Dict, Any, Set, Optional
from datetime import datetime
import logging
from bs4 import BeautifulSoup
import time
import random

class OnionCrawler:
    """Advanced crawler for .onion sites with stealth features"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('OnionCrawler')
        self.session = None
        self.visited_urls = set()
        self.pending_urls = []
        self.results = []
        self.max_depth = config.get('max_depth', 3)
        self.max_pages = config.get('max_pages', 1000)
        self.request_delay = config.get('request_delay', 1.0)
        self.timeout = config.get('timeout', 30)
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:78.0) Gecko/20100101 Firefox/78.0',
            'Mozilla/5.0 (X11; Linux x86_64; rv:78.0) Gecko/20100101 Firefox/78.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:78.0) Gecko/20100101 Firefox/78.0'
        ]
        
    async def initialize(self):
        """Initialize the crawler session"""
        connector = aiohttp.TCPConnector(limit=10, limit_per_host=2)
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={'User-Agent': random.choice(self.user_agents)}
        )
    
    async def close(self):
        """Close the crawler session"""
        if self.session:
            await self.session.close()
    
    async def crawl_target(self, target_url: str, max_depth: int = None, 
                         max_pages: int = None) -> List[Dict[str, Any]]:
        """Crawl a target URL and discover related sites"""
        if max_depth is not None:
            self.max_depth = max_depth
        if max_pages is not None:
            self.max_pages = max_pages
        
        self.logger.info(f"Starting crawl of {target_url}")
        
        if not self.session:
            await self.initialize()
        
        # Reset crawl state
        self.visited_urls.clear()
        self.pending_urls.clear()
        self.results.clear()
        
        # Add initial URL
        self.pending_urls.append({'url': target_url, 'depth': 0})
        
        try:
            await self._crawl_loop()
        except Exception as e:
            self.logger.error(f"Crawl failed: {e}")
        
        self.logger.info(f"Crawl completed: {len(self.results)} results")
        return self.results
    
    async def _crawl_loop(self):
        """Main crawling loop"""
        while self.pending_urls and len(self.visited_urls) < self.max_pages:
            current = self.pending_urls.pop(0)
            url = current['url']
            depth = current['depth']
            
            if url in self.visited_urls or depth > self.max_depth:
                continue
            
            self.visited_urls.add(url)
            
            try:
                # Add delay between requests
                if self.request_delay > 0:
                    await asyncio.sleep(self.request_delay + random.uniform(0, 1))
                
                result = await self._crawl_page(url, depth)
                if result:
                    self.results.append(result)
                    
                    # Extract links for further crawling
                    if depth < self.max_depth:
                        links = self._extract_onion_links(result.get('content', ''))
                        for link in links:
                            if link not in self.visited_urls:
                                self.pending_urls.append({'url': link, 'depth': depth + 1})
                
            except Exception as e:
                self.logger.error(f"Failed to crawl {url}: {e}")
                # Create error result
                error_result = {
                    'url': url,
                    'title': 'Error',
                    'description': str(e),
                    'timestamp': datetime.now().isoformat(),
                    'is_active': False,
                    'response_code': 0,
                    'source': 'OnionCrawler',
                    'depth': depth,
                    'emails': [],
                    'links': [],
                    'keywords': []
                }
                self.results.append(error_result)
    
    async def _crawl_page(self, url: str, depth: int) -> Optional[Dict[str, Any]]:
        """Crawl a single page"""
        self.logger.debug(f"Crawling {url} (depth: {depth})")
        
        try:
            # Get proxy settings from TorManager
            proxy = 'socks5://127.0.0.1:9050'  # Default Tor SOCKS proxy
            
            start_time = time.time()
            
            async with self.session.get(url, proxy=proxy) as response:
                response_time = time.time() - start_time
                content = await response.text(errors='ignore')
                
                # Parse content
                soup = BeautifulSoup(content, 'html.parser')
                
                # Extract basic information
                title = self._extract_title(soup)
                description = self._extract_description(soup)
                emails = self._extract_emails(content)
                links = self._extract_links(content, url)
                keywords = self._extract_keywords(content)
                
                result = {
                    'url': url,
                    'title': title,
                    'description': description,
                    'content': content[:10000],  # Limit content size
                    'timestamp': datetime.now().isoformat(),
                    'is_active': True,
                    'response_code': response.status,
                    'response_time': f"{response_time:.2f}s",
                    'source': 'OnionCrawler',
                    'depth': depth,
                    'emails': emails,
                    'links': links,
                    'keywords': keywords,
                    'metadata': {
                        'content_length': len(content),
                        'content_type': response.headers.get('content-type', 'unknown'),
                        'server': response.headers.get('server', 'unknown')
                    }
                }
                
                return result
                
        except asyncio.TimeoutError:
            self.logger.warning(f"Timeout crawling {url}")
            return None
        except Exception as e:
            self.logger.error(f"Error crawling {url}: {e}")
            return None
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title"""
        title_tag = soup.find('title')
        if title_tag:
            return title_tag.get_text().strip()
        
        # Try h1 as fallback
        h1_tag = soup.find('h1')
        if h1_tag:
            return h1_tag.get_text().strip()
        
        return "No Title"
    
    def _extract_description(self, soup: BeautifulSoup) -> str:
        """Extract page description"""
        # Try meta description
        desc_tag = soup.find('meta', attrs={'name': 'description'})
        if desc_tag and desc_tag.get('content'):
            return desc_tag['content'].strip()
        
        # Try Open Graph description
        og_desc_tag = soup.find('meta', attrs={'property': 'og:description'})
        if og_desc_tag and og_desc_tag.get('content'):
            return og_desc_tag['content'].strip()
        
        # Extract from first paragraph
        p_tag = soup.find('p')
        if p_tag:
            text = p_tag.get_text().strip()
            if len(text) > 20:
                return text[:200] + "..." if len(text) > 200 else text
        
        return "No description available"
    
    def _extract_emails(self, content: str) -> List[str]:
        """Extract email addresses from content"""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, content)
        return list(set(emails))  # Remove duplicates
    
    def _extract_links(self, content: str, base_url: str) -> List[str]:
        """Extract links from content"""
        soup = BeautifulSoup(content, 'html.parser')
        links = []
        
        for a_tag in soup.find_all('a', href=True):
            href = a_tag['href']
            
            # Convert relative URLs to absolute
            if href.startswith('/'):
                parsed_base = urllib.parse.urlparse(base_url)
                href = f"{parsed_base.scheme}://{parsed_base.netloc}{href}"
            elif not href.startswith('http'):
                href = urllib.parse.urljoin(base_url, href)
            
            # Only include .onion links
            if '.onion' in href:
                links.append(href)
        
        return list(set(links))  # Remove duplicates
    
    def _extract_onion_links(self, content: str) -> List[str]:
        """Extract .onion links from content"""
        onion_pattern = r'https?://[a-z0-9]{16,56}\.onion[^\s<>"]*'
        links = re.findall(onion_pattern, content, re.IGNORECASE)
        return list(set(links))
    
    def _extract_keywords(self, content: str) -> List[str]:
        """Extract relevant keywords from content"""
        # Common dark web related keywords
        dark_web_keywords = [
            'bitcoin', 'cryptocurrency', 'crypto', 'btc', 'ethereum', 'monero',
            'market', 'marketplace', 'vendor', 'shop', 'store', 'buy', 'sell',
            'forum', 'community', 'discussion', 'board', 'chat',
            'security', 'privacy', 'anonymous', 'encryption', 'vpn', 'tor',
            'hack', 'hacker', 'exploit', 'vulnerability', 'malware',
            'drug', 'weapons', 'fake', 'identity', 'document',
            'leaked', 'database', 'dump', 'breach', 'exposed'
        ]
        
        content_lower = content.lower()
        found_keywords = []
        
        for keyword in dark_web_keywords:
            if keyword in content_lower:
                found_keywords.append(keyword)
        
        return found_keywords
    
    async def discover_links(self, target_url: str, max_depth: int = 2) -> List[Dict[str, Any]]:
        """Discover links without full content crawling"""
        self.logger.info(f"Discovering links from {target_url}")
        
        if not self.session:
            await self.initialize()
        
        discovered = []
        visited = set()
        to_visit = [{'url': target_url, 'depth': 0}]
        
        while to_visit and len(discovered) < 100:  # Limit discoveries
            current = to_visit.pop(0)
            url = current['url']
            depth = current['depth']
            
            if url in visited or depth > max_depth:
                continue
            
            visited.add(url)
            
            try:
                proxy = 'socks5://127.0.0.1:9050'
                async with self.session.get(url, proxy=proxy) as response:
                    if response.status == 200:
                        content = await response.text(errors='ignore')
                        links = self._extract_onion_links(content)
                        
                        for link in links:
                            if link not in visited:
                                discovered.append({
                                    'url': link,
                                    'title': 'Discovered Link',
                                    'description': f'Found on {url}',
                                    'timestamp': datetime.now().isoformat(),
                                    'is_active': None,  # Not verified yet
                                    'response_code': 0,
                                    'source': 'LinkDiscovery',
                                    'depth': depth + 1,
                                    'parent_url': url,
                                    'emails': [],
                                    'links': [],
                                    'keywords': []
                                })
                                
                                if depth < max_depth:
                                    to_visit.append({'url': link, 'depth': depth + 1})
                
                await asyncio.sleep(self.request_delay)
                
            except Exception as e:
                self.logger.error(f"Failed to discover links from {url}: {e}")
        
        return discovered
    
    async def verify_link(self, url: str) -> bool:
        """Verify if a link is active"""
        try:
            if not self.session:
                await self.initialize()
            
            proxy = 'socks5://127.0.0.1:9050'
            async with self.session.head(url, proxy=proxy, timeout=aiohttp.ClientTimeout(total=10)) as response:
                return response.status < 400
        except:
            return False
