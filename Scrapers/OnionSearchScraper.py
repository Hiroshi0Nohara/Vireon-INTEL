"""
OnionSearch Scraper - Multi-search engine scraper for dark web
Based on: https://github.com/megadose/OnionSearch
"""

import asyncio
import aiohttp
import re
import logging
from typing import List, Dict, Any, Set
from datetime import datetime
from bs4 import BeautifulSoup
import urllib.parse
import random

class OnionSearchScraper:
    """Multi-search engine scraper for dark web OSINT"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = logging.getLogger('OnionSearchScraper')
        self.session = None
        self.tor_proxy = 'socks5://127.0.0.1:9050'
        
        # Search engines configuration
        self.search_engines = {
            'ahmia': {
                'url': 'https://ahmia.fi/search/?q={}',
                'parser': self._parse_ahmia_results
            },
            'torch': {
                'url': 'http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/cgi-bin/omega/omega?P={}',
                'parser': self._parse_torch_results
            },
            'not_evil': {
                'url': 'http://hss3uro2hsxfogfq.onion/index.php?q={}',
                'parser': self._parse_not_evil_results
            },
            'onion_land': {
                'url': 'http://3bbaaaccczcbdddz.onion/discover?query={}',
                'parser': self._parse_onion_land_results
            }
        }
        
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:78.0) Gecko/20100101 Firefox/78.0',
            'Mozilla/5.0 (X11; Linux x86_64; rv:78.0) Gecko/20100101 Firefox/78.0'
        ]
        
    async def initialize(self):
        """Initialize the scraper"""
        connector = aiohttp.TCPConnector(limit=10, limit_per_host=3)
        timeout = aiohttp.ClientTimeout(total=45)
        
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={'User-Agent': random.choice(self.user_agents)}
        )
        
        self.logger.info("OnionSearch scraper initialized")
    
    async def shutdown(self):
        """Cleanup scraper resources"""
        if self.session:
            await self.session.close()
        
        self.logger.info("OnionSearch scraper shutdown")
    
    async def search_keywords(self, keywords: str) -> List[Dict[str, Any]]:
        """Search multiple dark web search engines"""
        self.logger.info(f"OnionSearch searching for: {keywords}")
        
        if not self.session:
            await self.initialize()
        
        all_results = []
        
        # Search each engine
        for engine_name, engine_config in self.search_engines.items():
            try:
                results = await self._search_engine(engine_name, engine_config, keywords)
                all_results.extend(results)
                
                # Delay between search engines
                await asyncio.sleep(2)
                
            except Exception as e:
                self.logger.error(f"Failed to search {engine_name}: {e}")
        
        # Remove duplicates and sort by timestamp
        unique_results = self._deduplicate_results(all_results)
        
        self.logger.info(f"OnionSearch completed: {len(unique_results)} unique results")
        return unique_results
    
    async def _search_engine(self, engine_name: str, engine_config: Dict[str, Any], 
                           keywords: str) -> List[Dict[str, Any]]:
        """Search a specific search engine"""
        self.logger.debug(f"Searching {engine_name} for: {keywords}")
        
        # Prepare search URL
        encoded_keywords = urllib.parse.quote_plus(keywords)
        search_url = engine_config['url'].format(encoded_keywords)
        
        try:
            # Determine proxy based on URL
            proxy = None
            if '.onion' in search_url:
                proxy = self.tor_proxy
            
            async with self.session.get(search_url, proxy=proxy) as response:
                if response.status != 200:
                    self.logger.warning(f"{engine_name} returned status {response.status}")
                    return []
                
                content = await response.text(errors='ignore')
                
                # Parse results using engine-specific parser
                results = engine_config['parser'](content, keywords, engine_name)
                
                self.logger.debug(f"{engine_name} returned {len(results)} results")
                return results
                
        except asyncio.TimeoutError:
            self.logger.warning(f"Timeout searching {engine_name}")
            return []
        except Exception as e:
            self.logger.error(f"Error searching {engine_name}: {e}")
            return []
    
    def _parse_ahmia_results(self, content: str, keywords: str, engine: str) -> List[Dict[str, Any]]:
        """Parse Ahmia search results"""
        results = []
        soup = BeautifulSoup(content, 'html.parser')
        
        # Find result containers
        result_divs = soup.find_all('div', class_='result')
        
        for div in result_divs:
            try:
                # Extract URL
                link_elem = div.find('a')
                if not link_elem or not link_elem.get('href'):
                    continue
                
                url = link_elem['href']
                if not url.endswith('.onion') and '.onion/' not in url:
                    continue
                
                # Extract title
                title_elem = div.find('h4') or link_elem
                title = title_elem.get_text().strip() if title_elem else "No Title"
                
                # Extract description
                desc_elem = div.find('p')
                description = desc_elem.get_text().strip() if desc_elem else "No description"
                
                result = {
                    'url': url,
                    'title': title,
                    'description': description,
                    'content': '',
                    'timestamp': datetime.now().isoformat(),
                    'is_active': None,  # Unknown until verified
                    'response_code': 0,
                    'source': f'OnionSearch-{engine}',
                    'search_keywords': keywords,
                    'emails': [],
                    'links': [url],
                    'keywords': self._extract_content_keywords(title + ' ' + description),
                    'metadata': {
                        'search_engine': engine,
                        'search_query': keywords
                    }
                }
                
                results.append(result)
                
            except Exception as e:
                self.logger.error(f"Error parsing Ahmia result: {e}")
        
        return results
    
    def _parse_torch_results(self, content: str, keywords: str, engine: str) -> List[Dict[str, Any]]:
        """Parse Torch search results"""
        results = []
        soup = BeautifulSoup(content, 'html.parser')
        
        # Torch uses different HTML structure
        result_tables = soup.find_all('table')
        
        for table in result_tables:
            rows = table.find_all('tr')
            
            for row in rows:
                try:
                    links = row.find_all('a')
                    
                    for link in links:
                        href = link.get('href', '')
                        if '.onion' not in href:
                            continue
                        
                        title = link.get_text().strip()
                        if not title or len(title) < 3:
                            continue
                        
                        # Get description from next sibling or parent
                        desc_elem = row.find('td')
                        description = desc_elem.get_text().strip() if desc_elem else "No description"
                        
                        result = {
                            'url': href,
                            'title': title,
                            'description': description,
                            'content': '',
                            'timestamp': datetime.now().isoformat(),
                            'is_active': None,
                            'response_code': 0,
                            'source': f'OnionSearch-{engine}',
                            'search_keywords': keywords,
                            'emails': [],
                            'links': [href],
                            'keywords': self._extract_content_keywords(title + ' ' + description),
                            'metadata': {
                                'search_engine': engine,
                                'search_query': keywords
                            }
                        }
                        
                        results.append(result)
                        
                except Exception as e:
                    self.logger.error(f"Error parsing Torch result: {e}")
        
        return results
    
    def _parse_not_evil_results(self, content: str, keywords: str, engine: str) -> List[Dict[str, Any]]:
        """Parse Not Evil search results"""
        results = []
        soup = BeautifulSoup(content, 'html.parser')
        
        # Not Evil result structure
        result_divs = soup.find_all('div', class_='result')
        
        for div in result_divs:
            try:
                # Extract link
                link_elem = div.find('a')
                if not link_elem:
                    continue
                
                url = link_elem.get('href', '')
                if '.onion' not in url:
                    continue
                
                title = link_elem.get_text().strip()
                
                # Extract description
                desc_elem = div.find('span', class_='description')
                description = desc_elem.get_text().strip() if desc_elem else "No description"
                
                result = {
                    'url': url,
                    'title': title,
                    'description': description,
                    'content': '',
                    'timestamp': datetime.now().isoformat(),
                    'is_active': None,
                    'response_code': 0,
                    'source': f'OnionSearch-{engine}',
                    'search_keywords': keywords,
                    'emails': [],
                    'links': [url],
                    'keywords': self._extract_content_keywords(title + ' ' + description),
                    'metadata': {
                        'search_engine': engine,
                        'search_query': keywords
                    }
                }
                
                results.append(result)
                
            except Exception as e:
                self.logger.error(f"Error parsing Not Evil result: {e}")
        
        return results
    
    def _parse_onion_land_results(self, content: str, keywords: str, engine: str) -> List[Dict[str, Any]]:
        """Parse Onion Land search results"""
        results = []
        soup = BeautifulSoup(content, 'html.parser')
        
        # Generic parsing for unknown structure
        links = soup.find_all('a')
        
        for link in links:
            try:
                href = link.get('href', '')
                if '.onion' not in href:
                    continue
                
                title = link.get_text().strip()
                if not title or len(title) < 3:
                    title = "Discovered Link"
                
                # Try to find description in parent or sibling elements
                description = "No description"
                parent = link.parent
                if parent:
                    desc_text = parent.get_text().strip()
                    if len(desc_text) > len(title):
                        description = desc_text[:200]
                
                result = {
                    'url': href,
                    'title': title,
                    'description': description,
                    'content': '',
                    'timestamp': datetime.now().isoformat(),
                    'is_active': None,
                    'response_code': 0,
                    'source': f'OnionSearch-{engine}',
                    'search_keywords': keywords,
                    'emails': [],
                    'links': [href],
                    'keywords': self._extract_content_keywords(title + ' ' + description),
                    'metadata': {
                        'search_engine': engine,
                        'search_query': keywords
                    }
                }
                
                results.append(result)
                
            except Exception as e:
                self.logger.error(f"Error parsing Onion Land result: {e}")
        
        return results
    
    def _extract_content_keywords(self, text: str) -> List[str]:
        """Extract keywords from text content"""
        text_lower = text.lower()
        keywords = []
        
        # Common dark web keywords
        keyword_list = [
            'market', 'marketplace', 'vendor', 'shop', 'forum', 'board',
            'bitcoin', 'crypto', 'btc', 'monero', 'privacy', 'anonymous',
            'security', 'encryption', 'vpn', 'tor', 'community', 'chat',
            'discussion', 'news', 'blog', 'wiki', 'directory', 'links'
        ]
        
        for keyword in keyword_list:
            if keyword in text_lower:
                keywords.append(keyword)
        
        return keywords
    
    def _deduplicate_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate results based on URL"""
        seen_urls = set()
        unique_results = []
        
        for result in results:
            url = result['url']
            if url not in seen_urls:
                seen_urls.add(url)
                unique_results.append(result)
        
        # Sort by timestamp (newest first)
        unique_results.sort(key=lambda x: x['timestamp'], reverse=True)
        
        return unique_results
    
    async def search_multiple_terms(self, terms: List[str]) -> List[Dict[str, Any]]:
        """Search for multiple terms and combine results"""
        self.logger.info(f"OnionSearch multi-term search: {terms}")
        
        all_results = []
        
        for term in terms:
            try:
                results = await self.search_keywords(term)
                all_results.extend(results)
                
                # Delay between searches
                await asyncio.sleep(3)
                
            except Exception as e:
                self.logger.error(f"Failed to search term '{term}': {e}")
        
        # Deduplicate and return
        unique_results = self._deduplicate_results(all_results)
        
        self.logger.info(f"Multi-term search completed: {len(unique_results)} unique results")
        return unique_results
    
    async def verify_search_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Verify if search results are accessible"""
        self.logger.info(f"Verifying {len(results)} search results")
        
        verified_results = []
        
        for result in results:
            try:
                url = result['url']
                
                # Quick HEAD request to check accessibility
                async with self.session.head(url, proxy=self.tor_proxy,
                                           timeout=aiohttp.ClientTimeout(total=15)) as response:
                    result['is_active'] = response.status < 400
                    result['response_code'] = response.status
                    result['verification_timestamp'] = datetime.now().isoformat()
                
                verified_results.append(result)
                
                # Small delay between verifications
                await asyncio.sleep(1)
                
            except Exception as e:
                self.logger.debug(f"Verification failed for {result['url']}: {e}")
                result['is_active'] = False
                result['response_code'] = 0
                result['verification_timestamp'] = datetime.now().isoformat()
                verified_results.append(result)
        
        active_count = sum(1 for r in verified_results if r['is_active'])
        self.logger.info(f"Verification complete: {active_count}/{len(verified_results)} active")
        
        return verified_results
