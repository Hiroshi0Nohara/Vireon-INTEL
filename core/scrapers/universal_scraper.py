"""
Universal Scraper - Combines features from darkdump, midnight_sea, and other specialized scrapers
Implements marketplace detection, forum scraping, and specialized content extraction
"""

import asyncio
import aiohttp
import requests
import random
import re
import time
import json
import sqlite3
from datetime import datetime
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import warnings
warnings.filterwarnings("ignore")

# Enhanced user agents for stealth scraping
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; rv:78.0) Gecko/20100101 Firefox/78.0",  # Tor Browser
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
]

# Tor proxy configuration
TOR_PROXIES = {
    "http": "socks5h://127.0.0.1:9050",
    "https": "socks5h://127.0.0.1:9050"
}

class MarketplaceScraper:
    """Scraper specialized for darknet marketplaces (inspired by midnight_sea)"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
        
    def detect_marketplace_type(self, html_content, url):
        """Detect the type of marketplace/forum"""
        marketplace_indicators = {
            'traditional_market': [
                'add to cart', 'checkout', 'shopping cart', 'buy now',
                'vendor', 'seller', 'product', 'category'
            ],
            'forum_market': [
                'post', 'thread', 'reply', 'topic', 'subforum',
                'moderator', 'admin', 'user', 'member'
            ],
            'auction_site': [
                'bid', 'auction', 'bidding', 'highest bid',
                'reserve price', 'auction ends'
            ],
            'service_provider': [
                'service', 'hire', 'freelance', 'consultation',
                'custom work', 'commission'
            ]
        }
        
        content_lower = html_content.lower()
        detected_types = []
        
        for market_type, indicators in marketplace_indicators.items():
            matches = sum(1 for indicator in indicators if indicator in content_lower)
            if matches >= 3:  # Threshold for detection
                detected_types.append({
                    'type': market_type,
                    'confidence': min(matches / len(indicators), 1.0),
                    'matched_indicators': [ind for ind in indicators if ind in content_lower]
                })
        
        return detected_types
    
    def scrape_marketplace_products(self, html_content, url):
        """Extract product listings from marketplace"""
        soup = BeautifulSoup(html_content, 'html.parser')
        products = []
        
        # Common product listing patterns
        product_selectors = [
            '.product', '.item', '.listing', '.offer',
            '[class*="product"]', '[class*="item"]', '[class*="listing"]'
        ]
        
        for selector in product_selectors:
            product_elements = soup.select(selector)
            if product_elements:
                for element in product_elements[:50]:  # Limit to prevent overload
                    product_data = self.extract_product_data(element, url)
                    if product_data:
                        products.append(product_data)
                break  # Use first matching selector
        
        return products
    
    def extract_product_data(self, element, base_url):
        """Extract individual product information"""
        product = {
            'title': '',
            'price': '',
            'description': '',
            'vendor': '',
            'rating': '',
            'image_url': '',
            'product_url': '',
            'availability': '',
            'shipping_info': '',
            'category': ''
        }
        
        try:
            # Title extraction
            title_selectors = ['h1', 'h2', 'h3', '.title', '.name', '[class*="title"]', '[class*="name"]']
            for selector in title_selectors:
                title_elem = element.select_one(selector)
                if title_elem:
                    product['title'] = title_elem.get_text(strip=True)
                    break
            
            # Price extraction
            price_patterns = [
                r'\$\d+(?:\.\d{2})?',
                r'€\d+(?:\.\d{2})?',
                r'£\d+(?:\.\d{2})?',
                r'\d+(?:\.\d{2})?\s*(?:BTC|btc)',
                r'\d+(?:\.\d{2})?\s*(?:USD|usd|EUR|eur|GBP|gbp)'
            ]
            
            element_text = element.get_text()
            for pattern in price_patterns:
                price_match = re.search(pattern, element_text)
                if price_match:
                    product['price'] = price_match.group()
                    break
            
            # Description
            desc_selectors = ['.description', '.desc', 'p', '[class*="description"]']
            for selector in desc_selectors:
                desc_elem = element.select_one(selector)
                if desc_elem:
                    product['description'] = desc_elem.get_text(strip=True)[:500]  # Limit length
                    break
            
            # Vendor/Seller
            vendor_selectors = ['.vendor', '.seller', '.by', '[class*="vendor"]', '[class*="seller"]']
            for selector in vendor_selectors:
                vendor_elem = element.select_one(selector)
                if vendor_elem:
                    product['vendor'] = vendor_elem.get_text(strip=True)
                    break
            
            # Rating
            rating_patterns = [
                r'(\d+(?:\.\d+)?)\s*(?:stars?|/5|\*)',
                r'(\d+(?:\.\d+)?)\s*(?:rating|score)'
            ]
            
            for pattern in rating_patterns:
                rating_match = re.search(pattern, element_text, re.IGNORECASE)
                if rating_match:
                    product['rating'] = rating_match.group(1)
                    break
            
            # Image URL
            img_elem = element.select_one('img')
            if img_elem:
                img_src = img_elem.get('src', '')
                if img_src:
                    product['image_url'] = urljoin(base_url, img_src)
            
            # Product URL
            link_elem = element.select_one('a')
            if link_elem:
                href = link_elem.get('href', '')
                if href:
                    product['product_url'] = urljoin(base_url, href)
            
            return product if product['title'] or product['price'] else None
            
        except Exception as e:
            print(f"Error extracting product data: {e}")
            return None

class ForumScraper:
    """Specialized forum scraper (inspired by dread-scraper and darknet_forum)"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
    
    def scrape_forum_posts(self, html_content, url):
        """Extract forum posts and threads"""
        soup = BeautifulSoup(html_content, 'html.parser')
        posts = []
        
        # Common forum post patterns
        post_selectors = [
            '.post', '.message', '.comment', '.thread',
            '[class*="post"]', '[class*="message"]', '[class*="comment"]'
        ]
        
        for selector in post_selectors:
            post_elements = soup.select(selector)
            if post_elements:
                for element in post_elements[:100]:  # Limit posts
                    post_data = self.extract_post_data(element, url)
                    if post_data:
                        posts.append(post_data)
                break
        
        return posts
    
    def extract_post_data(self, element, base_url):
        """Extract individual post information"""
        post = {
            'author': '',
            'title': '',
            'content': '',
            'timestamp': '',
            'post_id': '',
            'thread_url': '',
            'reply_count': 0,
            'upvotes': 0,
            'reputation': ''
        }
        
        try:
            # Author
            author_selectors = ['.author', '.username', '.user', '[class*="author"]', '[class*="user"]']
            for selector in author_selectors:
                author_elem = element.select_one(selector)
                if author_elem:
                    post['author'] = author_elem.get_text(strip=True)
                    break
            
            # Title
            title_selectors = ['h1', 'h2', 'h3', '.title', '.subject', '[class*="title"]']
            for selector in title_selectors:
                title_elem = element.select_one(selector)
                if title_elem:
                    post['title'] = title_elem.get_text(strip=True)
                    break
            
            # Content
            content_selectors = ['.content', '.message', '.text', 'p', '[class*="content"]']
            for selector in content_selectors:
                content_elem = element.select_one(selector)
                if content_elem:
                    post['content'] = content_elem.get_text(strip=True)[:1000]  # Limit length
                    break
            
            # Timestamp
            time_patterns = [
                r'\d{1,2}/\d{1,2}/\d{2,4}',
                r'\d{4}-\d{2}-\d{2}',
                r'\d{1,2}:\d{2}(?::\d{2})?'
            ]
            
            element_text = element.get_text()
            for pattern in time_patterns:
                time_match = re.search(pattern, element_text)
                if time_match:
                    post['timestamp'] = time_match.group()
                    break
            
            # Post ID
            post_id = element.get('id') or element.get('data-id') or element.get('data-post-id')
            if post_id:
                post['post_id'] = post_id
            
            # Reply count
            reply_patterns = [r'(\d+)\s*(?:replies?|responses?)', r'replies?:\s*(\d+)']
            for pattern in reply_patterns:
                reply_match = re.search(pattern, element_text, re.IGNORECASE)
                if reply_match:
                    post['reply_count'] = int(reply_match.group(1))
                    break
            
            return post if post['author'] or post['content'] else None
            
        except Exception as e:
            print(f"Error extracting post data: {e}")
            return None

class ContentScraper:
    """General content scraper with darkdump-inspired features"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
        
    def scrape_with_ahmia_search(self, query, max_results=50):
        """Scrape using Ahmia search results (darkdump style)"""
        ahmia_url = "https://ahmia.fi/search/?q="
        search_url = ahmia_url + query.replace(' ', '+')
        
        try:
            headers = {'User-Agent': random.choice(USER_AGENTS)}
            response = self.session.get(search_url, headers=headers, timeout=30)
            
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                results = []
                
                # Extract search results
                for result in soup.select('.result')[:max_results]:
                    result_data = {
                        'title': '',
                        'url': '',
                        'description': '',
                        'cached_url': ''
                    }
                    
                    title_elem = result.select_one('h4 a')
                    if title_elem:
                        result_data['title'] = title_elem.get_text(strip=True)
                        result_data['url'] = title_elem.get('href', '')
                    
                    desc_elem = result.select_one('.result-description')
                    if desc_elem:
                        result_data['description'] = desc_elem.get_text(strip=True)
                    
                    if result_data['url']:
                        results.append(result_data)
                
                return results
            
        except Exception as e:
            print(f"Ahmia search error: {e}")
            
        return []
    
    def extract_emails_and_contacts(self, html_content):
        """Extract contact information (darkdump style)"""
        contacts = {
            'emails': [],
            'bitcoin_addresses': [],
            'phone_numbers': [],
            'social_handles': []
        }
        
        # Email extraction
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        contacts['emails'] = list(set(re.findall(email_pattern, html_content)))
        
        # Bitcoin address extraction
        btc_pattern = r'\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b'
        contacts['bitcoin_addresses'] = list(set(re.findall(btc_pattern, html_content)))
        
        # Phone number extraction
        phone_patterns = [
            r'(\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4})',
            r'(\+?[0-9]{1,3}[-.\s]?[0-9]{2,4}[-.\s]?[0-9]{2,4}[-.\s]?[0-9]{2,4})'
        ]
        
        for pattern in phone_patterns:
            contacts['phone_numbers'].extend(re.findall(pattern, html_content))
        
        # Social handles
        social_patterns = {
            'telegram': r'@[A-Za-z0-9_]+|t\.me/[A-Za-z0-9_]+',
            'wickr': r'wickr:\s*[A-Za-z0-9_]+',
            'signal': r'signal:\s*[A-Za-z0-9_+]+',
            'jabber': r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(onion|i2p)'
        }
        
        for platform, pattern in social_patterns.items():
            matches = re.findall(pattern, html_content, re.IGNORECASE)
            if matches:
                contacts['social_handles'].extend([{'platform': platform, 'handle': match} for match in matches])
        
        return contacts

class UniversalScraper:
    """Main universal scraper combining all specialized scrapers"""
    
    def __init__(self):
        self.marketplace_scraper = MarketplaceScraper()
        self.forum_scraper = ForumScraper()
        self.content_scraper = ContentScraper()
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
        
    def scrape_url(self, url, scrape_type='auto'):
        """Universal scraping method with automatic type detection"""
        try:
            headers = {
                'User-Agent': random.choice(USER_AGENTS),
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive',
            }
            
            response = self.session.get(url, headers=headers, timeout=30, verify=False)
            
            if response.status_code == 200:
                html_content = response.text
                
                # Auto-detect site type if not specified
                if scrape_type == 'auto':
                    scrape_type = self.detect_site_type(html_content, url)
                
                scrape_result = {
                    'url': url,
                    'scrape_timestamp': datetime.now(),
                    'site_type': scrape_type,
                    'status_code': response.status_code,
                    'content_length': len(html_content),
                    'data': {}
                }
                
                # Apply appropriate scraping method
                if scrape_type == 'marketplace':
                    scrape_result['data'] = {
                        'marketplace_types': self.marketplace_scraper.detect_marketplace_type(html_content, url),
                        'products': self.marketplace_scraper.scrape_marketplace_products(html_content, url),
                        'contacts': self.content_scraper.extract_emails_and_contacts(html_content)
                    }
                
                elif scrape_type == 'forum':
                    scrape_result['data'] = {
                        'posts': self.forum_scraper.scrape_forum_posts(html_content, url),
                        'contacts': self.content_scraper.extract_emails_and_contacts(html_content)
                    }
                
                else:  # General content scraping
                    scrape_result['data'] = {
                        'contacts': self.content_scraper.extract_emails_and_contacts(html_content),
                        'content_analysis': self.analyze_general_content(html_content, url)
                    }
                
                # Store results
                self.store_scrape_result(scrape_result)
                return scrape_result
            
            else:
                return {
                    'url': url,
                    'error': f'HTTP {response.status_code}',
                    'scrape_timestamp': datetime.now()
                }
                
        except Exception as e:
            return {
                'url': url,
                'error': str(e),
                'scrape_timestamp': datetime.now()
            }
    
    def detect_site_type(self, html_content, url):
        """Automatically detect the type of site"""
        content_lower = html_content.lower()
        
        # Marketplace indicators
        marketplace_keywords = ['cart', 'buy', 'price', 'vendor', 'product', 'checkout', 'payment']
        marketplace_score = sum(1 for keyword in marketplace_keywords if keyword in content_lower)
        
        # Forum indicators
        forum_keywords = ['post', 'thread', 'reply', 'forum', 'topic', 'member', 'moderator']
        forum_score = sum(1 for keyword in forum_keywords if keyword in content_lower)
        
        # Determine type based on scores
        if marketplace_score >= 4:
            return 'marketplace'
        elif forum_score >= 4:
            return 'forum'
        else:
            return 'general'
    
    def analyze_general_content(self, html_content, url):
        """Analyze general content for insights"""
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        text = soup.get_text()
        
        analysis = {
            'title': '',
            'word_count': len(text.split()),
            'links_count': len(soup.find_all('a')),
            'images_count': len(soup.find_all('img')),
            'forms_count': len(soup.find_all('form')),
            'suspicious_keywords': [],
            'language_indicators': []
        }
        
        # Extract title
        title_tag = soup.find('title')
        if title_tag:
            analysis['title'] = title_tag.get_text(strip=True)
        
        # Check for suspicious keywords
        suspicious_keywords = [
            'hack', 'crack', 'stolen', 'fraud', 'scam', 'illegal',
            'drugs', 'weapons', 'fake', 'counterfeit', 'exploit'
        ]
        
        text_lower = text.lower()
        for keyword in suspicious_keywords:
            if keyword in text_lower:
                analysis['suspicious_keywords'].append(keyword)
        
        # Language detection (basic)
        language_patterns = {
            'russian': ['русский', 'россия', 'москва'],
            'german': ['deutsch', 'deutschland', 'berlin'],
            'french': ['français', 'france', 'paris'],
            'spanish': ['español', 'españa', 'madrid'],
            'chinese': ['中文', '中国', '北京']
        }
        
        for language, patterns in language_patterns.items():
            if any(pattern in text_lower for pattern in patterns):
                analysis['language_indicators'].append(language)
        
        return analysis
    
    def batch_scrape(self, urls, max_workers=5, delay_range=(1, 3)):
        """Scrape multiple URLs concurrently"""
        results = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all scraping tasks
            future_to_url = {
                executor.submit(self.scrape_url, url): url for url in urls
            }
            
            # Collect results as they complete
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    result = future.result()
                    results.append(result)
                    
                    # Add delay between requests
                    time.sleep(random.uniform(*delay_range))
                    
                except Exception as e:
                    results.append({
                        'url': url,
                        'error': f'Future execution error: {str(e)}',
                        'scrape_timestamp': datetime.now()
                    })
        
        return results
    
    def store_scrape_result(self, result):
        """Store scraping result in database"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS scrape_results (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT,
                        scrape_timestamp DATETIME,
                        site_type TEXT,
                        status_code INTEGER,
                        content_length INTEGER,
                        scraped_data TEXT,
                        error_message TEXT
                    )
                ''')
                
                cursor.execute('''
                    INSERT INTO scrape_results 
                    (url, scrape_timestamp, site_type, status_code, content_length, scraped_data, error_message)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    result['url'],
                    result['scrape_timestamp'],
                    result.get('site_type', ''),
                    result.get('status_code', 0),
                    result.get('content_length', 0),
                    json.dumps(result.get('data', {})),
                    result.get('error', '')
                ))
                conn.commit()
        except Exception as e:
            print(f"Error storing scrape result: {e}")
    
    def search_and_scrape(self, query, max_results=20):
        """Search using multiple engines and scrape results"""
        # Use content scraper to search via Ahmia
        search_results = self.content_scraper.scrape_with_ahmia_search(query, max_results)
        
        if search_results:
            # Extract URLs from search results
            urls = [result['url'] for result in search_results if result['url']]
            
            # Scrape the found URLs
            scrape_results = self.batch_scrape(urls[:max_results])
            
            return {
                'query': query,
                'search_results': search_results,
                'scrape_results': scrape_results,
                'total_found': len(search_results),
                'total_scraped': len(scrape_results)
            }
        
        return {
            'query': query,
            'search_results': [],
            'scrape_results': [],
            'total_found': 0,
            'total_scraped': 0
        }
    
    def get_scraping_statistics(self):
        """Get comprehensive scraping statistics"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                
                stats = {}
                
                # Basic counts
                cursor.execute("SELECT COUNT(*) FROM scrape_results")
                stats['total_scraped'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM scrape_results WHERE error_message = ''")
                stats['successful_scrapes'] = cursor.fetchone()[0]
                
                # Site type distribution
                cursor.execute("""
                    SELECT site_type, COUNT(*) as count 
                    FROM scrape_results 
                    GROUP BY site_type 
                    ORDER BY count DESC
                """)
                stats['site_types'] = dict(cursor.fetchall())
                
                # Recent activity
                cursor.execute("""
                    SELECT DATE(scrape_timestamp) as date, COUNT(*) as count 
                    FROM scrape_results 
                    WHERE scrape_timestamp >= datetime('now', '-7 days')
                    GROUP BY DATE(scrape_timestamp) 
                    ORDER BY date DESC
                """)
                stats['recent_activity'] = dict(cursor.fetchall())
                
                return stats
                
        except Exception as e:
            print(f"Error getting scraping statistics: {e}")
            return {}
    
    def export_results(self, format='json', filename=None, filters=None):
        """Export scraping results with optional filters"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                
                query = "SELECT * FROM scrape_results"
                params = []
                
                if filters:
                    conditions = []
                    if filters.get('site_type'):
                        conditions.append("site_type = ?")
                        params.append(filters['site_type'])
                    if filters.get('date_from'):
                        conditions.append("scrape_timestamp >= ?")
                        params.append(filters['date_from'])
                    if filters.get('successful_only'):
                        conditions.append("error_message = ''")
                    
                    if conditions:
                        query += " WHERE " + " AND ".join(conditions)
                
                query += " ORDER BY scrape_timestamp DESC"
                
                cursor.execute(query, params)
                results = cursor.fetchall()
                
                if not filename:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"scrape_export_{timestamp}.{format}"
                
                if format == 'json':
                    import json
                    columns = [description[0] for description in cursor.description]
                    data = [dict(zip(columns, row)) for row in results]
                    
                    with open(filename, 'w') as f:
                        json.dump(data, f, indent=2, default=str)
                
                elif format == 'csv':
                    import csv
                    with open(filename, 'w', newline='') as f:
                        writer = csv.writer(f)
                        # Write header
                        writer.writerow([description[0] for description in cursor.description])
                        # Write data
                        writer.writerows(results)
                
                return filename
                
        except Exception as e:
            print(f"Error exporting results: {e}")
            return None