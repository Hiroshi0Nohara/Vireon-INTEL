"""
Ahmia search engine implementation
Ahmia.fi - Tor hidden service search engine
"""

import asyncio
import re
import aiohttp
import logging
from typing import List, Dict, Any, Optional
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup
from datetime import datetime

logger = logging.getLogger(__name__)

class AhmiaSearch:
    """
    Ahmia.fi search engine for .onion sites
    Features:
    - Query-based search
    - Result parsing and metadata extraction
    - Rate limiting and error handling
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.base_url = "https://ahmia.fi"
        self.search_url = f"{self.base_url}/search/"
        self.session = None
        
        # Results cache
        self.search_cache = {}
        
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """Search Ahmia for given query"""
        print(f"🔍 Searching Ahmia for: {query}")
        
        # Check cache first
        cache_key = f"{query}_{max_results}"
        if cache_key in self.search_cache:
            print("📋 Using cached results")
            return self.search_cache[cache_key]
        
        results = []
        
        try:
            session = await self.get_session()
            
            params = {'q': query}
            
            async with session.get(self.search_url, params=params) as response:
                if response.status == 200:
                    html = await response.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Find search results. Cross-verified against OnionSearch:
                    # Ahmia renders each result as <li class=result><h4><a href=redirect_url...>.
                    result_items = soup.find_all('li', class_='result')
                    
                    for item in result_items[:max_results]:
                        try:
                            title_elem = item.find('h4')
                            desc_elem = item.find('p')
                            url = ''
                            # Prefer the OnionSearch-verified redirect_url extraction.
                            a = item.find('a', href=True)
                            if a:
                                href = a['href']
                                if 'redirect_url=' in href:
                                    try:
                                        from urllib.parse import unquote
                                        url = unquote(href.split('redirect_url=')[1])
                                    except Exception:
                                        url = href.split('redirect_url=')[1]
                                else:
                                    url = href
                            # Fallback: cite element text (visible onion URL).
                            if not url:
                                link_elem = item.find('cite')
                                url = link_elem.get_text().strip() if link_elem else ''
                            if title_elem and url:
                                result = {
                                    'title': title_elem.get_text().strip(),
                                    'url': url,
                                    'description': desc_elem.get_text().strip() if desc_elem else '',
                                    'source': 'ahmia',
                                    'query': query,
                                    'found_at': datetime.utcnow().isoformat()
                                }
                                results.append(result)
                        except Exception as e:
                            logger.error(f"Error parsing result: {e}")
                            continue
                            
        except Exception as e:
            logger.error(f"Ahmia search failed: {e}")
        
        # Cache results
        self.search_cache[cache_key] = results
        print(f"✅ Ahmia search completed: {len(results)} results")
        return results
    
    async def close(self):
        """Close session"""
        if self.session and not self.session.closed:
            await self.session.close()
    
    def clear_cache(self):
        """Clear search results cache"""
        self.search_cache.clear()
        print("🗑️ Ahmia search cache cleared")
    
    def get_search_statistics(self) -> Dict[str, Any]:
        """Get search statistics"""
        total_searches = len(self.search_cache)
        total_results = sum(len(results) for results in self.search_cache.values())
        
        return {
            'total_searches': total_searches,
            'total_results': total_results,
            'average_results_per_search': total_results / total_searches if total_searches > 0 else 0,
            'cache_size': total_searches
        }

    async def search_page(self, query: str, page: int = 1) -> List[Dict[str, Any]]:
        """
        Search a specific page of Ahmia results
        """
        try:
            # Construct search URL
            encoded_query = quote_plus(query)
            if page > 1:
                search_url = f"{self.search_url}?q={encoded_query}&page={page}"
            else:
                search_url = f"{self.search_url}?q={encoded_query}"
            
            print(f"🌐 Fetching: {search_url}")
            
            # Fetch search results page
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(search_url)
            else:
                # Fallback to regular request for Ahmia (clearnet)
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    response = await session.get(search_url)
            
            async with response:
                if response.status != 200:
                    print(f"❌ HTTP {response.status} for Ahmia search")
                    return []
                
                content = await response.text()
                return self.parse_search_results(content, query)
        
        except Exception as e:
            print(f"❌ Ahmia search error: {e}")
            return []
    
    def parse_search_results(self, html_content: str, query: str) -> List[Dict[str, Any]]:
        """
        Parse Ahmia search results HTML
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            results = []
            
            # Find result containers
            result_containers = soup.find_all(['div', 'li'], class_=lambda x: x and any(
                keyword in x.lower() for keyword in ['result', 'item', 'search']
            ))
            
            # If no specific containers found, look for links to .onion
            if not result_containers:
                # Look for all links containing .onion
                onion_links = soup.find_all('a', href=lambda x: x and '.onion' in str(x))
                
                for link in onion_links:
                    try:
                        url = link.get('href', '')
                        title = link.get_text().strip()
                        
                        # Get surrounding text as description
                        parent = link.find_parent(['div', 'li', 'p'])
                        description = ''
                        if parent:
                            description = parent.get_text().strip()
                            # Clean up description
                            description = ' '.join(description.split())[:300]
                        
                        if url and title:
                            results.append({
                                'url': url,
                                'title': title,
                                'description': description,
                                'search_engine': 'ahmia',
                                'query': query,
                                'found_at': datetime.utcnow().isoformat()
                            })
                            
                    except Exception as e:
                        print(f"Error parsing result: {e}")
                        continue
            
            else:
                # Parse structured results
                for container in result_containers:
                    try:
                        result_data = self.extract_result_data(container, query)
                        if result_data:
                            results.append(result_data)
                    except Exception as e:
                        print(f"Error extracting result: {e}")
                        continue
            
            # Additional parsing - look for specific Ahmia result patterns
            if not results:
                results = self.parse_ahmia_specific_format(soup, query)
            
            print(f"📊 Parsed {len(results)} results from Ahmia")
            return results
            
        except Exception as e:
            print(f"❌ Error parsing Ahmia results: {e}")
            return []
    
    def extract_result_data(self, container, query: str) -> Optional[Dict[str, Any]]:
        """
        Extract data from a result container
        """
        try:
            # Find title/link
            title_link = container.find('a', href=True)
            if not title_link:
                return None
            
            url = title_link.get('href', '')
            title = title_link.get_text().strip()
            
            # Ensure it's a .onion URL
            if '.onion' not in url:
                return None
            
            # Find description
            description = ''
            
            # Look for description in various ways
            desc_elem = container.find(['p', 'div', 'span'], class_=lambda x: x and any(
                keyword in x.lower() for keyword in ['desc', 'snippet', 'summary']
            ))
            
            if desc_elem:
                description = desc_elem.get_text().strip()
            else:
                # Get all text from container, remove title
                all_text = container.get_text()
                description = all_text.replace(title, '').strip()
            
            # Clean description
            description = ' '.join(description.split())[:300]
            
            # Extract additional metadata if available
            metadata = self.extract_metadata_from_container(container)
            
            return {
                'url': url,
                'title': title,
                'description': description,
                'search_engine': 'ahmia',
                'query': query,
                'metadata': metadata,
                'found_at': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            print(f"Error extracting result data: {e}")
            return None
    
    def parse_ahmia_specific_format(self, soup: BeautifulSoup, query: str) -> List[Dict[str, Any]]:
        """
        Parse Ahmia's specific HTML format
        """
        results = []
        
        try:
            # Look for Ahmia's specific result structure
            search_results = soup.find('div', {'id': 'search-result'}) or soup.find('div', class_='search-results')
            
            if search_results:
                # Find all result items
                result_items = search_results.find_all(['div', 'article'], class_=lambda x: x and 'result' in x.lower())
                
                for item in result_items:
                    try:
                        # Extract URL
                        link = item.find('a', href=lambda x: x and '.onion' in str(x))
                        if not link:
                            continue
                        
                        url = link.get('href', '')
                        title = link.get_text().strip()
                        
                        # Extract description
                        desc_div = item.find('div', class_=lambda x: x and 'desc' in x.lower()) or \
                                  item.find('p') or item.find('span')
                        
                        description = ''
                        if desc_div:
                            description = desc_div.get_text().strip()
                        
                        # Extract date if available
                        date_elem = item.find(class_=lambda x: x and 'date' in x.lower())
                        indexed_date = date_elem.get_text().strip() if date_elem else ''
                        
                        if url and title:
                            results.append({
                                'url': url,
                                'title': title,
                                'description': description,
                                'indexed_date': indexed_date,
                                'search_engine': 'ahmia',
                                'query': query,
                                'found_at': datetime.utcnow().isoformat()
                            })
                            
                    except Exception as e:
                        print(f"Error parsing Ahmia result item: {e}")
                        continue
            
            # Fallback: Look for any .onion links in the page
            if not results:
                onion_pattern = re.compile(r'https?://[a-zA-Z0-9]{16,56}\.onion[^\s]*')
                onion_matches = onion_pattern.findall(str(soup))
                
                for match in set(onion_matches):  # Remove duplicates
                    # Try to find context for each URL
                    url_context = self.find_url_context(soup, match)
                    
                    results.append({
                        'url': match,
                        'title': url_context.get('title', match),
                        'description': url_context.get('description', ''),
                        'search_engine': 'ahmia',
                        'query': query,
                        'found_at': datetime.utcnow().isoformat()
                    })
            
        except Exception as e:
            print(f"Error in Ahmia-specific parsing: {e}")
        
        return results
    
    def find_url_context(self, soup: BeautifulSoup, url: str) -> Dict[str, str]:
        """
        Find context (title, description) for a URL in the page
        """
        context = {'title': '', 'description': ''}
        
        try:
            # Find the element containing this URL
            url_elem = soup.find('a', href=url) or soup.find(string=lambda text: url in str(text))
            
            if url_elem:
                # If it's a link, get the text
                if hasattr(url_elem, 'get_text'):
                    context['title'] = url_elem.get_text().strip()
                
                # Find parent container for description
                if hasattr(url_elem, 'find_parent'):
                    parent = url_elem.find_parent(['div', 'li', 'p', 'article'])
                    if parent:
                        full_text = parent.get_text().strip()
                        # Remove the URL and title to get description
                        description = full_text.replace(url, '').replace(context['title'], '').strip()
                        context['description'] = ' '.join(description.split())[:200]
        
        except Exception as e:
            print(f"Error finding URL context: {e}")
        
        return context
    
    def extract_metadata_from_container(self, container) -> Dict[str, Any]:
        """
        Extract additional metadata from result container
        """
        metadata = {}
        
        try:
            # Look for date information
            date_elem = container.find(class_=lambda x: x and any(
                keyword in x.lower() for keyword in ['date', 'time', 'updated', 'indexed']
            ))
            if date_elem:
                metadata['indexed_date'] = date_elem.get_text().strip()
            
            # Look for category/tags
            tag_elem = container.find(class_=lambda x: x and any(
                keyword in x.lower() for keyword in ['tag', 'category', 'label']
            ))
            if tag_elem:
                metadata['category'] = tag_elem.get_text().strip()
            
            # Look for language
            lang_elem = container.find(class_=lambda x: x and 'lang' in x.lower())
            if lang_elem:
                metadata['language'] = lang_elem.get_text().strip()
            
        except Exception as e:
            print(f"Error extracting metadata: {e}")
        
        return metadata
    
    async def get_site_info(self, onion_url: str) -> Dict[str, Any]:
        """
        Get additional information about a specific .onion site from Ahmia
        """
        try:
            # Ahmia's site info URL format
            site_info_url = f"{self.base_url}/stats/{onion_url.replace('http://', '').replace('https://', '')}"
            
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(site_info_url)
            else:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    response = await session.get(site_info_url)
            
            async with response:
                if response.status == 200:
                    content = await response.text()
                    return self.parse_site_info(content, onion_url)
                else:
                    return {'error': f'HTTP {response.status}'}
        
        except Exception as e:
            print(f"Error getting site info: {e}")
            return {'error': str(e)}
    
    def parse_site_info(self, html_content: str, onion_url: str) -> Dict[str, Any]:
        """
        Parse site information from Ahmia
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            
            info = {
                'url': onion_url,
                'title': '',
                'description': '',
                'last_seen': '',
                'first_seen': '',
                'status': 'unknown',
                'language': '',
                'categories': []
            }
            
            # Extract title
            title_elem = soup.find('h1') or soup.find('title')
            if title_elem:
                info['title'] = title_elem.get_text().strip()
            
            # Extract description
            desc_elem = soup.find('meta', {'name': 'description'}) or \
                       soup.find(class_=lambda x: x and 'desc' in x.lower())
            if desc_elem:
                info['description'] = desc_elem.get('content', '') or desc_elem.get_text().strip()
            
            # Look for status information
            if 'online' in html_content.lower():
                info['status'] = 'online'
            elif 'offline' in html_content.lower():
                info['status'] = 'offline'
            
            # Extract dates
            date_pattern = re.compile(r'\d{4}-\d{2}-\d{2}')
            dates = date_pattern.findall(html_content)
            if dates:
                info['last_seen'] = dates[-1]  # Most recent
                info['first_seen'] = dates[0]   # Earliest
            
            return info
            
        except Exception as e:
            print(f"Error parsing site info: {e}")
            return {'error': str(e)}
    
    def clear_cache(self):
        """Clear search results cache"""
        self.search_cache.clear()
        print("🗑️ Ahmia search cache cleared")
    
    def get_search_statistics(self) -> Dict[str, Any]:
        """Get search statistics"""
        total_searches = len(self.search_cache)
        total_results = sum(len(results) for results in self.search_cache.values())
        
        return {
            'total_searches': total_searches,
            'total_results': total_results,
            'average_results_per_search': total_results / total_searches if total_searches > 0 else 0,
            'cache_size': total_searches
        }
    async def get_session(self):
        """Get aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
