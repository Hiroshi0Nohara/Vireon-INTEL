"""
Enhanced Crawler - Combines features from TorBot, Darc, OnionIngestor, and other crawlers
Implements comprehensive crawling capabilities from all 23 projects
"""

import asyncio
import requests
import random
import re
import time
import sqlite3
import hashlib
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import warnings
warnings.filterwarnings("ignore")

# Enhanced user agents from multiple projects
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; rv:78.0) Gecko/20100101 Firefox/78.0",  # Tor Browser
    "Mozilla/5.0 (Android 10; Mobile; rv:91.0) Gecko/91.0 Firefox/91.0",  # Tor Browser Android
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
]

# Tor proxy settings
TOR_PROXIES = {
    "http": "socks5h://127.0.0.1:9050",
    "https": "socks5h://127.0.0.1:9050"
}

class EnhancedCrawler:
    """Enhanced crawler combining features from all scraper projects"""
    
    def __init__(self, max_depth=3, max_pages=100, delay_range=(1, 3)):
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.delay_range = delay_range
        self.visited_urls = set()
        self.crawl_queue = []
        self.results = []
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize database for storing crawl results
        self.init_crawl_database()
    
    def init_crawl_database(self):
        """Initialize SQLite database for crawl results (from Darc inspiration)"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS enhanced_crawl_results (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT UNIQUE,
                        domain TEXT,
                        title TEXT,
                        content_hash TEXT,
                        content_type TEXT,
                        status_code INTEGER,
                        headers TEXT,
                        links_count INTEGER,
                        emails_found TEXT,
                        phone_numbers TEXT,
                        bitcoin_addresses TEXT,
                        depth INTEGER,
                        crawl_timestamp DATETIME,
                        last_modified DATETIME,
                        file_size INTEGER,
                        language TEXT,
                        meta_description TEXT,
                        meta_keywords TEXT,
                        technology_stack TEXT,
                        security_headers TEXT,
                        ssl_info TEXT,
                        server_info TEXT
                    )
                ''')
                
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS crawl_sessions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT UNIQUE,
                        start_time DATETIME,
                        end_time DATETIME,
                        total_pages INTEGER,
                        total_domains INTEGER,
                        errors_count INTEGER,
                        configuration TEXT
                    )
                ''')
                conn.commit()
        except Exception as e:
            self.logger.error(f"Database initialization error: {e}")
    
    async def favicon_hash(self, html_content: str, base_url: str) -> Dict[str, Any]:
        """Compute the Shodan-style favicon hash (cross-verified against pryingdeep).

        Finds the site's favicon from HTML, fetches it, and returns the
        MurmurHash3-of-base64 hash used by Shodan (`http.favicon.hash`). This
        lets you correlate onion services that share a favicon. Returns
        {found, url, hash, hash_hex} or {found: False} if none/reachable.
        """
        from core.analyzers.favicon_hash import icon_hash, icon_hash_hex
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            fav_url = None
            link = soup.find('link', rel=lambda r: r and 'icon' in ' '.join(r).lower())
            if link and link.get('href'):
                fav_url = urljoin(base_url, link['href'])
            if not fav_url:
                fav_url = urljoin(base_url, '/favicon.ico')
            from core.crawlers.tor_fetch import (fetch_bytes_over_tor, MAX_BODY_BYTES,
                                                 STATUS_OK)
            res = await fetch_bytes_over_tor(fav_url)
            if res.status != STATUS_OK:
                return {'found': False, 'url': fav_url, 'status': res.status,
                        'error': res.error}
            if res.http_status != 200:
                return {'found': False, 'url': fav_url, 'status': res.http_status}
            content = res.content
            if len(content) >= MAX_BODY_BYTES:
                # Possibly cut off at the cap: its hash would be wrong.
                return {'found': False, 'url': fav_url, 'status': 'too_large'}
            return {'found': True, 'url': fav_url, 'hash': icon_hash(content),
                    'hash_hex': icon_hash_hex(content), 'bytes': len(content)}
        except Exception as e:
            return {'found': False, 'error': str(e)}

    def get_random_headers(self):
        """Get randomized headers for stealth crawling"""
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Cache-Control": "max-age=0"
        }
    
    def extract_metadata(self, html_content, url):
        """Extract comprehensive metadata from HTML (TorBot + OnionIngestor features)"""
        soup = BeautifulSoup(html_content, 'html.parser')
        metadata = {
            'url': url,
            'domain': urlparse(url).netloc,
            'title': '',
            'meta_description': '',
            'meta_keywords': '',
            'emails': [],
            'phone_numbers': [],
            'bitcoin_addresses': [],
            'onion_links': [],
            'external_links': [],
            'mail_links': [],
            'telephone_links': [],
            'file_links': [],
            'images': [],
            'forms': [],
            'technology_stack': [],
            'content_hash': hashlib.md5(html_content.encode()).hexdigest()
        }
        
        try:
            # Extract title
            title_tag = soup.find('title')
            if title_tag:
                metadata['title'] = title_tag.get_text(strip=True)
            
            # Extract meta tags
            meta_desc = soup.find('meta', attrs={'name': 'description'})
            if meta_desc:
                metadata['meta_description'] = meta_desc.get('content', '')
            
            meta_keywords = soup.find('meta', attrs={'name': 'keywords'})
            if meta_keywords:
                metadata['meta_keywords'] = meta_keywords.get('content', '')
            
            # Extract emails using regex
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            emails = re.findall(email_pattern, html_content)
            metadata['emails'] = list(set(emails))
            
            # Extract phone numbers
            phone_pattern = r'(\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4})'
            phones = re.findall(phone_pattern, html_content)
            metadata['phone_numbers'] = list(set(phones))
            
            # Extract Bitcoin addresses
            btc_pattern = r'\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b|bc1[a-z0-9]{39,59}'
            btc_addresses = re.findall(btc_pattern, html_content)
            metadata['bitcoin_addresses'] = list(set(btc_addresses))
            
            # Extract all links. Cross-verified against TorCrawl.py: mailto/tel
            # and file-extension links are captured into their own buckets rather
            # than silently dropped. Classification is by the RAW href scheme so
            # that urljoin against a .onion base does not mislabel everything.
            for link in soup.find_all('a', href=True):
                href = (link['href'] or '').strip()
                if not href or href.startswith('#'):
                    continue
                if href.startswith('mailto:'):
                    metadata.setdefault('mail_links', []).append(href)
                elif href.startswith('tel:'):
                    metadata.setdefault('telephone_links', []).append(href)
                elif re.search(r'\.(pdf|jpg|jpeg|png|gif|doc|docx|xls|xlsx|zip)$',
                               href.split('?')[0], re.IGNORECASE):
                    metadata.setdefault('file_links', []).append(href)
                elif '.onion' in href:
                    metadata['onion_links'].append(urljoin(url, href))
                elif href.startswith('http'):
                    metadata['external_links'].append(href)
                elif href.startswith('/'):
                    # Same-site relative link under the crawled host.
                    metadata['onion_links'].append(urljoin(url, href))
            
            # Extract images
            for img in soup.find_all('img', src=True):
                img_url = urljoin(url, img['src'])
                metadata['images'].append({
                    'src': img_url,
                    'alt': img.get('alt', ''),
                    'title': img.get('title', '')
                })
            
            # Extract forms (security analysis)
            for form in soup.find_all('form'):
                form_data = {
                    'action': form.get('action', ''),
                    'method': form.get('method', 'get').lower(),
                    'inputs': []
                }
                
                for input_tag in form.find_all('input'):
                    form_data['inputs'].append({
                        'type': input_tag.get('type', 'text'),
                        'name': input_tag.get('name', ''),
                        'value': input_tag.get('value', '')
                    })
                
                metadata['forms'].append(form_data)
            
            # Detect technology stack
            tech_indicators = {
                'WordPress': ['wp-content', 'wp-includes'],
                'Drupal': ['sites/default', 'drupal'],
                'Joomla': ['/components/', '/modules/'],
                'Django': ['csrfmiddlewaretoken'],
                'Flask': ['flask'],
                'PHP': ['.php'],
                'ASP.NET': ['__VIEWSTATE'],
                'React': ['react', 'jsx'],
                'Angular': ['angular', 'ng-'],
                'Vue.js': ['vue.js', 'vuejs']
            }
            
            for tech, indicators in tech_indicators.items():
                if any(indicator in html_content.lower() for indicator in indicators):
                    metadata['technology_stack'].append(tech)
            
        except Exception as e:
            self.logger.error(f"Metadata extraction error for {url}: {e}")
        
        return metadata
    
    def analyze_security_headers(self, headers):
        """Analyze security headers (from OnionScan inspiration)"""
        security_analysis = {
            'has_csp': 'content-security-policy' in headers,
            'has_hsts': 'strict-transport-security' in headers,
            'has_xframe': 'x-frame-options' in headers,
            'has_xss_protection': 'x-xss-protection' in headers,
            'has_content_type_options': 'x-content-type-options' in headers,
            'server_info': headers.get('server', 'Unknown'),
            'powered_by': headers.get('x-powered-by', 'Unknown'),
            'security_score': 0
        }
        
        # Calculate security score
        if security_analysis['has_csp']:
            security_analysis['security_score'] += 2
        if security_analysis['has_hsts']:
            security_analysis['security_score'] += 2
        if security_analysis['has_xframe']:
            security_analysis['security_score'] += 1
        if security_analysis['has_xss_protection']:
            security_analysis['security_score'] += 1
        if security_analysis['has_content_type_options']:
            security_analysis['security_score'] += 1
        
        return security_analysis
    
    def crawl_single_page(self, url, depth=0, session_id=None):
        """Crawl a single page with comprehensive analysis"""
        if url in self.visited_urls or depth > self.max_depth:
            return None
        
        self.visited_urls.add(url)
        
        try:
            headers = self.get_random_headers()
            response = self.session.get(url, headers=headers, timeout=30, verify=False)
            
            if response.status_code == 200:
                # Extract metadata
                metadata = self.extract_metadata(response.text, url)
                
                # Analyze security headers
                security_info = self.analyze_security_headers(response.headers)
                
                # Create comprehensive crawl result
                crawl_result = {
                    'url': url,
                    'domain': metadata['domain'],
                    'title': metadata['title'],
                    'content_hash': metadata['content_hash'],
                    'content_type': response.headers.get('content-type', ''),
                    'status_code': response.status_code,
                    'headers': dict(response.headers),
                    'links_count': len(metadata['onion_links']) + len(metadata['external_links']),
                    'emails_found': metadata['emails'],
                    'phone_numbers': metadata['phone_numbers'],
                    'bitcoin_addresses': metadata['bitcoin_addresses'],
                    'depth': depth,
                    'crawl_timestamp': datetime.now(),
                    'file_size': len(response.content),
                    'meta_description': metadata['meta_description'],
                    'meta_keywords': metadata['meta_keywords'],
                    'technology_stack': metadata['technology_stack'],
                    'security_headers': security_info,
                    'onion_links': metadata['onion_links'],
                    'external_links': metadata['external_links'],
                    'images': metadata['images'],
                    'forms': metadata['forms']
                }
                
                # Store in database
                self.store_crawl_result(crawl_result, session_id)
                
                # Add new links to crawl queue
                if depth < self.max_depth:
                    for link in metadata['onion_links'][:20]:  # Limit to prevent explosion
                        if link not in self.visited_urls:
                            self.crawl_queue.append((link, depth + 1))
                
                return crawl_result
            
            else:
                self.logger.warning(f"Failed to crawl {url}: HTTP {response.status_code}")
                return None
                
        except Exception as e:
            self.logger.error(f"Error crawling {url}: {e}")
            return None
    
    def store_crawl_result(self, result, session_id=None):
        """Store crawl result in database"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO enhanced_crawl_results 
                    (url, domain, title, content_hash, content_type, status_code, 
                     headers, links_count, emails_found, phone_numbers, bitcoin_addresses,
                     depth, crawl_timestamp, file_size, meta_description, meta_keywords,
                     technology_stack, security_headers, server_info)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    result['url'],
                    result['domain'],
                    result['title'],
                    result['content_hash'],
                    result['content_type'],
                    result['status_code'],
                    str(result['headers']),
                    result['links_count'],
                    ','.join(result['emails_found']),
                    ','.join(result['phone_numbers']),
                    ','.join(result['bitcoin_addresses']),
                    result['depth'],
                    result['crawl_timestamp'],
                    result['file_size'],
                    result['meta_description'],
                    result['meta_keywords'],
                    ','.join(result['technology_stack']),
                    str(result['security_headers']),
                    result['headers'].get('server', '')
                ))
                conn.commit()
        except Exception as e:
            self.logger.error(f"Error storing crawl result: {e}")
    
    def crawl_with_selenium(self, url, headless=True):
        """Crawl JavaScript-heavy sites using Selenium (from Darc inspiration)"""
        try:
            chrome_options = Options()
            if headless:
                chrome_options.add_argument("--headless")
                
            chrome_options.add_argument("--proxy-server=socks5://127.0.0.1:9050")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--remote-debugging-port=9222")
            
            driver = webdriver.Chrome(options=chrome_options)
            driver.set_page_load_timeout(30)
            
            driver.get(url)
            time.sleep(5)  # Wait for JavaScript to load
            
            # Take screenshot
            screenshot_path = f"screenshots/{hashlib.md5(url.encode()).hexdigest()}.png"
            driver.save_screenshot(screenshot_path)
            
            # Get page source after JavaScript execution
            html_content = driver.page_source
            
            # Extract additional JavaScript-rendered content
            js_metadata = {
                'final_url': driver.current_url,
                'page_title': driver.title,
                'screenshot': screenshot_path,
                'js_errors': []
            }
            
            # Check browser logs for errors
            try:
                logs = driver.get_log('browser')
                js_metadata['js_errors'] = [log['message'] for log in logs if log['level'] == 'SEVERE']
            except:
                pass
            
            driver.quit()
            
            # Process the HTML content normally
            metadata = self.extract_metadata(html_content, url)
            metadata.update(js_metadata)
            
            return metadata
            
        except Exception as e:
            self.logger.error(f"Selenium crawl error for {url}: {e}")
            return None
    
    def batch_crawl(self, urls, max_workers=5, use_selenium=False, session_id=None):
        """Crawl multiple URLs concurrently"""
        results = []
        
        # Add initial URLs to queue
        for url in urls:
            self.crawl_queue.append((url, 0))
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            while self.crawl_queue and len(self.visited_urls) < self.max_pages:
                # Get next batch of URLs to crawl
                batch = []
                for _ in range(min(max_workers, len(self.crawl_queue))):
                    if self.crawl_queue:
                        batch.append(self.crawl_queue.pop(0))
                
                if not batch:
                    break
                
                # Submit crawl tasks
                if use_selenium:
                    futures = [executor.submit(self.crawl_with_selenium, url) for url, depth in batch]
                else:
                    futures = [executor.submit(self.crawl_single_page, url, depth, session_id) for url, depth in batch]
                
                # Collect results
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        if result:
                            results.append(result)
                            self.results.append(result)
                    except Exception as e:
                        self.logger.error(f"Future execution error: {e}")
                
                # Add delay between batches
                time.sleep(random.uniform(*self.delay_range))
        
        return results
    
    def analyze_crawl_results(self):
        """Analyze crawl results for patterns and insights"""
        if not self.results:
            return {}
        
        analysis = {
            'total_pages': len(self.results),
            'unique_domains': len(set(r['domain'] for r in self.results)),
            'total_emails': sum(len(r['emails_found']) for r in self.results),
            'total_bitcoin_addresses': sum(len(r['bitcoin_addresses']) for r in self.results),
            'technology_distribution': {},
            'security_scores': [],
            'most_common_titles': {},
            'link_density': []
        }
        
        # Analyze technology distribution
        for result in self.results:
            for tech in result['technology_stack']:
                analysis['technology_distribution'][tech] = analysis['technology_distribution'].get(tech, 0) + 1
        
        # Analyze titles
        for result in self.results:
            title = result['title']
            if title:
                analysis['most_common_titles'][title] = analysis['most_common_titles'].get(title, 0) + 1
        
        # Analyze security scores
        for result in self.results:
            if 'security_headers' in result:
                analysis['security_scores'].append(result['security_headers'].get('security_score', 0))
        
        # Calculate averages
        if analysis['security_scores']:
            analysis['avg_security_score'] = sum(analysis['security_scores']) / len(analysis['security_scores'])
        
        return analysis
    
    def export_results(self, format='json', filename=None):
        """Export crawl results in various formats"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"enhanced_crawl_results_{timestamp}.{format}"
        
        try:
            if format == 'json':
                import json
                with open(filename, 'w') as f:
                    json.dump(self.results, f, indent=2, default=str)
            
            elif format == 'csv':
                import csv
                with open(filename, 'w', newline='') as f:
                    if self.results:
                        writer = csv.DictWriter(f, fieldnames=self.results[0].keys())
                        writer.writeheader()
                        for result in self.results:
                            # Convert lists to strings for CSV
                            csv_result = {}
                            for k, v in result.items():
                                if isinstance(v, list):
                                    csv_result[k] = ','.join(map(str, v))
                                else:
                                    csv_result[k] = str(v)
                            writer.writerow(csv_result)
            
            self.logger.info(f"Results exported to {filename}")
            return filename
            
        except Exception as e:
            self.logger.error(f"Error exporting results: {e}")
            return None
    
    def get_crawl_statistics(self):
        """Get comprehensive crawl statistics"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                
                stats = {}
                
                # Basic counts
                cursor.execute("SELECT COUNT(*) FROM enhanced_crawl_results")
                stats['total_crawled_pages'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(DISTINCT domain) FROM enhanced_crawl_results")
                stats['unique_domains'] = cursor.fetchone()[0]
                
                # Top domains
                cursor.execute("""
                    SELECT domain, COUNT(*) as count 
                    FROM enhanced_crawl_results 
                    GROUP BY domain 
                    ORDER BY count DESC 
                    LIMIT 10
                """)
                stats['top_domains'] = dict(cursor.fetchall())
                
                # Technology distribution
                cursor.execute("SELECT technology_stack FROM enhanced_crawl_results WHERE technology_stack != ''")
                tech_results = cursor.fetchall()
                tech_count = {}
                for (tech_string,) in tech_results:
                    if tech_string:
                        for tech in tech_string.split(','):
                            tech = tech.strip()
                            if tech:
                                tech_count[tech] = tech_count.get(tech, 0) + 1
                stats['technology_distribution'] = tech_count
                
                return stats
                
        except Exception as e:
            self.logger.error(f"Error getting statistics: {e}")
            return {}