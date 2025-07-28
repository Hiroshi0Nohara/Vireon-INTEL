"""
Specialized forum scraper for dark web forums
Supports Dread, various marketplace forums, and general forum structures
"""

import asyncio
import re
from typing import List, Dict, Any, Optional
from datetime import datetime
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import json

from .base_crawler import BaseCrawler

class ForumScraper(BaseCrawler):
    """
    Specialized scraper for dark web forums
    Features:
    - Thread and post extraction
    - Author information gathering
    - Forum structure analysis
    - Anti-bot evasion techniques
    """
    
    def __init__(self, tor_manager=None):
        super().__init__(tor_manager)
        self.forum_patterns = {
            'dread': {
                'thread_selector': '.post, .thread-item',
                'title_selector': '.post-title, .thread-title',
                'author_selector': '.author, .username',
                'content_selector': '.post-content, .thread-content',
                'date_selector': '.post-date, .timestamp',
                'reply_selector': '.reply-count'
            },
            'generic': {
                'thread_selector': 'div[class*="thread"], div[class*="post"], tr[class*="thread"]',
                'title_selector': 'h1, h2, h3, .title, .subject',
                'author_selector': '.author, .username, .user, .poster',
                'content_selector': '.content, .message, .post-body',
                'date_selector': '.date, .time, .timestamp',
                'reply_selector': '.replies, .reply-count'
            }
        }
        
        self.extracted_posts = []
        self.extracted_threads = []
        self.forum_metadata = {}
    
    async def crawl(self, forum_url: str, max_depth: int = 3, max_pages: int = 100) -> List[Dict[str, Any]]:
        """
        Crawl forum starting from main page
        """
        print(f"📋 Starting forum scrape: {forum_url}")
        
        self.results = []
        self.extracted_posts = []
        self.extracted_threads = []
        
        # Detect forum type
        forum_type = self.detect_forum_type(forum_url)
        print(f"🔍 Detected forum type: {forum_type}")
        
        # Start with main forum page
        pages_to_scrape = [(forum_url, 0, 'main')]
        scraped_count = 0
        
        while pages_to_scrape and scraped_count < max_pages:
            current_url, depth, page_type = pages_to_scrape.pop(0)
            
            if depth > max_depth or current_url in self.visited_urls:
                continue
            
            print(f"📄 Scraping: {current_url} (type: {page_type}, depth: {depth})")
            
            page_data = await self.fetch_page(current_url)
            if not page_data:
                continue
            
            scraped_count += 1
            
            # Process based on page type
            if page_type == 'main':
                result = await self.process_main_page(page_data, forum_type)
                # Find thread links
                thread_links = await self.extract_thread_links(page_data, forum_type)
                for link in thread_links[:20]:  # Limit threads per page
                    pages_to_scrape.append((link, depth + 1, 'thread'))
                    
            elif page_type == 'thread':
                result = await self.process_thread_page(page_data, forum_type)
                
            elif page_type == 'category':
                result = await self.process_category_page(page_data, forum_type)
                # Find more thread links
                thread_links = await self.extract_thread_links(page_data, forum_type)
                for link in thread_links[:15]:
                    pages_to_scrape.append((link, depth + 1, 'thread'))
            
            if result:
                self.results.append(result)
            
            # Look for pagination and category links
            if depth < max_depth:
                pagination_links = await self.extract_pagination_links(page_data, current_url)
                for link in pagination_links[:5]:  # Limit pagination
                    pages_to_scrape.append((link, depth, page_type))
                
                if page_type == 'main':
                    category_links = await self.extract_category_links(page_data, forum_type)
                    for link in category_links[:10]:  # Limit categories
                        pages_to_scrape.append((link, depth + 1, 'category'))
            
            # Anti-detection measures
            if scraped_count % 10 == 0:
                if self.tor_manager:
                    print("🔄 Rotating identity for stealth...")
                    self.tor_manager.new_identity()
                await asyncio.sleep(3)  # Longer delay for forums
        
        print(f"✅ Forum scraping completed: {len(self.results)} pages, {len(self.extracted_posts)} posts")
        return self.results
    
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        Search through extracted forum content
        """
        search_results = []
        query_lower = query.lower()
        
        # Search through posts
        for post in self.extracted_posts:
            score = 0
            
            # Check post title
            if query_lower in post.get('title', '').lower():
                score += 10
            
            # Check post content
            content = post.get('content', '').lower()
            if query_lower in content:
                score += content.count(query_lower) * 2
            
            # Check author
            if query_lower in post.get('author', '').lower():
                score += 5
            
            if score > 0:
                post_copy = post.copy()
                post_copy['search_score'] = score
                post_copy['result_type'] = 'forum_post'
                search_results.append(post_copy)
        
        # Search through threads
        for thread in self.extracted_threads:
            score = 0
            
            # Check thread title
            if query_lower in thread.get('title', '').lower():
                score += 15
            
            # Check thread description
            if query_lower in thread.get('description', '').lower():
                score += 8
            
            if score > 0:
                thread_copy = thread.copy()
                thread_copy['search_score'] = score
                thread_copy['result_type'] = 'forum_thread'
                search_results.append(thread_copy)
        
        # Sort by relevance
        search_results.sort(key=lambda x: x['search_score'], reverse=True)
        return search_results[:max_results]
    
    def detect_forum_type(self, url: str) -> str:
        """
        Detect the type of forum software
        """
        domain = self.extract_domain(url).lower()
        
        # Known forum types
        if 'dread' in domain:
            return 'dread'
        elif any(keyword in domain for keyword in ['forum', 'board', 'discuss']):
            return 'generic'
        else:
            return 'unknown'
    
    async def process_main_page(self, page_data: Dict[str, Any], forum_type: str) -> Dict[str, Any]:
        """
        Process main forum page
        """
        url = page_data['url']
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            # Extract forum metadata
            metadata = await self.extract_metadata(content, url)
            
            # Get forum statistics
            stats = self.extract_forum_stats(soup)
            
            # Extract recent threads/posts
            recent_activity = await self.extract_recent_activity(soup, forum_type, url)
            
            # Extract category information
            categories = self.extract_categories(soup, forum_type)
            
            result = {
                'url': url,
                'page_type': 'forum_main',
                'forum_type': forum_type,
                'title': metadata.get('title', ''),
                'description': metadata.get('description', ''),
                'statistics': stats,
                'categories': categories,
                'recent_activity': recent_activity,
                'metadata': metadata,
                'scraped_at': datetime.utcnow().isoformat()
            }
            
            self.forum_metadata[url] = result
            return result
            
        except Exception as e:
            print(f"Error processing main page {url}: {e}")
            return {'url': url, 'error': str(e), 'page_type': 'forum_main'}
    
    async def process_thread_page(self, page_data: Dict[str, Any], forum_type: str) -> Dict[str, Any]:
        """
        Process individual thread page
        """
        url = page_data['url']
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            # Extract thread metadata
            thread_info = self.extract_thread_info(soup, forum_type)
            
            # Extract all posts in thread
            posts = await self.extract_posts_from_thread(soup, forum_type, url)
            
            # Add posts to global collection
            self.extracted_posts.extend(posts)
            
            result = {
                'url': url,
                'page_type': 'forum_thread',
                'forum_type': forum_type,
                'thread_title': thread_info.get('title', ''),
                'thread_author': thread_info.get('author', ''),
                'thread_date': thread_info.get('date', ''),
                'reply_count': thread_info.get('reply_count', 0),
                'view_count': thread_info.get('view_count', 0),
                'posts': posts,
                'posts_count': len(posts),
                'scraped_at': datetime.utcnow().isoformat()
            }
            
            # Add to threads collection
            thread_summary = {
                'url': url,
                'title': thread_info.get('title', ''),
                'author': thread_info.get('author', ''),
                'reply_count': thread_info.get('reply_count', 0),
                'posts_extracted': len(posts)
            }
            self.extracted_threads.append(thread_summary)
            
            return result
            
        except Exception as e:
            print(f"Error processing thread {url}: {e}")
            return {'url': url, 'error': str(e), 'page_type': 'forum_thread'}
    
    async def process_category_page(self, page_data: Dict[str, Any], forum_type: str) -> Dict[str, Any]:
        """
        Process forum category/section page
        """
        url = page_data['url']
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            # Extract category info
            category_info = self.extract_category_info(soup, forum_type)
            
            # Extract thread list
            threads = await self.extract_thread_list(soup, forum_type, url)
            
            result = {
                'url': url,
                'page_type': 'forum_category',
                'forum_type': forum_type,
                'category_name': category_info.get('name', ''),
                'category_description': category_info.get('description', ''),
                'thread_count': len(threads),
                'threads': threads,
                'scraped_at': datetime.utcnow().isoformat()
            }
            
            return result
            
        except Exception as e:
            print(f"Error processing category {url}: {e}")
            return {'url': url, 'error': str(e), 'page_type': 'forum_category'}
    
    def extract_forum_stats(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract forum statistics
        """
        stats = {
            'total_posts': 0,
            'total_threads': 0,
            'total_members': 0,
            'online_users': 0
        }
        
        # Look for common statistics patterns
        stats_patterns = [
            r'(\d+)\s*posts?',
            r'(\d+)\s*threads?',
            r'(\d+)\s*members?',
            r'(\d+)\s*users?\s*online'
        ]
        
        text = soup.get_text().lower()
        
        # Extract numbers from text
        posts_match = re.search(r'(\d+)\s*posts?', text)
        if posts_match:
            stats['total_posts'] = int(posts_match.group(1))
        
        threads_match = re.search(r'(\d+)\s*threads?', text)
        if threads_match:
            stats['total_threads'] = int(threads_match.group(1))
        
        members_match = re.search(r'(\d+)\s*members?', text)
        if members_match:
            stats['total_members'] = int(members_match.group(1))
        
        online_match = re.search(r'(\d+)\s*(?:users?|members?)\s*online', text)
        if online_match:
            stats['online_users'] = int(online_match.group(1))
        
        return stats
    
    async def extract_recent_activity(self, soup: BeautifulSoup, forum_type: str, base_url: str) -> List[Dict[str, Any]]:
        """
        Extract recent forum activity
        """
        activity = []
        
        # Look for recent posts/threads sections
        activity_sections = soup.find_all(['div', 'section'], class_=lambda x: x and any(
            keyword in x.lower() for keyword in ['recent', 'latest', 'new', 'activity']
        ))
        
        for section in activity_sections[:3]:  # Limit sections
            items = section.find_all(['div', 'li', 'tr'])[:10]  # Limit items
            
            for item in items:
                try:
                    # Extract basic info
                    title_elem = item.find(['a', 'h1', 'h2', 'h3', 'h4'])
                    if title_elem:
                        title = title_elem.get_text().strip()
                        link = title_elem.get('href', '')
                        if link:
                            link = urljoin(base_url, link)
                        
                        # Look for author
                        author_elem = item.find(class_=lambda x: x and any(
                            keyword in x.lower() for keyword in ['author', 'user', 'poster']
                        ))
                        author = author_elem.get_text().strip() if author_elem else ''
                        
                        # Look for date
                        date_elem = item.find(class_=lambda x: x and any(
                            keyword in x.lower() for keyword in ['date', 'time']
                        ))
                        date = date_elem.get_text().strip() if date_elem else ''
                        
                        activity.append({
                            'title': title,
                            'url': link,
                            'author': author,
                            'date': date,
                            'type': 'recent_activity'
                        })
                        
                except Exception as e:
                    continue
        
        return activity
    
    def extract_categories(self, soup: BeautifulSoup, forum_type: str) -> List[Dict[str, Any]]:
        """
        Extract forum categories
        """
        categories = []
        
        # Look for category sections
        category_sections = soup.find_all(['div', 'section', 'table'], class_=lambda x: x and any(
            keyword in x.lower() for keyword in ['category', 'section', 'forum', 'board']
        ))
        
        for section in category_sections:
            category_links = section.find_all('a')
            
            for link in category_links[:20]:  # Limit per section
                try:
                    title = link.get_text().strip()
                    url = link.get('href', '')
                    
                    if title and url and len(title) > 3:
                        # Look for category description
                        parent = link.find_parent(['div', 'td', 'li'])
                        description = ''
                        if parent:
                            desc_text = parent.get_text()
                            # Remove the title to get description
                            description = desc_text.replace(title, '').strip()[:200]
                        
                        categories.append({
                            'name': title,
                            'url': urljoin(soup.base or '', url) if url.startswith('/') else url,
                            'description': description
                        })
                        
                except Exception:
                    continue
        
        return categories
    
    def extract_thread_info(self, soup: BeautifulSoup, forum_type: str) -> Dict[str, Any]:
        """
        Extract thread metadata
        """
        info = {
            'title': '',
            'author': '',
            'date': '',
            'reply_count': 0,
            'view_count': 0
        }
        
        # Extract title
        title_selectors = ['h1', 'h2', '.thread-title', '.post-title', '.subject']
        for selector in title_selectors:
            title_elem = soup.select_one(selector)
            if title_elem:
                info['title'] = title_elem.get_text().strip()
                break
        
        # Extract author
        author_selectors = ['.author', '.username', '.poster', '.thread-author']
        for selector in author_selectors:
            author_elem = soup.select_one(selector)
            if author_elem:
                info['author'] = author_elem.get_text().strip()
                break
        
        # Extract counts from text
        text = soup.get_text()
        
        reply_match = re.search(r'(\d+)\s*repl(?:y|ies)', text, re.IGNORECASE)
        if reply_match:
            info['reply_count'] = int(reply_match.group(1))
        
        view_match = re.search(r'(\d+)\s*views?', text, re.IGNORECASE)
        if view_match:
            info['view_count'] = int(view_match.group(1))
        
        return info
    
    async def extract_posts_from_thread(self, soup: BeautifulSoup, forum_type: str, thread_url: str) -> List[Dict[str, Any]]:
        """
        Extract individual posts from a thread
        """
        posts = []
        
        # Find post containers
        post_selectors = [
            '.post', '.message', '.forum-post', 
            'div[id*="post"]', 'div[class*="post"]',
            'tr[class*="post"]', 'article'
        ]
        
        post_elements = []
        for selector in post_selectors:
            elements = soup.select(selector)
            if elements:
                post_elements = elements
                break
        
        for i, post_elem in enumerate(post_elements):
            try:
                # Extract post content
                content_elem = post_elem.find(['div', 'td'], class_=lambda x: x and any(
                    keyword in x.lower() for keyword in ['content', 'message', 'body', 'text']
                ))
                
                content = ''
                if content_elem:
                    content = content_elem.get_text().strip()
                else:
                    # Fallback to all text
                    content = post_elem.get_text().strip()
                
                # Extract author
                author_elem = post_elem.find(['span', 'div', 'a'], class_=lambda x: x and any(
                    keyword in x.lower() for keyword in ['author', 'username', 'poster', 'user']
                ))
                author = author_elem.get_text().strip() if author_elem else f'User_{i+1}'
                
                # Extract date
                date_elem = post_elem.find(['span', 'div', 'time'], class_=lambda x: x and any(
                    keyword in x.lower() for keyword in ['date', 'time', 'posted']
                ))
                post_date = date_elem.get_text().strip() if date_elem else ''
                
                # Extract post number/ID
                post_id_elem = post_elem.find(['a', 'span'], href=lambda x: x and '#' in str(x))
                post_id = post_id_elem.get('href', '').split('#')[-1] if post_id_elem else str(i+1)
                
                if content and len(content) > 10:  # Filter out very short posts
                    post_data = {
                        'post_id': post_id,
                        'thread_url': thread_url,
                        'author': author,
                        'content': content[:2000],  # Limit content length
                        'post_date': post_date,
                        'position': i + 1,
                        'content_length': len(content),
                        'extracted_at': datetime.utcnow().isoformat()
                    }
                    
                    posts.append(post_data)
                    
            except Exception as e:
                print(f"Error extracting post {i}: {e}")
                continue
        
        return posts
    
    async def extract_thread_links(self, page_data: Dict[str, Any], forum_type: str) -> List[str]:
        """
        Extract thread links from forum pages
        """
        content = page_data['content']
        base_url = page_data['url']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            links = []
            
            # Look for thread links
            thread_link_patterns = [
                'a[href*="thread"]',
                'a[href*="topic"]',
                'a[href*="post"]',
                'a[href*="t/"]',
                'a[href*="viewthread"]'
            ]
            
            for pattern in thread_link_patterns:
                elements = soup.select(pattern)
                for elem in elements:
                    href = elem.get('href', '')
                    if href:
                        full_url = urljoin(base_url, href)
                        if self.is_onion_url(full_url) and full_url not in links:
                            links.append(full_url)
            
            # Also look for links in thread title areas
            title_containers = soup.find_all(['div', 'td', 'h1', 'h2', 'h3'], class_=lambda x: x and any(
                keyword in x.lower() for keyword in ['title', 'subject', 'thread', 'topic']
            ))
            
            for container in title_containers:
                thread_links = container.find_all('a', href=True)
                for link in thread_links:
                    href = link.get('href', '')
                    if href:
                        full_url = urljoin(base_url, href)
                        if self.is_onion_url(full_url) and full_url not in links:
                            links.append(full_url)
            
            return links[:50]  # Limit number of links
            
        except Exception as e:
            print(f"Error extracting thread links: {e}")
            return []
    
    async def extract_pagination_links(self, page_data: Dict[str, Any], current_url: str) -> List[str]:
        """
        Extract pagination links
        """
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            links = []
            
            # Look for pagination
            pagination_selectors = [
                '.pagination a', '.pager a', '.page-nav a',
                'a[href*="page"]', 'a[href*="p="]'
            ]
            
            for selector in pagination_selectors:
                elements = soup.select(selector)
                for elem in elements:
                    href = elem.get('href', '')
                    text = elem.get_text().strip().lower()
                    
                    # Look for next page indicators
                    if any(keyword in text for keyword in ['next', '>', '»', 'more']) and href:
                        full_url = urljoin(current_url, href)
                        if self.is_onion_url(full_url) and full_url != current_url:
                            links.append(full_url)
            
            return links[:3]  # Limit pagination links
            
        except Exception as e:
            print(f"Error extracting pagination: {e}")
            return []
    
    async def extract_category_links(self, page_data: Dict[str, Any], forum_type: str) -> List[str]:
        """
        Extract category/section links
        """
        content = page_data['content']
        base_url = page_data['url']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            links = []
            
            # Look for category links
            category_selectors = [
                'a[href*="category"]',
                'a[href*="section"]',
                'a[href*="forum"]',
                'a[href*="board"]'
            ]
            
            for selector in category_selectors:
                elements = soup.select(selector)
                for elem in elements:
                    href = elem.get('href', '')
                    if href:
                        full_url = urljoin(base_url, href)
                        if self.is_onion_url(full_url) and full_url not in links:
                            links.append(full_url)
            
            return links[:20]  # Limit category links
            
        except Exception as e:
            print(f"Error extracting category links: {e}")
            return []
    
    def extract_category_info(self, soup: BeautifulSoup, forum_type: str) -> Dict[str, str]:
        """
        Extract category information
        """
        info = {
            'name': '',
            'description': ''
        }
        
        # Extract category name
        name_selectors = ['h1', 'h2', '.category-name', '.section-title']
        for selector in name_selectors:
            elem = soup.select_one(selector)
            if elem:
                info['name'] = elem.get_text().strip()
                break
        
        # Extract description
        desc_selectors = ['.category-desc', '.section-desc', '.description']
        for selector in desc_selectors:
            elem = soup.select_one(selector)
            if elem:
                info['description'] = elem.get_text().strip()
                break
        
        return info
    
    async def extract_thread_list(self, soup: BeautifulSoup, forum_type: str, base_url: str) -> List[Dict[str, Any]]:
        """
        Extract list of threads from category page
        """
        threads = []
        
        # Look for thread listings
        thread_containers = soup.find_all(['tr', 'div', 'li'], class_=lambda x: x and any(
            keyword in x.lower() for keyword in ['thread', 'topic', 'post', 'row']
        ))
        
        for container in thread_containers[:30]:  # Limit threads
            try:
                # Find thread link
                link_elem = container.find('a', href=True)
                if not link_elem:
                    continue
                
                title = link_elem.get_text().strip()
                url = urljoin(base_url, link_elem.get('href', ''))
                
                # Extract additional info
                author_elem = container.find(['span', 'a'], class_=lambda x: x and any(
                    keyword in x.lower() for keyword in ['author', 'starter', 'poster']
                ))
                author = author_elem.get_text().strip() if author_elem else ''
                
                # Extract reply count
                reply_text = container.get_text()
                reply_match = re.search(r'(\d+)\s*repl(?:y|ies)', reply_text, re.IGNORECASE)
                reply_count = int(reply_match.group(1)) if reply_match else 0
                
                if title and url:
                    threads.append({
                        'title': title,
                        'url': url,
                        'author': author,
                        'reply_count': reply_count
                    })
                    
            except Exception:
                continue
        
        return threads
    
    def get_extraction_summary(self) -> Dict[str, Any]:
        """
        Get summary of extracted forum data
        """
        return {
            'total_posts': len(self.extracted_posts),
            'total_threads': len(self.extracted_threads),
            'unique_authors': len(set(post.get('author', '') for post in self.extracted_posts)),
            'forum_metadata': self.forum_metadata,
            'top_authors': self.get_top_authors(),
            'content_statistics': self.get_content_stats()
        }
    
    def get_top_authors(self, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Get most active authors
        """
        author_counts = {}
        
        for post in self.extracted_posts:
            author = post.get('author', '')
            if author:
                author_counts[author] = author_counts.get(author, 0) + 1
        
        sorted_authors = sorted(author_counts.items(), key=lambda x: x[1], reverse=True)
        
        return [
            {'author': author, 'post_count': count}
            for author, count in sorted_authors[:limit]
        ]
    
    def get_content_stats(self) -> Dict[str, Any]:
        """
        Get content statistics
        """
        if not self.extracted_posts:
            return {}
        
        content_lengths = [post.get('content_length', 0) for post in self.extracted_posts]
        
        return {
            'average_post_length': sum(content_lengths) / len(content_lengths),
            'shortest_post': min(content_lengths),
            'longest_post': max(content_lengths),
            'total_content_chars': sum(content_lengths)
        }
