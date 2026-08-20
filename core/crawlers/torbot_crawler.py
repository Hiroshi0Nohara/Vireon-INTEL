"""
TorBot crawler implementation
Fast .onion crawler with link tree building and metadata extraction
"""

import asyncio
import aiohttp
from typing import List, Dict, Any, Set, Optional
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime
import re
import hashlib

class TorBotCrawler:
    """
    TorBot-style crawler for .onion sites
    Features:
    - Fast link discovery
    - Link tree building
    - Metadata extraction
    - Email extraction
    - Live link verification
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.session = None
        self.link_tree = {}
        self.visited_urls = set()
        self.discovered_emails = set()
        
        # Crawling configuration
        self.max_depth = 3
        self.max_pages = 100
        self.delay_between_requests = 1.0
        
        # Email extraction pattern
        self.email_pattern = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
    
    async def crawl(self, start_url: str, max_depth: int = 3, max_pages: int = 50) -> Dict[str, Any]:
        """Main crawling function"""
        print(f"🤖 Starting TorBot crawl: {start_url}")
        
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.link_tree.clear()
        self.visited_urls.clear()
        self.discovered_emails.clear()
        
        # Start crawling
        await self._crawl_recursive(start_url, 0)
        
        # Generate results
        results = {
            'start_url': start_url,
            'crawl_stats': {
                'total_links': len(self.link_tree),
                'total_visited': len(self.visited_urls),
                'total_emails': len(self.discovered_emails),
                'max_depth': max_depth,
                'max_pages': max_pages
            },
            'link_tree': self.link_tree,
            'discovered_emails': list(self.discovered_emails),
            'crawled_at': datetime.utcnow().isoformat()
        }
        
        print(f"✅ TorBot crawl complete: {len(self.link_tree)} links, {len(self.discovered_emails)} emails")
        return results
    
    async def _crawl_recursive(self, url: str, depth: int):
        """Recursively crawl pages"""
        if (url in self.visited_urls or 
            depth > self.max_depth or 
            len(self.visited_urls) >= self.max_pages):
            return
        
        try:
            # Mark as visited
            self.visited_urls.add(url)
            
            # Fetch page content
            page_data = await self._fetch_page(url)
            if not page_data:
                return
            
            # Store in link tree
            self.link_tree[url] = {
                'title': page_data['title'],
                'description': page_data['description'],
                'status': page_data['status'],
                'links': page_data['links'],
                'emails': page_data['emails'],
                'metadata': page_data['metadata'],
                'depth': depth,
                'crawled_at': datetime.utcnow().isoformat()
            }
            
            # Add emails to global set
            self.discovered_emails.update(page_data['emails'])
            
            # Crawl discovered links
            for link in page_data['links'][:10]:  # Limit links per page
                if self._should_crawl_link(link):
                    await asyncio.sleep(self.delay_between_requests)
                    await self._crawl_recursive(link, depth + 1)
                    
        except Exception as e:
            print(f"Error crawling {url}: {e}")
            # Store error in link tree
            self.link_tree[url] = {
                'title': 'Error',
                'description': f'Crawl failed: {str(e)}',
                'status': 'error',
                'links': [],
                'emails': [],
                'metadata': {},
                'depth': depth,
                'error': str(e),
                'crawled_at': datetime.utcnow().isoformat()
            }
    
    async def _fetch_page(self, url: str) -> Optional[Dict[str, Any]]:
        """Fetch and parse a single page"""
        try:
            # Make request through Tor if available
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status != 200:
                    return {
                        'title': f'HTTP {response.status}',
                        'description': f'Request failed with status {response.status}',
                        'status': 'error',
                        'links': [],
                        'emails': [],
                        'metadata': {'status_code': response.status}
                    }
                
                content = await response.text()
                return self._parse_page_content(content, url, response.status)
                
        except Exception as e:
            print(f"Failed to fetch {url}: {e}")
            return None
    
    def _parse_page_content(self, content: str, url: str, status_code: int) -> Dict[str, Any]:
        """Parse page content and extract information"""
        soup = BeautifulSoup(content, 'html.parser')
        
        # Extract title
        title = self._extract_title(soup)
        
        # Extract description
        description = self._extract_description(soup)
        
        # Extract links
        links = self._extract_links(soup, url)
        
        # Extract emails
        emails = self._extract_emails(content)
        
        # Extract metadata
        metadata = self._extract_metadata(soup, status_code)
        
        return {
            'title': title,
            'description': description,
            'status': 'active' if status_code == 200 else 'error',
            'links': links,
            'emails': emails,
            'metadata': metadata
        }
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title"""
        title_elem = soup.find('title')
        if title_elem:
            title = title_elem.get_text().strip()
            return title[:100] if len(title) > 100 else title
        
        # Fallback to h1
        h1_elem = soup.find('h1')
        if h1_elem:
            title = h1_elem.get_text().strip()
            return title[:100] if len(title) > 100 else title
        
        return 'No Title'
    
    def _extract_description(self, soup: BeautifulSoup) -> str:
        """Extract page description"""
        # Check meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            desc = meta_desc['content'].strip()
            return desc[:200] if len(desc) > 200 else desc
        
        # Try first paragraph
        first_p = soup.find('p')
        if first_p:
            desc = first_p.get_text().strip()
            if len(desc) > 20:
                return desc[:200] if len(desc) > 200 else desc
        
        return 'No description available'
    
    def _extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract and normalize links"""
        links = []
        seen_links = set()
        
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            
            # Skip empty links, fragments, and javascript
            if not href or href.startswith('#') or href.startswith('javascript:'):
                continue
            
            # Convert relative URLs to absolute
            try:
                full_url = urljoin(base_url, href)
                parsed = urlparse(full_url)
                
                # Only include HTTP(S) URLs
                if parsed.scheme in ['http', 'https']:
                    if full_url not in seen_links:
                        seen_links.add(full_url)
                        links.append(full_url)
            except:
                continue
        
        return links[:20]  # Limit links per page
    
    def _extract_emails(self, content: str) -> List[str]:
        """Extract email addresses from content"""
        emails = self.email_pattern.findall(content)
        
        # Clean and validate emails
        valid_emails = []
        for email in set(emails):  # Remove duplicates
            email = email.lower().strip()
            if self._is_valid_email(email):
                valid_emails.append(email)
        
        return valid_emails
    
    def _is_valid_email(self, email: str) -> bool:
        """Basic email validation"""
        if not email or '@' not in email:
            return False
        
        parts = email.split('@')
        if len(parts) != 2:
            return False
        
        local, domain = parts
        if not local or not domain or '.' not in domain:
            return False
        
        # Check for suspicious patterns
        if '..' in email or email.startswith('.') or email.endswith('.'):
            return False
        
        return True
    
    def _extract_metadata(self, soup: BeautifulSoup, status_code: int) -> Dict[str, Any]:
        """Extract page metadata"""
        metadata = {
            'status_code': status_code,
            'has_forms': len(soup.find_all('form')) > 0,
            'has_images': len(soup.find_all('img')) > 0,
            'has_scripts': len(soup.find_all('script')) > 0,
            'link_count': len(soup.find_all('a')),
            'word_count': len(soup.get_text().split())
        }
        
        # Extract meta tags
        for meta in soup.find_all('meta'):
            name = meta.get('name') or meta.get('property')
            content = meta.get('content')
            
            if name and content and name.lower() in ['keywords', 'author', 'generator']:
                metadata[name.lower()] = content
        
        # Language detection
        html_tag = soup.find('html')
        if html_tag and html_tag.get('lang'):
            metadata['language'] = html_tag['lang']
        
        return metadata
    
    def _should_crawl_link(self, url: str) -> bool:
        """Determine if a link should be crawled"""
        try:
            parsed = urlparse(url)
            
            # Skip non-HTTP(S) URLs
            if parsed.scheme not in ['http', 'https']:
                return False
            
            # Skip file extensions we don't want
            path = parsed.path.lower()
            skip_extensions = [
                '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg',
                '.pdf', '.doc', '.docx', '.xls', '.xlsx',
                '.zip', '.rar', '.tar', '.gz', '.mp3', '.mp4', '.avi'
            ]
            
            for ext in skip_extensions:
                if path.endswith(ext):
                    return False
            
            return True
            
        except:
            return False
    
    async def get_session(self):
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30, connect=10)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session

    async def probe_exposures(self, url: str) -> Dict[str, Any]:
        """Probe for exposed dev/config endpoints (cross-verified against TorBoT).

        TorBoT checks a target for publicly-exposed `.git`, `.svn`, `.htaccess`
        and `robots.txt`. This reports which are exposed and captures any
        leaked config/robots content. Purely passive HEAD/GET checks.
        """
        base = url.rstrip('/')
        probes = {
            '.git/config': 'git_config',
            '.svn/entries': 'svn_entries',
            '.htaccess': 'htaccess',
            'robots.txt': 'robots_txt',
            'web.config': 'web_config',
        }
        result = {'exposed': [], 'content': {}, 'checked_at': datetime.utcnow().isoformat()}
        session = await self.get_session()
        for path, key in probes.items():
            try:
                async with session.get(f"{base}/{path}",
                                       timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        body = await resp.text()
                        # A 200 with a small, non-HTML body strongly indicates exposure.
                        is_html = '<html' in body[:200].lower() or '<!doctype' in body[:200].lower()
                        if body.strip() and not is_html:
                            result['exposed'].append({'path': path, 'key': key})
                            result['content'][key] = body[:2000]
                        elif resp.status == 200:
                            result['exposed'].append({'path': path, 'key': key,
                                                      'note': '200 but HTML (likely soft-404)'})
            except Exception:
                continue
        return result

    def extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            parsed = urlparse(url)
            return parsed.netloc
        except:
            return ''
    
    def get_crawl_summary(self) -> Dict[str, Any]:
        """Get summary of crawl results"""
        return {
            'statistics': {
                'total_links': len(self.link_tree),
                'visited_pages': len(self.visited_urls),
                'discovered_emails': len(self.discovered_emails),
                'unique_domains': len(set(self.extract_domain(url) for url in self.link_tree.keys()))
            },
            'emails': list(self.discovered_emails),
            'active_links': [url for url, data in self.link_tree.items() if data.get('status') == 'active'],
            'error_links': [url for url, data in self.link_tree.items() if data.get('status') == 'error']
        }
    
    async def close(self):
        """Close the session"""
        if self.session and not self.session.closed:
            await self.session.close()