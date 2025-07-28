"""
Forum scraping for dark web forums
Specialized scraper for forum posts and threads
"""

import asyncio
import aiohttp
from typing import List, Dict, Any, Optional
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime
import re

class ForumScraper:
    """
    Specialized scraper for dark web forums
    Features:
    - Thread and post extraction
    - Author information
    - Timestamp parsing
    - Content analysis
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.session = None
        
        # Common forum patterns
        self.forum_patterns = {
            'thread_indicators': [
                'thread', 'topic', 'discussion', 'post',
                'reply', 'forum', 'board', 'subforum'
            ],
            'author_patterns': [
                r'by\s+([^\s]+)',
                r'author[:\s]+([^\s]+)',
                r'posted\s+by\s+([^\s]+)',
                r'user[:\s]+([^\s]+)'
            ],
            'date_patterns': [
                r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}',
                r'\d{4}-\d{2}-\d{2}',
                r'\w+\s+\d{1,2},\s+\d{4}'
            ]
        }
    
    async def scrape_forum(self, url: str, max_threads: int = 50) -> List[Dict[str, Any]]:
        """Scrape forum for threads and posts"""
        print(f"🏛️ Scraping forum: {url}")
        
        try:
            # Fetch forum page
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status == 200:
                    content = await response.text()
                    return self.parse_forum_content(content, url)
                else:
                    return []
                    
        except Exception as e:
            print(f"Forum scraping failed for {url}: {e}")
            return []
    
    def parse_forum_content(self, content: str, base_url: str) -> List[Dict[str, Any]]:
        """Parse forum content to extract posts"""
        soup = BeautifulSoup(content, 'html.parser')
        posts = []
        
        # Try different forum layouts
        post_elements = self.find_post_elements(soup)
        
        for element in post_elements:
            post_data = self.extract_post_data(element, base_url)
            if post_data:
                posts.append(post_data)
        
        return posts
    
    def find_post_elements(self, soup: BeautifulSoup) -> List:
        """Find post elements using various selectors"""
        post_elements = []
        
        # Common forum post selectors
        selectors = [
            'div[class*="post"]',
            'div[class*="thread"]',
            'div[class*="message"]',
            'article',
            'div[id*="post"]',
            'li[class*="post"]',
            'tr[class*="post"]'
        ]
        
        for selector in selectors:
            elements = soup.select(selector)
            if elements:
                post_elements.extend(elements)
                break
        
        # If no specific selectors work, try generic approach
        if not post_elements:
            # Look for divs with text content that look like posts
            divs = soup.find_all('div')
            for div in divs:
                text = div.get_text().strip()
                if len(text) > 50 and self.looks_like_post(text):
                    post_elements.append(div)
        
        return post_elements[:50]  # Limit results
    
    def extract_post_data(self, element, base_url: str) -> Optional[Dict[str, Any]]:
        """Extract data from a single post element"""
        try:
            # Extract text content
            content = element.get_text().strip()
            
            if len(content) < 10:  # Skip very short content
                return None
            
            # Extract author
            author = self.extract_author(element)
            
            # Extract timestamp
            timestamp = self.extract_timestamp(element)
            
            # Extract title if available
            title = self.extract_title(element)
            
            # Extract links
            links = self.extract_links(element, base_url)
            
            # Generate post URL if possible
            post_url = self.extract_post_url(element, base_url)
            
            return {
                'content': content[:1000],  # Limit content length
                'author': author,
                'title': title,
                'timestamp': timestamp,
                'post_url': post_url,
                'links': links,
                'forum_url': base_url,
                'extracted_at': datetime.utcnow().isoformat()
            }
            
        except Exception as e:
            print(f"Error extracting post data: {e}")
            return None
    
    def extract_author(self, element) -> str:
        """Extract author from post element"""
        # Check for author-specific classes
        author_selectors = [
            '.author', '.username', '.user', '.poster',
            '[class*="author"]', '[class*="user"]'
        ]
        
        for selector in author_selectors:
            author_elem = element.select_one(selector)
            if author_elem:
                return author_elem.get_text().strip()
        
        # Use regex patterns on text content
        text = element.get_text()
        for pattern in self.forum_patterns['author_patterns']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return 'Unknown'
    
    def extract_timestamp(self, element) -> Optional[str]:
        """Extract timestamp from post element"""
        # Check for time-specific attributes and classes
        time_selectors = [
            'time', '.date', '.timestamp', '.time',
            '[datetime]', '[class*="date"]', '[class*="time"]'
        ]
        
        for selector in time_selectors:
            time_elem = element.select_one(selector)
            if time_elem:
                # Check for datetime attribute
                if time_elem.get('datetime'):
                    return time_elem['datetime']
                return time_elem.get_text().strip()
        
        # Use regex patterns on text content
        text = element.get_text()
        for pattern in self.forum_patterns['date_patterns']:
            match = re.search(pattern, text)
            if match:
                return match.group(0)
        
        return None
    
    def extract_title(self, element) -> str:
        """Extract title from post element"""
        # Check for title-specific elements
        title_selectors = [
            'h1', 'h2', 'h3', 'h4', '.title', '.subject',
            '[class*="title"]', '[class*="subject"]'
        ]
        
        for selector in title_selectors:
            title_elem = element.select_one(selector)
            if title_elem:
                title = title_elem.get_text().strip()
                if len(title) > 5:  # Valid title length
                    return title
        
        # Try to extract first line as title
        text = element.get_text().strip()
        first_line = text.split('\n')[0].strip()
        if 10 < len(first_line) < 100:
            return first_line
        
        return ''
    
    def extract_links(self, element, base_url: str) -> List[str]:
        """Extract links from post element"""
        links = []
        
        for link in element.find_all('a', href=True):
            href = link['href']
            # Convert relative URLs to absolute
            full_url = urljoin(base_url, href)
            links.append(full_url)
        
        return links[:10]  # Limit number of links
    
    def extract_post_url(self, element, base_url: str) -> str:
        """Try to determine the specific post URL"""
        # Check for post ID in attributes
        post_id = element.get('id') or element.get('data-post-id')
        if post_id:
            return f"{base_url}#{post_id}"
        
        # Look for permalink in element
        permalink = element.select_one('a[href*="post"]')
        if permalink:
            return urljoin(base_url, permalink['href'])
        
        return base_url
    
    def looks_like_post(self, text: str) -> bool:
        """Heuristic to determine if text looks like a forum post"""
        # Check for common forum indicators
        indicators = [
            'posted', 'reply', 'quote', 'thread', 'topic',
            'author', 'user', 'member', 'joined'
        ]
        
        text_lower = text.lower()
        indicator_count = sum(1 for indicator in indicators if indicator in text_lower)
        
        # Should have some indicators and reasonable length
        return indicator_count >= 2 and 50 < len(text) < 5000
    
    async def get_session(self):
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30, connect=10)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def close(self):
        """Close the session"""
        if self.session and not self.session.closed:
            await self.session.close()