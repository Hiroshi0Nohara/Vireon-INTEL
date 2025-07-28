"""
TORCH search engine implementation
TORCH - Tor search engine for .onion sites
"""

import asyncio
import re
from typing import List, Dict, Any, Optional
from urllib.parse import quote_plus, urljoin, urlparse
from bs4 import BeautifulSoup
from datetime import datetime

from config import Config
from core.tor_manager import TorManager

class TorchSearch:
    """
    TORCH search engine for .onion sites
    Note: TORCH requires Tor to access as it's a .onion service
    """
    
    def __init__(self, tor_manager: Optional[TorManager] = None):
        self.config = Config()
        self.tor_manager = tor_manager or TorManager()
        
        # TORCH .onion URLs (backup addresses in case primary is down)
        self.torch_urls = [
            "http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion",
            "http://torchd3oeqhx2btbkqhej3vtopnhwqmtjzfhrxjb5xxpyv4fvfxpjid.onion",
            "http://torchdeedp3i2jigzjdmfpn5ttjhthh5wbmda2rr3jvqjg5p77c54dqd.onion"
        ]
        
        self.working_url = None
        self.search_cache = {}
        
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        Search TORCH for .onion sites
        """
        print(f"🔦 Searching TORCH for: {query}")
        
        # Ensure Tor connection
        if not self.tor_manager.is_connected():
            print("❌ Tor connection required for TORCH search")
            return []
        
        # Check cache
        cache_key = f"{query}_{max_results}"
        if cache_key in self.search_cache:
            print("📋 Using cached TORCH results")
            return self.search_cache[cache_key]
        
        # Find working TORCH URL
        if not self.working_url:
            await self.find_working_torch_url()
        
        if not self.working_url:
            print("❌ No working TORCH URL found")
            return []
        
        results = []
        page = 0
        
        while len(results) < max_results and page < 10:  # Limit pages
            print(f"📄 Searching TORCH page {page}")
            
            page_results = await self.search_page(query, page)
            if not page_results:
                print(f"No more results on page {page}")
                break
            
            results.extend(page_results)
            page += 1
            
            # Rate limiting for .onion services
            await asyncio.sleep(2)
        
        # Cache results
        self.search_cache[cache_key] = results[:max_results]
        
        print(f"✅ TORCH search complete: {len(results)} results")
        return results[:max_results]
    
    async def find_working_torch_url(self):
        """Find a working TORCH URL"""
        print("🔍 Testing TORCH URLs...")
        
        for url in self.torch_urls:
            try:
                response = await self.tor_manager.get_with_tor(url)
                async with response:
                    if response.status == 200:
                        content = await response.text()
                        if 'torch' in content.lower() or 'search' in content.lower():
                            self.working_url = url
                            print(f"✅ Working TORCH URL: {url}")
                            return
            except Exception as e:
                print(f"❌ Failed to connect to {url}: {e}")
                continue
        
        print("❌ No working TORCH URLs found")
    
    async def search_page(self, query: str, page: int = 0) -> List[Dict[str, Any]]:
        """Search a single page of TORCH results"""
        try:
            # Construct search URL
            search_url = f"{self.working_url}/search"
            
            # TORCH search parameters
            params = {
                'query': query,
                'page': page
            }
            
            # Make search request
            response = await self.tor_manager.get_with_tor(search_url, params=params)
            
            async with response:
                if response.status != 200:
                    print(f"TORCH search failed with status {response.status}")
                    return []
                
                content = await response.text()
                return self.parse_search_results(content)
                
        except Exception as e:
            print(f"Error searching TORCH page {page}: {e}")
            return []
    
    def parse_search_results(self, html_content: str) -> List[Dict[str, Any]]:
        """Parse search results from TORCH HTML"""
        soup = BeautifulSoup(html_content, 'html.parser')
        results = []
        
        # TORCH uses various result container formats
        result_selectors = [
            'div.result',
            'div[class*="result"]',
            'div.search-result',
            'li.result',
            'article'
        ]
        
        result_elements = []
        for selector in result_selectors:
            elements = soup.select(selector)
            if elements:
                result_elements = elements
                break
        
        # If no specific selectors work, try generic approach
        if not result_elements:
            # Look for links that appear to be .onion sites
            links = soup.find_all('a', href=True)
            for link in links:
                href = link.get('href', '')
                if '.onion' in href:
                    # Create a pseudo-result element
                    result_elements.append(link.parent or link)
        
        for element in result_elements[:50]:  # Limit results
            result = self.extract_result_data(element)
            if result:
                results.append(result)
        
        return results
    
    def extract_result_data(self, element) -> Optional[Dict[str, Any]]:
        """Extract data from a single result element"""
        try:
            # Extract URL
            url = None
            link_elem = element.find('a', href=True)
            if link_elem:
                url = link_elem.get('href')
                # Handle relative URLs
                if url and not url.startswith('http'):
                    url = urljoin(self.working_url, url)
            
            if not url or '.onion' not in url:
                return None
            
            # Extract title
            title = ''
            title_elem = (element.find('h3') or 
                         element.find('h2') or 
                         element.find('h4') or
                         link_elem)
            if title_elem:
                title = title_elem.get_text().strip()
            
            # Extract description
            description = ''
            desc_elem = element.find('p') or element.find('div', class_='description')
            if desc_elem:
                description = desc_elem.get_text().strip()
            
            # Clean and validate data
            if len(title) > 200:
                title = title[:200] + '...'
            if len(description) > 500:
                description = description[:500] + '...'
            
            return {
                'title': title or 'No Title',
                'url': url,
                'description': description or 'No description available',
                'source': 'TORCH',
                'found_at': datetime.utcnow().isoformat(),
                'is_onion': True
            }
            
        except Exception as e:
            print(f"Error extracting result data: {e}")
            return None
    
    def is_onion_url(self, url: str) -> bool:
        """Check if URL is a .onion address"""
        try:
            parsed = urlparse(url)
            return parsed.hostname and parsed.hostname.endswith('.onion')
        except:
            return False
    
    async def verify_url(self, url: str) -> bool:
        """Verify if a .onion URL is accessible"""
        try:
            if not self.tor_manager.is_connected():
                return False
            
            response = await self.tor_manager.get_with_tor(url)
            async with response:
                return response.status == 200
        except:
            return False
    
    def get_search_stats(self) -> Dict[str, Any]:
        """Get search statistics"""
        return {
            'working_url': self.working_url,
            'cache_size': len(self.search_cache),
            'available_mirrors': len(self.torch_urls),
            'tor_connected': self.tor_manager.is_connected()
        }
        results = results[:max_results]
        
        # Cache results
        self.search_cache[cache_key] = results
        
        print(f"✅ TORCH search completed: {len(results)} results")
        return results
    
    async def find_working_torch_url(self):
        """
        Find a working TORCH URL from the list
        """
        print("🔍 Finding working TORCH URL...")
        
        for url in self.torch_urls:
            try:
                print(f"Testing: {url}")
                response = await self.tor_manager.get_with_tor(url)
                
                async with response:
                    if response.status == 200:
                        content = await response.text()
                        # Check if it's actually TORCH
                        if any(keyword in content.lower() for keyword in ['torch', 'search', 'onion']):
                            self.working_url = url
                            print(f"✅ Working TORCH URL: {url}")
                            return
                        
            except Exception as e:
                print(f"❌ Failed to connect to {url}: {e}")
                continue
        
        print("❌ No working TORCH URLs found")
    
    async def search_page(self, query: str, page: int = 0) -> List[Dict[str, Any]]:
        """
        Search a specific page of TORCH results
        """
        try:
            # Construct TORCH search URL
            # TORCH typically uses a CGI-based search
            search_url = f"{self.working_url}/cgi-bin/omega/omega"
            
            # TORCH search parameters
            params = {
                'P': query,  # Query parameter
                'TOPDOC': page * 10 + 1,  # Starting result number
                'FMT': 'query'
            }
            
            # Construct full URL with parameters
            param_string = '&'.join([f"{k}={quote_plus(str(v))}" for k, v in params.items()])
            full_url = f"{search_url}?{param_string}"
            
            print(f"🌐 Fetching TORCH: {full_url}")
            
            response = await self.tor_manager.get_with_tor(full_url)
            
            async with response:
                if response.status != 200:
                    print(f"❌ HTTP {response.status} from TORCH")
                    return []
                
                content = await response.text()
                return self.parse_torch_results(content, query)
        
        except Exception as e:
            print(f"❌ TORCH search error: {e}")
            return []
    
    def parse_torch_results(self, html_content: str, query: str) -> List[Dict[str, Any]]:
        """
        Parse TORCH search results
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            results = []
            
            # TORCH has a specific result format
            # Look for result containers
            result_patterns = [
                'p',  # TORCH often uses <p> tags for results
                'div',
                'li'
            ]
            
            # First, try to find specific TORCH result patterns
            results = self.parse_torch_specific_format(soup, query)
            
            # If no specific format found, use generic parsing
            if not results:
                results = self.parse_generic_format(soup, query)
            
            # Filter and clean results
            cleaned_results = []
            seen_urls = set()
            
            for result in results:
                url = result.get('url', '')
                if url and '.onion' in url and url not in seen_urls:
                    seen_urls.add(url)
                    cleaned_results.append(result)
            
            print(f"📊 Parsed {len(cleaned_results)} TORCH results")
            return cleaned_results
            
        except Exception as e:
            print(f"❌ Error parsing TORCH results: {e}")
            return []
    
    def parse_torch_specific_format(self, soup: BeautifulSoup, query: str) -> List[Dict[str, Any]]:
        """
        Parse TORCH's specific result format
        """
        results = []
        
        try:
            # TORCH typically shows results in <p> tags
            result_paragraphs = soup.find_all('p')
            
            for p in result_paragraphs:
                try:
                    # Look for .onion links in the paragraph
                    links = p.find_all('a', href=lambda x: x and '.onion' in str(x))
                    
                    for link in links:
                        url = link.get('href', '')
                        title = link.get_text().strip()
                        
                        # Get description from surrounding text
                        description = p.get_text().strip()
                        # Remove the title from description
                        description = description.replace(title, '').strip()
                        # Clean up description
                        description = ' '.join(description.split())[:300]
                        
                        if url and title:
                            results.append({
                                'url': url,
                                'title': title,
                                'description': description,
                                'search_engine': 'torch',
                                'query': query,
                                'found_at': datetime.utcnow().isoformat()
                            })
                            
                except Exception as e:
                    print(f"Error parsing TORCH paragraph: {e}")
                    continue
            
            # Also look for numbered results (TORCH sometimes numbers results)
            numbered_results = soup.find_all(string=re.compile(r'^\d+\.\s'))
            for result_text in numbered_results:
                try:
                    parent = result_text.parent
                    if parent:
                        links = parent.find_all('a', href=lambda x: x and '.onion' in str(x))
                        for link in links:
                            url = link.get('href', '')
                            title = link.get_text().strip()
                            description = parent.get_text().strip()[:300]
                            
                            if url and title:
                                results.append({
                                    'url': url,
                                    'title': title,
                                    'description': description,
                                    'search_engine': 'torch',
                                    'query': query,
                                    'found_at': datetime.utcnow().isoformat()
                                })
                                
                except Exception as e:
                    continue
            
        except Exception as e:
            print(f"Error in TORCH-specific parsing: {e}")
        
        return results
    
    def parse_generic_format(self, soup: BeautifulSoup, query: str) -> List[Dict[str, Any]]:
        """
        Generic parsing for TORCH results
        """
        results = []
        
        try:
            # Find all .onion links in the page
            onion_links = soup.find_all('a', href=lambda x: x and '.onion' in str(x))
            
            for link in onion_links:
                try:
                    url = link.get('href', '')
                    title = link.get_text().strip()
                    
                    # Get context around the link
                    description = self.extract_link_context(link)
                    
                    # Skip if it's just the URL as title
                    if title == url or not title:
                        title = self.extract_domain_name(url)
                    
                    if url and title:
                        results.append({
                            'url': url,
                            'title': title,
                            'description': description,
                            'search_engine': 'torch',
                            'query': query,
                            'found_at': datetime.utcnow().isoformat()
                        })
                        
                except Exception as e:
                    print(f"Error parsing generic result: {e}")
                    continue
            
            # Also use regex to find .onion URLs in text
            onion_pattern = re.compile(r'https?://[a-zA-Z0-9]{16,56}\.onion[^\s]*')
            onion_matches = onion_pattern.findall(str(soup))
            
            for url in set(onion_matches):  # Remove duplicates
                if not any(result['url'] == url for result in results):
                    # Find context for this URL
                    context = self.find_url_context_in_soup(soup, url)
                    
                    results.append({
                        'url': url,
                        'title': context.get('title', self.extract_domain_name(url)),
                        'description': context.get('description', ''),
                        'search_engine': 'torch',
                        'query': query,
                        'found_at': datetime.utcnow().isoformat()
                    })
            
        except Exception as e:
            print(f"Error in generic parsing: {e}")
        
        return results
    
    def extract_link_context(self, link_element) -> str:
        """
        Extract context around a link element
        """
        try:
            # Get parent container
            parent = link_element.find_parent(['p', 'div', 'li', 'td'])
            if parent:
                full_text = parent.get_text().strip()
                # Remove the link text to get surrounding context
                link_text = link_element.get_text().strip()
                context = full_text.replace(link_text, '').strip()
                return ' '.join(context.split())[:250]
            
            return ''
            
        except Exception:
            return ''
    
    def find_url_context_in_soup(self, soup: BeautifulSoup, url: str) -> Dict[str, str]:
        """
        Find context for a URL in the entire soup
        """
        context = {'title': '', 'description': ''}
        
        try:
            # Find text containing this URL
            elements_with_url = soup.find_all(string=lambda text: url in str(text))
            
            for text_node in elements_with_url:
                parent = text_node.parent
                if parent:
                    full_text = parent.get_text().strip()
                    
                    # Try to extract title and description
                    lines = full_text.split('\n')
                    for i, line in enumerate(lines):
                        if url in line:
                            # Title might be in previous line
                            if i > 0:
                                potential_title = lines[i-1].strip()
                                if len(potential_title) < 100:
                                    context['title'] = potential_title
                            
                            # Description might be in next line
                            if i < len(lines) - 1:
                                potential_desc = lines[i+1].strip()
                                context['description'] = potential_desc[:200]
                            
                            break
                    
                    break
        
        except Exception:
            pass
        
        return context
    
    def extract_domain_name(self, url: str) -> str:
        """
        Extract a readable domain name from .onion URL
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc
            
            # Remove .onion suffix for display
            if domain.endswith('.onion'):
                domain = domain[:-6]
            
            # Take first 16 characters for readability
            return domain[:16] + ('...' if len(domain) > 16 else '')
            
        except Exception:
            return url
    
    async def test_torch_connectivity(self) -> Dict[str, Any]:
        """
        Test connectivity to TORCH and return status
        """
        if not self.tor_manager.is_connected():
            return {
                'status': 'error',
                'message': 'Tor connection required',
                'working_url': None
            }
        
        await self.find_working_torch_url()
        
        if self.working_url:
            return {
                'status': 'connected',
                'message': 'TORCH is accessible',
                'working_url': self.working_url
            }
        else:
            return {
                'status': 'error',
                'message': 'No working TORCH URLs found',
                'working_url': None,
                'tried_urls': self.torch_urls
            }
    
    async def get_torch_stats(self) -> Dict[str, Any]:
        """
        Get TORCH search engine statistics if available
        """
        if not self.working_url:
            return {'error': 'TORCH not accessible'}
        
        try:
            response = await self.tor_manager.get_with_tor(self.working_url)
            
            async with response:
                if response.status == 200:
                    content = await response.text()
                    soup = BeautifulSoup(content, 'html.parser')
                    
                    stats = {
                        'indexed_sites': 0,
                        'last_updated': '',
                        'search_engine': 'TORCH'
                    }
                    
                    # Look for statistics in the page
                    text = soup.get_text().lower()
                    
                    # Try to find indexed sites count
                    indexed_match = re.search(r'(\d+(?:,\d+)*)\s*(?:sites?|pages?|onions?)', text)
                    if indexed_match:
                        count_str = indexed_match.group(1).replace(',', '')
                        stats['indexed_sites'] = int(count_str)
                    
                    # Look for update information
                    update_match = re.search(r'updated?\s*:?\s*([^\n]+)', text)
                    if update_match:
                        stats['last_updated'] = update_match.group(1).strip()
                    
                    return stats
                    
        except Exception as e:
            return {'error': str(e)}
    
    def clear_cache(self):
        """Clear search cache"""
        self.search_cache.clear()
        print("🗑️ TORCH search cache cleared")
    
    def get_search_statistics(self) -> Dict[str, Any]:
        """Get search statistics"""
        total_searches = len(self.search_cache)
        total_results = sum(len(results) for results in self.search_cache.values())
        
        return {
            'total_searches': total_searches,
            'total_results': total_results,
            'average_results_per_search': total_results / total_searches if total_searches > 0 else 0,
            'working_url': self.working_url,
            'cache_size': total_searches
        }
"""
TORCH search engine integration
"""

import asyncio
import aiohttp
from bs4 import BeautifulSoup
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)

class TorchSearch:
    """TORCH dark web search engine"""
    
    def __init__(self):
        self.base_url = "http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/cgi-bin/omega/omega"
        self.session = None
    
    async def get_session(self):
        """Get aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """Search TORCH for given query"""
        results = []
        
        try:
            session = await self.get_session()
            
            params = {
                'P': query,
                'DEFAULTOP': 'and'
            }
            
            # Note: This would require Tor proxy to work properly
            # For now, return empty results to avoid connection errors
            logger.info(f"TORCH search for '{query}' - requires Tor connection")
            
        except Exception as e:
            logger.error(f"TORCH search failed: {e}")
        
        return results
    
    async def close(self):
        """Close session"""
        if self.session and not self.session.closed:
            await self.session.close()
