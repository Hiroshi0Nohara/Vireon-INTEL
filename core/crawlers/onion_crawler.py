"""
Onion crawler for comprehensive site crawling
Advanced crawler for .onion sites with link discovery
"""

import asyncio
import aiohttp
from typing import List, Dict, Any, Set, Optional
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime
import re
import hashlib

class OnionCrawler:
    """
    Comprehensive .onion site crawler
    Features:
    - Recursive link discovery
    - Content extraction
    - Metadata collection
    - Email and contact extraction
    - Depth-limited crawling
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.session = None
        self.visited_urls = set()
        
        # Crawling configuration
        self.max_depth = 3
        self.max_pages = 100
        self.delay_between_requests = 1.0
        
        # Content filters
        self.excluded_extensions = {
            '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.svg',
            '.pdf', '.doc', '.docx', '.xls', '.xlsx',
            '.zip', '.rar', '.tar', '.gz', '.mp3', '.mp4', '.avi'
        }
    
    async def crawl_site(self, start_url: str, max_depth: int = 3, max_pages: int = 50) -> List[Dict[str, Any]]:
        """Crawl a site starting from the given URL"""
        print(f"🕸️ Crawling site: {start_url}")
        
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.visited_urls.clear()
        
        results = []
        queue = [(start_url, 0)]  # (url, depth)
        
        while queue and len(results) < max_pages:
            url, depth = queue.pop(0)
            
            if url in self.visited_urls or depth > max_depth:
                continue
            
            if self.should_skip_url(url):
                continue
            
            try:
                # Crawl the page
                page_data = await self.crawl_page(url, depth)
                if page_data:
                    results.append(page_data)
                    
                    # Add discovered links to queue
                    for link in page_data.get('links', []):
                        if link not in self.visited_urls and depth + 1 <= max_depth:
                            queue.append((link, depth + 1))
                
                # Rate limiting
                await asyncio.sleep(self.delay_between_requests)
                
            except Exception as e:
                print(f"Error crawling {url}: {e}")
                continue
        
        print(f"✅ Crawling complete: {len(results)} pages discovered")
        return results
    
    async def crawl_page(self, url: str, depth: int) -> Optional[Dict[str, Any]]:
        """Crawl a single page and extract information"""
        if url in self.visited_urls:
            return None
        
        self.visited_urls.add(url)
        
        try:
            # Fetch page content
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status != 200:
                    return None
                
                content = await response.text()
                content_hash = hashlib.md5(content.encode()).hexdigest()
                
                # Parse content
                soup = BeautifulSoup(content, 'html.parser')
                
                # Extract page information
                page_data = {
                    'url': url,
                    'depth': depth,
                    'title': self.extract_title(soup),
                    'description': self.extract_description(soup),
                    'content': self.extract_text_content(soup),
                    'links': self.extract_links(soup, url),
                    'emails': self.extract_emails(content),
                    'metadata': self.extract_metadata(soup, response),
                    'status_code': response.status,
                    'content_hash': content_hash,
                    'crawled_at': datetime.utcnow().isoformat()
                }
                
                return page_data
                
        except Exception as e:
            print(f"Failed to crawl {url}: {e}")
            return None
    
    def extract_title(self, soup: BeautifulSoup) -> str:
        """Extract page title"""
        title_elem = soup.find('title')
        if title_elem:
            return title_elem.get_text().strip()
        
        # Try h1 as fallback
        h1_elem = soup.find('h1')
        if h1_elem:
            return h1_elem.get_text().strip()
        
        return 'No Title'
    
    def extract_description(self, soup: BeautifulSoup) -> str:
        """Extract page description"""
        # Check meta description
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            return meta_desc['content'].strip()
        
        # Try first paragraph
        first_p = soup.find('p')
        if first_p:
            desc = first_p.get_text().strip()
            if len(desc) > 20:
                return desc[:200] + '...' if len(desc) > 200 else desc
        
        return 'No description available'
    
    def extract_text_content(self, soup: BeautifulSoup) -> str:
        """Extract clean text content from page"""
        # Remove script and style elements
        for script in soup(['script', 'style', 'nav', 'header', 'footer']):
            script.decompose()
        
        # Get text content
        text = soup.get_text()
        
        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Limit content length
        return text[:2000] + '...' if len(text) > 2000 else text
    
    def extract_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Extract and normalize links from page"""
        links = []
        seen_links = set()
        
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            
            # Skip empty links and fragments
            if not href or href.startswith('#') or href.startswith('javascript:'):
                continue
            
            # Convert relative URLs to absolute
            full_url = urljoin(base_url, href)
            
            # Normalize URL
            parsed = urlparse(full_url)
            if parsed.scheme in ['http', 'https']:
                normalized_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                
                if normalized_url not in seen_links:
                    seen_links.add(normalized_url)
                    links.append(normalized_url)
        
        return links[:20]  # Limit number of links
    
    def extract_emails(self, content: str) -> List[str]:
        """Extract email addresses from content"""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, content, re.IGNORECASE)
        
        # Remove duplicates and validate
        unique_emails = []
        for email in set(emails):
            if self.is_valid_email(email):
                unique_emails.append(email.lower())
        
        return unique_emails
    
    def is_valid_email(self, email: str) -> bool:
        """Basic email validation"""
        if not email or '@' not in email:
            return False
        
        # Basic format check
        parts = email.split('@')
        if len(parts) != 2:
            return False
        
        local, domain = parts
        if not local or not domain or '.' not in domain:
            return False
        
        return True
    
    def extract_metadata(self, soup: BeautifulSoup, response) -> Dict[str, Any]:
        """Extract various metadata from page"""
        metadata = {}
        
        # Meta tags
        for meta in soup.find_all('meta'):
            name = meta.get('name') or meta.get('property')
            content = meta.get('content')
            
            if name and content:
                metadata[name] = content
        
        # Response headers
        metadata['headers'] = dict(response.headers)
        
        # Content analysis
        metadata['has_forms'] = len(soup.find_all('form')) > 0
        metadata['has_images'] = len(soup.find_all('img')) > 0
        metadata['has_scripts'] = len(soup.find_all('script')) > 0
        metadata['link_count'] = len(soup.find_all('a'))
        
        # Language detection
        html_tag = soup.find('html')
        if html_tag and html_tag.get('lang'):
            metadata['language'] = html_tag['lang']
        
        return metadata
    
    def should_skip_url(self, url: str) -> bool:
        """Determine if URL should be skipped"""
        try:
            parsed = urlparse(url)
            
            # Check file extension
            path = parsed.path.lower()
            for ext in self.excluded_extensions:
                if path.endswith(ext):
                    return True
            
            # Skip non-HTTP(S) URLs
            if parsed.scheme not in ['http', 'https']:
                return True
            
            return False
            
        except:
            return True
    
    async def get_session(self):
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30, connect=10)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    def get_crawl_stats(self) -> Dict[str, Any]:
        """Get crawling statistics"""
        return {
            'total_visited': len(self.visited_urls),
            'max_depth': self.max_depth,
            'max_pages': self.max_pages,
            'visited_urls': list(self.visited_urls)
        }
    
    async def close(self):
        """Close the session"""
        if self.session and not self.session.closed:
            await self.session.close()