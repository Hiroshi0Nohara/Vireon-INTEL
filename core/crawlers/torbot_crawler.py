"""
TorBot-style crawler implementation
Based on: https://github.com/DedSecInside/TorBoT
"""

import asyncio
import re
from typing import List, Dict, Any, Set
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from datetime import datetime

from .base_crawler import BaseCrawler

class TorBotCrawler(BaseCrawler):
    """
    TorBot-style fast .onion crawler
    Features:
    - Fast link tree building
    - Metadata extraction (titles, descriptions, emails)
    - Live link verification
    - Identity rotation support
    """
    
    def __init__(self, tor_manager=None):
        super().__init__(tor_manager)
        self.link_tree = {}
        self.live_links = set()
        self.dead_links = set()
        self.emails_found = set()
        
        # Email regex pattern
        self.email_pattern = re.compile(
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        )
        
        # Common file extensions to ignore
        self.ignore_extensions = {
            '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.ico', '.svg',
            '.css', '.js', '.pdf', '.zip', '.rar', '.exe', '.dmg'
        }
    
    async def crawl(self, start_url: str, max_depth: int = 2, max_pages: int = 50) -> List[Dict[str, Any]]:
        """
        Crawl starting from a URL and build link tree
        """
        print(f"🕷️ Starting TorBot crawl from: {start_url}")
        
        self.results = []
        self.link_tree = {}
        urls_to_crawl = [(start_url, 0)]  # (url, depth)
        crawled_count = 0
        
        while urls_to_crawl and crawled_count < max_pages:
            current_url, depth = urls_to_crawl.pop(0)
            
            if depth > max_depth or current_url in self.visited_urls:
                continue
            
            print(f"🔍 Crawling: {current_url} (depth: {depth})")
            
            # Fetch page
            page_data = await self.fetch_page(current_url)
            if not page_data:
                continue
            
            crawled_count += 1
            
            # Extract information
            extracted_data = await self.extract_page_data(page_data)
            self.results.append(extracted_data)
            
            # Add to link tree
            self.link_tree[current_url] = {
                'title': extracted_data.get('title', ''),
                'description': extracted_data.get('description', ''),
                'status': 'live',
                'depth': depth,
                'links': extracted_data.get('links', []),
                'emails': extracted_data.get('emails', []),
                'crawled_at': datetime.utcnow().isoformat()
            }
            
            # Extract links for next depth level
            if depth < max_depth:
                links = extracted_data.get('links', [])
                for link in links[:10]:  # Limit links per page
                    if self.should_crawl_url(link):
                        urls_to_crawl.append((link, depth + 1))
            
            # Rotate identity occasionally
            if crawled_count % 10 == 0 and self.tor_manager:
                print("🔄 Rotating Tor identity...")
                self.tor_manager.new_identity()
                await asyncio.sleep(3)
        
        print(f"✅ TorBot crawl completed: {len(self.results)} pages crawled")
        return self.results
    
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        Search is not implemented for TorBot crawler
        Use search engines instead
        """
        return []
    
    async def extract_page_data(self, page_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract comprehensive data from a page
        """
        url = page_data['url']
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            # Basic metadata
            metadata = await self.extract_metadata(content, url)
            
            # Extract links
            links = await self.extract_links(content, url)
            onion_links = [link for link in links if self.is_onion_url(link)]
            
            # Extract emails
            emails = self.extract_emails(content)
            self.emails_found.update(emails)
            
            # Extract contact information
            contacts = self.extract_contacts(content)
            
            # Extract forms
            forms = self.extract_forms(soup)
            
            # Check for common services/markets
            service_type = self.detect_service_type(content, soup)
            
            # Extract text content (first 1000 chars)
            text_content = soup.get_text()[:1000] if soup else ''
            
            extracted_data = {
                'url': url,
                'title': metadata.get('title', ''),
                'description': metadata.get('description', ''),
                'keywords': metadata.get('keywords', ''),
                'language': metadata.get('language', ''),
                'links': onion_links,
                'all_links': links,
                'emails': list(emails),
                'contacts': contacts,
                'forms': forms,
                'service_type': service_type,
                'content_length': len(content),
                'text_preview': text_content.strip(),
                'metadata': metadata,
                'status_code': page_data['status_code'],
                'response_headers': page_data['headers'],
                'crawled_at': datetime.utcnow().isoformat()
            }
            
            return extracted_data
            
        except Exception as e:
            print(f"Error extracting data from {url}: {e}")
            return {
                'url': url,
                'error': str(e),
                'status_code': page_data.get('status_code', 0),
                'crawled_at': datetime.utcnow().isoformat()
            }
    
    def extract_emails(self, content: str) -> Set[str]:
        """Extract email addresses from content"""
        emails = set()
        
        # Find emails with regex
        matches = self.email_pattern.findall(content)
        emails.update(matches)
        
        # Look for emails in common patterns
        email_patterns = [
            r'contact[:\s]+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
            r'email[:\s]+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
            r'mail[:\s]+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})',
        ]
        
        for pattern in email_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            emails.update(matches)
        
        return emails
    
    def extract_contacts(self, content: str) -> List[Dict[str, str]]:
        """Extract contact information"""
        contacts = []
        
        # Look for common contact patterns
        patterns = {
            'telegram': r'(?:telegram|tg)[\s:@]+(\w+)',
            'jabber': r'(?:jabber|xmpp)[\s:]+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+)',
            'wickr': r'(?:wickr)[\s:]+(\w+)',
            'signal': r'(?:signal)[\s:]+(\+?[0-9\s\-\(\)]+)',
            'pgp': r'(?:pgp|gpg)[\s:]+((?:[A-F0-9]{4}\s*){8,})',
            'bitcoin': r'(?:btc|bitcoin)[\s:]+((?:[13][a-km-zA-HJ-NP-Z1-9]{25,34})|(?:bc1[a-z0-9]{39,59}))',
            'monero': r'(?:xmr|monero)[\s:]+([48][0-9AB][1-9A-HJ-NP-Za-km-z]{93})'
        }
        
        for contact_type, pattern in patterns.items():
            matches = re.findall(pattern, content, re.IGNORECASE)
            for match in matches:
                contacts.append({
                    'type': contact_type,
                    'value': match.strip()
                })
        
        return contacts
    
    def extract_forms(self, soup: BeautifulSoup) -> List[Dict[str, Any]]:
        """Extract form information"""
        forms = []
        
        for form in soup.find_all('form'):
            form_data = {
                'method': form.get('method', 'get').upper(),
                'action': form.get('action', ''),
                'inputs': []
            }
            
            for input_tag in form.find_all(['input', 'textarea', 'select']):
                input_data = {
                    'type': input_tag.get('type', 'text'),
                    'name': input_tag.get('name', ''),
                    'placeholder': input_tag.get('placeholder', ''),
                    'required': input_tag.has_attr('required')
                }
                form_data['inputs'].append(input_data)
            
            forms.append(form_data)
        
        return forms
    
    def detect_service_type(self, content: str, soup: BeautifulSoup) -> str:
        """Detect the type of service/site"""
        content_lower = content.lower()
        
        # Marketplace indicators
        marketplace_keywords = ['buy', 'sell', 'price', 'cart', 'order', 'payment', 'bitcoin', 'escrow']
        if any(keyword in content_lower for keyword in marketplace_keywords):
            if 'drug' in content_lower or 'narcotic' in content_lower:
                return 'drug_marketplace'
            elif 'weapon' in content_lower or 'gun' in content_lower:
                return 'weapon_marketplace'
            else:
                return 'marketplace'
        
        # Forum indicators
        forum_keywords = ['forum', 'thread', 'post', 'reply', 'topic', 'board']
        if any(keyword in content_lower for keyword in forum_keywords):
            return 'forum'
        
        # Service indicators
        service_keywords = ['service', 'hire', 'offer', 'professional']
        if any(keyword in content_lower for keyword in service_keywords):
            return 'service'
        
        # Blog indicators
        blog_keywords = ['blog', 'article', 'news', 'journal']
        if any(keyword in content_lower for keyword in blog_keywords):
            return 'blog'
        
        # Wiki indicators
        if 'wiki' in content_lower:
            return 'wiki'
        
        # Check for common CMS indicators
        if soup and soup.find('meta', {'name': 'generator'}):
            generator = soup.find('meta', {'name': 'generator'}).get('content', '').lower()
            if 'wordpress' in generator:
                return 'wordpress_blog'
            elif 'drupal' in generator:
                return 'drupal_site'
        
        return 'unknown'
    
    def should_crawl_url(self, url: str) -> bool:
        """Determine if URL should be crawled"""
        if not url or not self.is_onion_url(url):
            return False
        
        # Check file extension
        parsed = urlparse(url)
        path = parsed.path.lower()
        
        for ext in self.ignore_extensions:
            if path.endswith(ext):
                return False
        
        # Skip if already visited or failed
        if url in self.visited_urls or url in self.failed_urls:
            return False
        
        return True
    
    async def verify_links(self, links: List[str]) -> Dict[str, str]:
        """
        Verify if links are live or dead
        Returns dict with url -> status mapping
        """
        print(f"🔗 Verifying {len(links)} links...")
        link_status = {}
        
        # Test links concurrently (in batches)
        batch_size = 5
        for i in range(0, len(links), batch_size):
            batch = links[i:i + batch_size]
            tasks = [self.check_link_status(link) for link in batch]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for link, result in zip(batch, results):
                if isinstance(result, Exception):
                    link_status[link] = 'error'
                else:
                    link_status[link] = result
        
        live_count = sum(1 for status in link_status.values() if status == 'live')
        print(f"✅ Link verification complete: {live_count}/{len(links)} live")
        
        return link_status
    
    async def check_link_status(self, url: str) -> str:
        """Check if a single link is live"""
        try:
            # Use HEAD request for faster checking
            if self.tor_manager and self.tor_manager.is_connected():
                session = await self.tor_manager.get_session()
                async with session.head(
                    url, 
                    proxy=f'http://{self.tor_manager.proxy_host}:{self.tor_manager.proxy_port}',
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if 200 <= response.status < 400:
                        self.live_links.add(url)
                        return 'live'
                    else:
                        self.dead_links.add(url)
                        return 'dead'
            else:
                session = await self.get_session()
                async with session.head(url, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    if 200 <= response.status < 400:
                        self.live_links.add(url)
                        return 'live'
                    else:
                        self.dead_links.add(url)
                        return 'dead'
                        
        except Exception:
            self.dead_links.add(url)
            return 'dead'
    
    def get_link_tree(self) -> Dict[str, Any]:
        """Get the complete link tree"""
        return {
            'tree': self.link_tree,
            'stats': {
                'total_pages': len(self.link_tree),
                'live_links': len(self.live_links),
                'dead_links': len(self.dead_links),
                'emails_found': len(self.emails_found),
                'unique_domains': len(set(self.extract_domain(url) for url in self.link_tree.keys()))
            },
            'emails': list(self.emails_found)
        }
