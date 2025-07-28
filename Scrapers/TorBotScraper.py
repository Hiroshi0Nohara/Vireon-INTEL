"""
TorBot Scraper - Integrates TorBot functionality for .onion crawling
Based on: https://github.com/DedSecInside/TorBoT
"""

import asyncio
import aiohttp
import re
import logging
from typing import List, Dict, Any, Set
from datetime import datetime
from bs4 import BeautifulSoup
import random

class TorBotScraper:
    """TorBot-inspired scraper for .onion sites with identity rotation"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('TorBotScraper')
        self.session = None
        self.visited_urls = set()
        self.tor_proxy = 'socks5://127.0.0.1:9050'
        
        # TorBot-specific configuration
        self.max_depth = config.get('max_depth', 3)
        self.request_delay = config.get('request_delay', 2.0)
        self.identity_rotation_interval = config.get('identity_rotation', 10)
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:78.0) Gecko/20100101 Firefox/78.0',
            'Mozilla/5.0 (X11; Linux x86_64; rv:78.0) Gecko/20100101 Firefox/78.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:78.0) Gecko/20100101 Firefox/78.0'
        ]
        
        # Onion regex patterns
        self.onion_regex = re.compile(r'https?://[a-z0-9]{16,56}\.onion[^\s<>"]*', re.IGNORECASE)
        self.email_regex = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
        
    async def initialize(self):
        """Initialize the scraper"""
        connector = aiohttp.TCPConnector(limit=5, limit_per_host=2)
        timeout = aiohttp.ClientTimeout(total=30)
        
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={'User-Agent': random.choice(self.user_agents)}
        )
        
        self.logger.info("TorBot scraper initialized")
    
    async def shutdown(self):
        """Cleanup scraper resources"""
        if self.session:
            await self.session.close()
        
        self.logger.info("TorBot scraper shutdown")
    
    async def scrape_target(self, target_url: str) -> List[Dict[str, Any]]:
        """Main TorBot scraping functionality"""
        self.logger.info(f"TorBot scraping target: {target_url}")
        
        if not self.session:
            await self.initialize()
        
        # Reset state
        self.visited_urls.clear()
        results = []
        
        try:
            # Start with target URL
            to_crawl = [{'url': target_url, 'depth': 0}]
            request_count = 0
            
            while to_crawl:
                current = to_crawl.pop(0)
                url = current['url']
                depth = current['depth']
                
                if url in self.visited_urls or depth > self.max_depth:
                    continue
                
                self.visited_urls.add(url)
                
                # Identity rotation for stealth
                if request_count > 0 and request_count % self.identity_rotation_interval == 0:
                    await self._rotate_identity()
                
                # Crawl the page
                result = await self._crawl_page(url, depth)
                if result:
                    results.append(result)
                    
                    # Extract links for further crawling
                    if depth < self.max_depth:
                        links = self._extract_onion_links(result.get('content', ''))
                        for link in links:
                            if link not in self.visited_urls:
                                to_crawl.append({'url': link, 'depth': depth + 1})
                
                request_count += 1
                
                # Add delay between requests
                await asyncio.sleep(self.request_delay + random.uniform(0, 1))
                
        except Exception as e:
            self.logger.error(f"TorBot scraping failed: {e}")
        
        self.logger.info(f"TorBot scraping completed: {len(results)} results")
        return results
    
    async def _crawl_page(self, url: str, depth: int) -> Dict[str, Any]:
        """Crawl a single page TorBot style"""
        try:
            self.logger.debug(f"TorBot crawling: {url}")
            
            start_time = datetime.now()
            
            async with self.session.get(url, proxy=self.tor_proxy) as response:
                end_time = datetime.now()
                response_time = (end_time - start_time).total_seconds()
                
                if response.status != 200:
                    self.logger.warning(f"Non-200 response for {url}: {response.status}")
                
                content = await response.text(errors='ignore')
                
                # Parse with BeautifulSoup
                soup = BeautifulSoup(content, 'html.parser')
                
                # Extract page information
                title = self._extract_title(soup)
                description = self._extract_description(soup)
                emails = self._extract_emails(content)
                links = self._extract_onion_links(content)
                metadata = self._extract_metadata(soup, response)
                
                result = {
                    'url': url,
                    'title': title,
                    'description': description,
                    'content': content,
                    'timestamp': datetime.now().isoformat(),
                    'is_active': response.status < 400,
                    'response_code': response.status,
                    'response_time': f"{response_time:.2f}s",
                    'source': 'TorBotScraper',
                    'depth': depth,
                    'emails': emails,
                    'links': links,
                    'keywords': self._extract_keywords(content),
                    'metadata': metadata
                }
                
                return result
                
        except asyncio.TimeoutError:
            self.logger.warning(f"Timeout crawling {url}")
            return self._create_error_result(url, "Timeout", depth)
        except Exception as e:
            self.logger.error(f"Error crawling {url}: {e}")
            return self._create_error_result(url, str(e), depth)
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title"""
        title_tag = soup.find('title')
        if title_tag:
            return title_tag.get_text().strip()
        
        h1_tag = soup.find('h1')
        if h1_tag:
            return h1_tag.get_text().strip()
        
        return "No Title"
    
    def _extract_description(self, soup: BeautifulSoup) -> str:
        """Extract page description"""
        # Meta description
        desc_tag = soup.find('meta', attrs={'name': 'description'})
        if desc_tag and desc_tag.get('content'):
            return desc_tag['content'].strip()
        
        # First paragraph
        p_tag = soup.find('p')
        if p_tag:
            text = p_tag.get_text().strip()
            if len(text) > 20:
                return text[:300] + "..." if len(text) > 300 else text
        
        return "No description available"
    
    def _extract_emails(self, content: str) -> List[str]:
        """Extract email addresses"""
        emails = self.email_regex.findall(content)
        return list(set(emails))  # Remove duplicates
    
    def _extract_onion_links(self, content: str) -> List[str]:
        """Extract .onion links"""
        links = self.onion_regex.findall(content)
        return list(set(links))
    
    def _extract_keywords(self, content: str) -> List[str]:
        """Extract relevant keywords"""
        # TorBot-style keyword extraction
        content_lower = content.lower()
        keywords = []
        
        # Dark web marketplaces
        marketplace_terms = [
            'market', 'marketplace', 'vendor', 'shop', 'store', 'buy', 'sell',
            'bitcoin', 'btc', 'cryptocurrency', 'crypto', 'monero', 'payment',
            'escrow', 'rating', 'feedback', 'review'
        ]
        
        # Forums and communication
        forum_terms = [
            'forum', 'board', 'discussion', 'chat', 'message', 'post', 'thread',
            'community', 'member', 'admin', 'moderator'
        ]
        
        # Security and privacy
        security_terms = [
            'security', 'privacy', 'anonymous', 'encryption', 'vpn', 'tor',
            'opsec', 'steganography', 'pgp', 'gpg', 'tails'
        ]
        
        # Illegal content indicators
        illegal_terms = [
            'drugs', 'weapons', 'fake', 'identity', 'document', 'passport',
            'credit card', 'hacking', 'exploit', 'malware', 'ransomware'
        ]
        
        all_terms = marketplace_terms + forum_terms + security_terms + illegal_terms
        
        for term in all_terms:
            if term in content_lower:
                keywords.append(term)
        
        return list(set(keywords))
    
    def _extract_metadata(self, soup: BeautifulSoup, response: aiohttp.ClientResponse) -> Dict[str, Any]:
        """Extract metadata from page and response"""
        metadata = {}
        
        # Server information
        metadata['server'] = response.headers.get('server', 'unknown')
        metadata['content_type'] = response.headers.get('content-type', 'unknown')
        metadata['content_length'] = response.headers.get('content-length', '0')
        
        # Page metadata
        meta_tags = soup.find_all('meta')
        for tag in meta_tags:
            if tag.get('name'):
                metadata[f"meta_{tag['name']}"] = tag.get('content', '')
            elif tag.get('property'):
                metadata[f"og_{tag['property']}"] = tag.get('content', '')
        
        # Link counts
        metadata['link_count'] = len(soup.find_all('a'))
        metadata['image_count'] = len(soup.find_all('img'))
        metadata['form_count'] = len(soup.find_all('form'))
        
        # JavaScript detection
        metadata['has_javascript'] = len(soup.find_all('script')) > 0
        
        return metadata
    
    def _create_error_result(self, url: str, error: str, depth: int) -> Dict[str, Any]:
        """Create error result entry"""
        return {
            'url': url,
            'title': 'Error',
            'description': error,
            'content': '',
            'timestamp': datetime.now().isoformat(),
            'is_active': False,
            'response_code': 0,
            'response_time': '0.00s',
            'source': 'TorBotScraper',
            'depth': depth,
            'emails': [],
            'links': [],
            'keywords': ['error'],
            'metadata': {'error': error}
        }
    
    async def _rotate_identity(self):
        """Rotate Tor identity for stealth"""
        try:
            self.logger.info("Rotating Tor identity for stealth")
            
            # In a full implementation, this would send NEWNYM signal to Tor
            # For now, we'll simulate with a delay and new user agent
            await asyncio.sleep(3)
            
            # Change user agent
            new_user_agent = random.choice(self.user_agents)
            self.session.headers.update({'User-Agent': new_user_agent})
            
            self.logger.debug("Identity rotation completed")
            
        except Exception as e:
            self.logger.error(f"Identity rotation failed: {e}")
    
    async def build_link_tree(self, target_url: str) -> Dict[str, Any]:
        """Build link tree TorBot style"""
        self.logger.info(f"Building link tree for: {target_url}")
        
        tree = {
            'root': target_url,
            'nodes': {},
            'edges': [],
            'stats': {
                'total_nodes': 0,
                'active_nodes': 0,
                'total_edges': 0
            }
        }
        
        # Scrape target and build tree
        results = await self.scrape_target(target_url)
        
        for result in results:
            url = result['url']
            tree['nodes'][url] = {
                'title': result['title'],
                'is_active': result['is_active'],
                'depth': result['depth'],
                'email_count': len(result['emails']),
                'link_count': len(result['links'])
            }
            
            # Add edges for links
            for link in result['links']:
                if link != url:  # Avoid self-loops
                    tree['edges'].append({
                        'source': url,
                        'target': link,
                        'type': 'onion_link'
                    })
        
        # Update statistics
        tree['stats']['total_nodes'] = len(tree['nodes'])
        tree['stats']['active_nodes'] = sum(1 for node in tree['nodes'].values() if node['is_active'])
        tree['stats']['total_edges'] = len(tree['edges'])
        
        return tree
    
    async def verify_links(self, urls: List[str]) -> Dict[str, bool]:
        """Verify if URLs are active (TorBot link verification)"""
        self.logger.info(f"Verifying {len(urls)} links")
        
        verification_results = {}
        
        for url in urls:
            try:
                async with self.session.head(url, proxy=self.tor_proxy, 
                                           timeout=aiohttp.ClientTimeout(total=10)) as response:
                    verification_results[url] = response.status < 400
            except:
                verification_results[url] = False
            
            # Small delay between verifications
            await asyncio.sleep(1)
        
        active_count = sum(1 for active in verification_results.values() if active)
        self.logger.info(f"Link verification complete: {active_count}/{len(urls)} active")
        
        return verification_results
