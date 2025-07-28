"""
OnionIngestor-style comprehensive crawler
Based on: https://github.com/danieleperera/OnionIngestor
"""

import asyncio
import json
from typing import List, Dict, Any, Set
from datetime import datetime, timedelta
import hashlib
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

from .base_crawler import BaseCrawler

class OnionCrawler(BaseCrawler):
    """
    Comprehensive .onion site crawler with monitoring capabilities
    Features:
    - Extensible crawling system
    - Data indexing for search
    - Site monitoring and change detection
    - Content classification
    """
    
    def __init__(self, tor_manager=None):
        super().__init__(tor_manager)
        self.monitored_sites = {}
        self.site_history = {}
        self.content_hashes = {}
        self.keywords_alerts = set()
        
        # Classification keywords
        self.service_classifications = {
            'marketplace': ['buy', 'sell', 'price', 'cart', 'checkout', 'payment', 'btc', 'escrow'],
            'forum': ['forum', 'thread', 'post', 'reply', 'topic', 'discussion'],
            'blog': ['blog', 'article', 'news', 'journal', 'diary'],
            'service': ['service', 'professional', 'hire', 'offer', 'contact'],
            'directory': ['directory', 'links', 'list', 'index', 'catalog'],
            'search': ['search', 'engine', 'find', 'query'],
            'hosting': ['hosting', 'server', 'domain', 'vps'],
            'vpn': ['vpn', 'proxy', 'anonymity', 'privacy'],
            'email': ['email', 'mail', 'message', 'secure'],
            'file_sharing': ['upload', 'download', 'file', 'share', 'storage']
        }
    
    async def crawl(self, start_url: str, max_depth: int = 2, max_pages: int = 50) -> List[Dict[str, Any]]:
        """
        Comprehensive crawl with monitoring capabilities
        """
        print(f"🕸️ Starting OnionCrawler from: {start_url}")
        
        self.results = []
        crawl_queue = [(start_url, 0)]
        crawled_count = 0
        
        while crawl_queue and crawled_count < max_pages:
            current_url, depth = crawl_queue.pop(0)
            
            if depth > max_depth or current_url in self.visited_urls:
                continue
            
            print(f"📄 Processing: {current_url} (depth: {depth})")
            
            # Fetch and process page
            page_data = await self.fetch_page(current_url)
            if not page_data:
                continue
            
            crawled_count += 1
            
            # Process page content
            processed_data = await self.process_page(page_data, depth)
            self.results.append(processed_data)
            
            # Check for monitoring alerts
            await self.check_keyword_alerts(processed_data)
            
            # Extract links for next level
            if depth < max_depth:
                links = processed_data.get('links', [])
                for link in links[:8]:  # Limit per page
                    if self.is_onion_url(link) and link not in self.visited_urls:
                        crawl_queue.append((link, depth + 1))
            
            # Rate limiting and identity rotation
            if crawled_count % 15 == 0:
                if self.tor_manager:
                    print("🔄 Rotating identity...")
                    self.tor_manager.new_identity()
                await asyncio.sleep(2)
        
        print(f"✅ OnionCrawler completed: {len(self.results)} pages processed")
        return self.results
    
    async def search(self, query: str, max_results: int = 50) -> List[Dict[str, Any]]:
        """
        Search through previously crawled content
        """
        search_results = []
        query_lower = query.lower()
        
        for result in self.results:
            score = 0
            
            # Check title
            title = result.get('title', '').lower()
            if query_lower in title:
                score += 10
            
            # Check description
            description = result.get('description', '').lower()
            if query_lower in description:
                score += 5
            
            # Check content
            content = result.get('text_content', '').lower()
            if query_lower in content:
                score += content.lower().count(query_lower)
            
            # Check keywords
            keywords = result.get('keywords', '').lower()
            if query_lower in keywords:
                score += 3
            
            if score > 0:
                result_copy = result.copy()
                result_copy['relevance_score'] = score
                search_results.append(result_copy)
        
        # Sort by relevance
        search_results.sort(key=lambda x: x['relevance_score'], reverse=True)
        return search_results[:max_results]
    
    async def process_page(self, page_data: Dict[str, Any], depth: int) -> Dict[str, Any]:
        """
        Process page with comprehensive analysis
        """
        url = page_data['url']
        content = page_data['content']
        
        try:
            soup = BeautifulSoup(content, 'html.parser')
            
            # Basic metadata
            metadata = await self.extract_metadata(content, url)
            
            # Content analysis
            text_content = soup.get_text() if soup else ''
            content_hash = hashlib.sha256(content.encode()).hexdigest()
            
            # Store content hash for change detection
            if url in self.content_hashes:
                has_changed = self.content_hashes[url] != content_hash
            else:
                has_changed = False
            
            self.content_hashes[url] = content_hash
            
            # Extract structured data
            links = await self.extract_links(content, url)
            onion_links = [link for link in links if self.is_onion_url(link)]
            
            # Classify service type
            service_type = self.classify_service(text_content, soup)
            
            # Extract contact information
            contacts = self.extract_contact_info(text_content)
            
            # Extract cryptocurrency addresses
            crypto_addresses = self.extract_crypto_addresses(text_content)
            
            # Language detection (simple)
            language = self.detect_language(text_content)
            
            # Security analysis
            security_analysis = self.analyze_security(soup, content)
            
            # Technology stack detection
            tech_stack = self.detect_technology(soup, page_data['headers'])
            
            processed_data = {
                'url': url,
                'domain': self.extract_domain(url),
                'title': metadata.get('title', ''),
                'description': metadata.get('description', ''),
                'keywords': metadata.get('keywords', ''),
                'language': language,
                'service_type': service_type,
                'content_hash': content_hash,
                'content_length': len(content),
                'text_content': text_content[:2000],  # First 2000 chars
                'links': onion_links,
                'external_links': [link for link in links if not self.is_onion_url(link)],
                'contacts': contacts,
                'crypto_addresses': crypto_addresses,
                'security_analysis': security_analysis,
                'tech_stack': tech_stack,
                'metadata': metadata,
                'depth': depth,
                'has_changed': has_changed,
                'status_code': page_data['status_code'],
                'response_headers': dict(page_data['headers']),
                'crawled_at': datetime.utcnow().isoformat(),
                'first_seen': self.site_history.get(url, {}).get('first_seen', datetime.utcnow().isoformat())
            }
            
            # Update site history
            if url not in self.site_history:
                self.site_history[url] = {
                    'first_seen': datetime.utcnow().isoformat(),
                    'visit_count': 1,
                    'last_title': metadata.get('title', ''),
                    'content_changes': 0
                }
            else:
                self.site_history[url]['visit_count'] += 1
                if has_changed:
                    self.site_history[url]['content_changes'] += 1
            
            processed_data['visit_history'] = self.site_history[url]
            
            return processed_data
            
        except Exception as e:
            print(f"Error processing {url}: {e}")
            return {
                'url': url,
                'error': str(e),
                'status_code': page_data.get('status_code', 0),
                'crawled_at': datetime.utcnow().isoformat()
            }
    
    def classify_service(self, text_content: str, soup: BeautifulSoup) -> str:
        """
        Classify the type of service/website
        """
        text_lower = text_content.lower()
        
        # Count keyword matches for each category
        category_scores = {}
        
        for category, keywords in self.service_classifications.items():
            score = 0
            for keyword in keywords:
                score += text_lower.count(keyword)
            
            if score > 0:
                category_scores[category] = score
        
        # Return category with highest score
        if category_scores:
            return max(category_scores, key=category_scores.get)
        
        # Additional heuristics
        if soup:
            # Check for common marketplace elements
            if soup.find_all(['form']) and any(word in text_lower for word in ['bitcoin', 'btc', 'payment']):
                return 'marketplace'
            
            # Check for forum structure
            if soup.find_all(['div', 'span'], class_=lambda x: x and any(word in x.lower() for word in ['post', 'thread', 'reply'])):
                return 'forum'
        
        return 'unknown'
    
    def extract_contact_info(self, text_content: str) -> List[Dict[str, str]]:
        """
        Extract various contact information
        """
        import re
        
        contacts = []
        
        # Patterns for different contact types
        patterns = {
            'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            'telegram': r'(?:@|telegram\.me\/|t\.me\/)([a-zA-Z0-9_]{5,32})',
            'jabber': r'(?:jabber|xmpp)[\s:]+([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+)',
            'wickr': r'(?:wickr)[\s:]+([a-zA-Z0-9_]{1,30})',
            'signal': r'(?:signal)[\s:]+(\+?[0-9\s\-\(\)]{10,})',
            'pgp_key': r'(?:-----BEGIN PGP PUBLIC KEY BLOCK-----|[A-F0-9]{8})',
            'bitcoin': r'(?:[13][a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[a-z0-9]{39,59})',
            'monero': r'[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}',
            'ethereum': r'0x[a-fA-F0-9]{40}'
        }
        
        for contact_type, pattern in patterns.items():
            matches = re.findall(pattern, text_content, re.IGNORECASE)
            for match in matches:
                contacts.append({
                    'type': contact_type,
                    'value': match.strip()
                })
        
        return contacts
    
    def extract_crypto_addresses(self, text_content: str) -> Dict[str, List[str]]:
        """
        Extract cryptocurrency addresses
        """
        import re
        
        crypto_patterns = {
            'bitcoin': [
                r'\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b',  # Legacy
                r'\bbc1[a-z0-9]{39,59}\b'  # Bech32
            ],
            'ethereum': [r'\b0x[a-fA-F0-9]{40}\b'],
            'monero': [r'\b[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b'],
            'litecoin': [r'\b[LM3][a-km-zA-HJ-NP-Z1-9]{26,33}\b'],
            'dogecoin': [r'\bD{1}[5-9A-HJ-NP-U]{1}[1-9A-HJ-NP-Za-km-z]{32}\b']
        }
        
        addresses = {}
        
        for crypto, patterns in crypto_patterns.items():
            crypto_addresses = []
            for pattern in patterns:
                matches = re.findall(pattern, text_content)
                crypto_addresses.extend(matches)
            
            if crypto_addresses:
                addresses[crypto] = list(set(crypto_addresses))  # Remove duplicates
        
        return addresses
    
    def detect_language(self, text_content: str) -> str:
        """
        Simple language detection
        """
        # Common words in different languages
        language_indicators = {
            'english': ['the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'was'],
            'russian': ['и', 'в', 'не', 'на', 'с', 'что', 'как', 'по', 'за', 'это'],
            'german': ['der', 'die', 'und', 'in', 'den', 'von', 'zu', 'das', 'mit', 'sich'],
            'french': ['le', 'de', 'et', 'à', 'un', 'il', 'être', 'et', 'en', 'avoir'],
            'spanish': ['de', 'la', 'que', 'el', 'en', 'y', 'a', 'es', 'se', 'no']
        }
        
        text_lower = text_content.lower()
        language_scores = {}
        
        for language, indicators in language_indicators.items():
            score = sum(text_lower.count(word) for word in indicators)
            if score > 0:
                language_scores[language] = score
        
        if language_scores:
            return max(language_scores, key=language_scores.get)
        
        return 'unknown'
    
    def analyze_security(self, soup: BeautifulSoup, content: str) -> Dict[str, Any]:
        """
        Analyze security aspects of the site
        """
        analysis = {
            'has_forms': False,
            'login_form': False,
            'javascript': False,
            'external_resources': False,
            'suspicious_content': False,
            'security_headers': {},
            'risks': []
        }
        
        if soup:
            # Check for forms
            forms = soup.find_all('form')
            if forms:
                analysis['has_forms'] = True
                
                # Check for login forms
                for form in forms:
                    inputs = form.find_all('input')
                    input_types = [inp.get('type', '') for inp in inputs]
                    if 'password' in input_types:
                        analysis['login_form'] = True
                        break
            
            # Check for JavaScript
            if soup.find_all('script'):
                analysis['javascript'] = True
            
            # Check for external resources
            external_tags = soup.find_all(['img', 'script', 'link'], src=True) + soup.find_all(['link'], href=True)
            for tag in external_tags:
                src = tag.get('src') or tag.get('href', '')
                if src and not src.startswith('/') and not self.is_onion_url(src):
                    analysis['external_resources'] = True
                    analysis['risks'].append('External resource loading detected')
                    break
        
        # Check for suspicious content
        suspicious_keywords = ['exploit', 'hack', 'crack', 'stolen', 'fraud', 'scam', 'phishing']
        content_lower = content.lower()
        
        for keyword in suspicious_keywords:
            if keyword in content_lower:
                analysis['suspicious_content'] = True
                analysis['risks'].append(f'Suspicious keyword detected: {keyword}')
                break
        
        return analysis
    
    def detect_technology(self, soup: BeautifulSoup, headers: Dict[str, str]) -> Dict[str, str]:
        """
        Detect technology stack
        """
        tech = {
            'server': headers.get('Server', '').split('/')[0] if headers.get('Server') else 'unknown',
            'cms': 'unknown',
            'language': 'unknown',
            'framework': 'unknown'
        }
        
        if soup:
            # Check meta generator
            generator = soup.find('meta', {'name': 'generator'})
            if generator:
                content = generator.get('content', '').lower()
                if 'wordpress' in content:
                    tech['cms'] = 'WordPress'
                elif 'drupal' in content:
                    tech['cms'] = 'Drupal'
                elif 'joomla' in content:
                    tech['cms'] = 'Joomla'
            
            # Check for common frameworks
            if soup.find('script', src=lambda x: x and 'jquery' in x.lower()):
                tech['framework'] = 'jQuery'
            elif soup.find('script', src=lambda x: x and 'bootstrap' in x.lower()):
                tech['framework'] = 'Bootstrap'
        
        # Check headers for language indicators
        server_header = headers.get('Server', '').lower()
        if 'apache' in server_header:
            tech['server'] = 'Apache'
        elif 'nginx' in server_header:
            tech['server'] = 'Nginx'
        elif 'iis' in server_header:
            tech['server'] = 'IIS'
        
        return tech
    
    async def check_keyword_alerts(self, page_data: Dict[str, Any]):
        """
        Check for keyword alerts in monitored content
        """
        if not self.keywords_alerts:
            return
        
        text_content = page_data.get('text_content', '').lower()
        url = page_data.get('url', '')
        
        for keyword in self.keywords_alerts:
            if keyword.lower() in text_content:
                alert = {
                    'keyword': keyword,
                    'url': url,
                    'title': page_data.get('title', ''),
                    'found_at': datetime.utcnow().isoformat(),
                    'context': self.extract_context(text_content, keyword.lower())
                }
                
                print(f"🚨 KEYWORD ALERT: '{keyword}' found in {url}")
                # Here you could send notifications, save to database, etc.
    
    def extract_context(self, text: str, keyword: str, context_length: int = 100) -> str:
        """
        Extract context around a keyword
        """
        pos = text.lower().find(keyword.lower())
        if pos == -1:
            return ""
        
        start = max(0, pos - context_length)
        end = min(len(text), pos + len(keyword) + context_length)
        
        return text[start:end].strip()
    
    def add_keyword_alert(self, keyword: str):
        """Add keyword for monitoring"""
        self.keywords_alerts.add(keyword)
        print(f"📢 Added keyword alert: {keyword}")
    
    def remove_keyword_alert(self, keyword: str):
        """Remove keyword from monitoring"""
        self.keywords_alerts.discard(keyword)
        print(f"🔇 Removed keyword alert: {keyword}")
    
    def get_monitoring_stats(self) -> Dict[str, Any]:
        """Get monitoring statistics"""
        return {
            'total_sites_crawled': len(self.site_history),
            'content_changes_detected': sum(site['content_changes'] for site in self.site_history.values()),
            'active_keyword_alerts': len(self.keywords_alerts),
            'unique_domains': len(set(self.extract_domain(url) for url in self.site_history.keys())),
            'average_visits_per_site': sum(site['visit_count'] for site in self.site_history.values()) / len(self.site_history) if self.site_history else 0
        }
