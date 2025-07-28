"""
Metadata extraction from web pages
Extracts comprehensive metadata including technical details
"""

import asyncio
import re
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup
from datetime import datetime
import json

from core.tor_manager import TorManager
from config import Config

class MetadataExtractor:
    """
    Comprehensive metadata extraction from web pages
    Features:
    - HTML metadata extraction
    - Technical stack detection
    - SEO metadata
    - Open Graph and Twitter Cards
    - Security headers analysis
    """
    
    def __init__(self, tor_manager: Optional[TorManager] = None):
        self.config = Config()
        self.tor_manager = tor_manager or TorManager()
        
        # Known CMS and framework indicators
        self.cms_indicators = {
            'wordpress': ['wp-content', 'wp-includes', 'wordpress'],
            'drupal': ['drupal', 'sites/default', 'modules/'],
            'joomla': ['joomla', 'com_content', 'option=com'],
            'magento': ['magento', 'mage/'],
            'shopify': ['shopify', 'myshopify'],
            'wix': ['wix.com', 'wixstatic'],
            'squarespace': ['squarespace', 'sqsp'],
            'ghost': ['ghost', 'content/themes'],
            'jekyll': ['jekyll', '_site/'],
            'hexo': ['hexo']
        }
        
        # Technology indicators
        self.tech_indicators = {
            'jquery': ['jquery', 'jquery.js', 'jquery.min.js'],
            'bootstrap': ['bootstrap', 'bootstrap.css', 'bootstrap.js'],
            'react': ['react', 'react.js', 'reactjs'],
            'angular': ['angular', 'angularjs', 'ng-'],
            'vue': ['vue.js', 'vuejs', 'vue'],
            'd3': ['d3.js', 'd3.min.js'],
            'fontawesome': ['font-awesome', 'fontawesome'],
            'cloudflare': ['cloudflare', 'cf-ray'],
            'google_analytics': ['google-analytics', 'gtag', 'ga('],
            'google_fonts': ['fonts.googleapis.com', 'fonts.gstatic.com']
        }
    
    async def extract(self, url: str) -> Dict[str, Any]:
        """
        Extract comprehensive metadata from a URL
        """
        print(f"📊 Extracting metadata from: {url}")
        
        try:
            # Fetch the page
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status != 200:
                    return {
                        'url': url,
                        'error': f'HTTP {response.status}',
                        'extracted_at': datetime.utcnow().isoformat()
                    }
                
                content = await response.text()
                headers = dict(response.headers)
                
                # Parse content
                soup = BeautifulSoup(content, 'html.parser')
                
                # Extract all metadata
                metadata = {
                    'url': url,
                    'status_code': response.status,
                    'content_length': len(content),
                    'extracted_at': datetime.utcnow().isoformat()
                }
                
                # Basic HTML metadata
                metadata.update(self.extract_basic_metadata(soup))
                
                # Technical metadata
                metadata.update(self.extract_technical_metadata(soup, content, headers))
                
                # SEO metadata
                metadata.update(self.extract_seo_metadata(soup))
                
                # Social media metadata
                metadata.update(self.extract_social_metadata(soup))
                
                # Security analysis
                metadata.update(self.extract_security_metadata(headers, soup))
                
                # Content analysis
                metadata.update(self.extract_content_metadata(soup, content))
                
                # Server and hosting information
                metadata.update(self.extract_server_metadata(headers))
                
                print(f"✅ Metadata extraction completed for {url}")
                return metadata
                
        except Exception as e:
            print(f"❌ Metadata extraction failed for {url}: {e}")
            return {
                'url': url,
                'error': str(e),
                'extracted_at': datetime.utcnow().isoformat()
            }
    
    def extract_basic_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract basic HTML metadata
        """
        metadata = {}
        
        # Title
        title_tag = soup.find('title')
        metadata['title'] = title_tag.get_text().strip() if title_tag else ''
        
        # Meta tags
        meta_tags = {}
        for meta in soup.find_all('meta'):
            name = meta.get('name', '').lower()
            prop = meta.get('property', '').lower()
            content = meta.get('content', '')
            
            if name:
                meta_tags[name] = content
            elif prop:
                meta_tags[prop] = content
            elif meta.get('charset'):
                metadata['charset'] = meta.get('charset')
            elif meta.get('http-equiv'):
                meta_tags[f"http-equiv-{meta.get('http-equiv').lower()}"] = content
        
        metadata['meta_tags'] = meta_tags
        
        # Common meta tag extraction
        metadata['description'] = meta_tags.get('description', '')
        metadata['keywords'] = meta_tags.get('keywords', '')
        metadata['author'] = meta_tags.get('author', '')
        metadata['generator'] = meta_tags.get('generator', '')
        metadata['viewport'] = meta_tags.get('viewport', '')
        metadata['robots'] = meta_tags.get('robots', '')
        
        # Language
        html_tag = soup.find('html')
        if html_tag:
            metadata['language'] = html_tag.get('lang', '')
        
        # Base URL
        base_tag = soup.find('base')
        if base_tag:
            metadata['base_url'] = base_tag.get('href', '')
        
        return metadata
    
    def extract_technical_metadata(self, soup: BeautifulSoup, content: str, headers: Dict[str, str]) -> Dict[str, Any]:
        """
        Extract technical metadata about the website
        """
        tech_data = {
            'cms': 'unknown',
            'technologies': [],
            'javascript_libraries': [],
            'css_frameworks': [],
            'analytics': [],
            'cdn_usage': [],
            'server_technology': []
        }
        
        content_lower = content.lower()
        
        # Detect CMS
        for cms, indicators in self.cms_indicators.items():
            if any(indicator in content_lower for indicator in indicators):
                tech_data['cms'] = cms
                break
        
        # Detect technologies
        for tech, indicators in self.tech_indicators.items():
            if any(indicator in content_lower for indicator in indicators):
                tech_data['technologies'].append(tech)
        
        # Extract script sources
        scripts = soup.find_all('script', src=True)
        for script in scripts:
            src = script.get('src', '').lower()
            
            # JavaScript libraries
            if 'jquery' in src:
                tech_data['javascript_libraries'].append('jQuery')
            elif 'react' in src:
                tech_data['javascript_libraries'].append('React')
            elif 'angular' in src:
                tech_data['javascript_libraries'].append('Angular')
            elif 'vue' in src:
                tech_data['javascript_libraries'].append('Vue.js')
            elif 'd3' in src:
                tech_data['javascript_libraries'].append('D3.js')
            
            # Analytics
            if 'google-analytics' in src or 'gtag' in src:
                tech_data['analytics'].append('Google Analytics')
            elif 'facebook' in src and 'pixel' in src:
                tech_data['analytics'].append('Facebook Pixel')
            
            # CDN detection
            if 'cloudflare' in src:
                tech_data['cdn_usage'].append('Cloudflare')
            elif 'jsdelivr' in src:
                tech_data['cdn_usage'].append('jsDelivr')
            elif 'unpkg' in src:
                tech_data['cdn_usage'].append('unpkg')
        
        # Extract CSS links
        links = soup.find_all('link', rel='stylesheet')
        for link in links:
            href = link.get('href', '').lower()
            
            if 'bootstrap' in href:
                tech_data['css_frameworks'].append('Bootstrap')
            elif 'foundation' in href:
                tech_data['css_frameworks'].append('Foundation')
            elif 'bulma' in href:
                tech_data['css_frameworks'].append('Bulma')
            elif 'tailwind' in href:
                tech_data['css_frameworks'].append('Tailwind CSS')
        
        # Server technology from headers
        server = headers.get('Server', '')
        if server:
            tech_data['server_technology'].append(server)
        
        # Additional server indicators
        for header, value in headers.items():
            header_lower = header.lower()
            if 'nginx' in value.lower():
                tech_data['server_technology'].append('Nginx')
            elif 'apache' in value.lower():
                tech_data['server_technology'].append('Apache')
            elif 'cloudflare' in value.lower():
                tech_data['cdn_usage'].append('Cloudflare')
        
        # Remove duplicates
        for key in tech_data:
            if isinstance(tech_data[key], list):
                tech_data[key] = list(set(tech_data[key]))
        
        return {'technical_info': tech_data}
    
    def extract_seo_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract SEO-related metadata
        """
        seo_data = {
            'canonical_url': '',
            'alternate_urls': [],
            'hreflang': {},
            'structured_data': [],
            'headings': {
                'h1': [],
                'h2': [],
                'h3': []
            },
            'images': {
                'total_count': 0,
                'missing_alt': 0,
                'alt_texts': []
            },
            'links': {
                'internal': 0,
                'external': 0,
                'total': 0
            }
        }
        
        # Canonical URL
        canonical = soup.find('link', rel='canonical')
        if canonical:
            seo_data['canonical_url'] = canonical.get('href', '')
        
        # Alternate URLs
        alternates = soup.find_all('link', rel='alternate')
        for alt in alternates:
            hreflang = alt.get('hreflang', '')
            href = alt.get('href', '')
            if hreflang and href:
                seo_data['hreflang'][hreflang] = href
            elif href:
                seo_data['alternate_urls'].append(href)
        
        # Structured data (JSON-LD)
        json_ld_scripts = soup.find_all('script', type='application/ld+json')
        for script in json_ld_scripts:
            try:
                structured_data = json.loads(script.string)
                seo_data['structured_data'].append(structured_data)
            except:
                pass
        
        # Headings
        for level in ['h1', 'h2', 'h3']:
            headings = soup.find_all(level)
            seo_data['headings'][level] = [h.get_text().strip() for h in headings]
        
        # Images analysis
        images = soup.find_all('img')
        seo_data['images']['total_count'] = len(images)
        
        for img in images:
            alt = img.get('alt', '')
            if alt:
                seo_data['images']['alt_texts'].append(alt)
            else:
                seo_data['images']['missing_alt'] += 1
        
        # Links analysis
        links = soup.find_all('a', href=True)
        seo_data['links']['total'] = len(links)
        
        for link in links:
            href = link.get('href', '')
            if href.startswith('http'):
                seo_data['links']['external'] += 1
            elif href.startswith('/') or href.startswith('#'):
                seo_data['links']['internal'] += 1
        
        return {'seo_info': seo_data}
    
    def extract_social_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract social media metadata (Open Graph, Twitter Cards)
        """
        social_data = {
            'open_graph': {},
            'twitter_card': {},
            'facebook': {},
            'linkedin': {}
        }
        
        # Open Graph
        og_tags = soup.find_all('meta', property=lambda x: x and x.startswith('og:'))
        for tag in og_tags:
            prop = tag.get('property', '').replace('og:', '')
            content = tag.get('content', '')
            if prop and content:
                social_data['open_graph'][prop] = content
        
        # Twitter Card
        twitter_tags = soup.find_all('meta', attrs={'name': lambda x: x and x.startswith('twitter:')})
        for tag in twitter_tags:
            name = tag.get('name', '').replace('twitter:', '')
            content = tag.get('content', '')
            if name and content:
                social_data['twitter_card'][name] = content
        
        # Facebook specific
        fb_tags = soup.find_all('meta', property=lambda x: x and x.startswith('fb:'))
        for tag in fb_tags:
            prop = tag.get('property', '').replace('fb:', '')
            content = tag.get('content', '')
            if prop and content:
                social_data['facebook'][prop] = content
        
        return {'social_media': social_data}
    
    def extract_security_metadata(self, headers: Dict[str, str], soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract security-related metadata
        """
        security_data = {
            'headers': {},
            'forms': {
                'total': 0,
                'post_forms': 0,
                'get_forms': 0,
                'has_csrf_protection': False
            },
            'external_resources': [],
            'mixed_content': False,
            'security_score': 0
        }
        
        # Security headers
        security_headers = [
            'strict-transport-security',
            'content-security-policy',
            'x-frame-options',
            'x-content-type-options',
            'x-xss-protection',
            'referrer-policy',
            'permissions-policy'
        ]
        
        for header in security_headers:
            value = headers.get(header) or headers.get(header.title())
            if value:
                security_data['headers'][header] = value
                security_data['security_score'] += 1
        
        # Forms analysis
        forms = soup.find_all('form')
        security_data['forms']['total'] = len(forms)
        
        for form in forms:
            method = form.get('method', 'get').lower()
            if method == 'post':
                security_data['forms']['post_forms'] += 1
            else:
                security_data['forms']['get_forms'] += 1
            
            # Check for CSRF tokens
            csrf_inputs = form.find_all('input', attrs={'name': lambda x: x and 'csrf' in x.lower()})
            if csrf_inputs:
                security_data['forms']['has_csrf_protection'] = True
        
        # External resources
        external_resources = []
        
        # External scripts
        scripts = soup.find_all('script', src=True)
        for script in scripts:
            src = script.get('src', '')
            if src.startswith('http') and not any(domain in src for domain in ['.onion']):
                external_resources.append({'type': 'script', 'src': src})
        
        # External stylesheets
        links = soup.find_all('link', rel='stylesheet', href=True)
        for link in links:
            href = link.get('href', '')
            if href.startswith('http') and not any(domain in href for domain in ['.onion']):
                external_resources.append({'type': 'stylesheet', 'href': href})
        
        # External images
        images = soup.find_all('img', src=True)
        for img in images:
            src = img.get('src', '')
            if src.startswith('http') and not any(domain in src for domain in ['.onion']):
                external_resources.append({'type': 'image', 'src': src})
        
        security_data['external_resources'] = external_resources
        
        # Mixed content detection (HTTP resources on HTTPS pages)
        # Note: Less relevant for .onion sites but good for analysis
        if any(resource['src'].startswith('http://') for resource in external_resources if 'src' in resource):
            security_data['mixed_content'] = True
        
        return {'security_info': security_data}
    
    def extract_content_metadata(self, soup: BeautifulSoup, content: str) -> Dict[str, Any]:
        """
        Extract content-related metadata
        """
        content_data = {
            'word_count': 0,
            'text_length': 0,
            'reading_time_minutes': 0,
            'language_detected': '',
            'content_type': 'unknown',
            'forms_count': 0,
            'tables_count': 0,
            'lists_count': 0,
            'media_count': {
                'images': 0,
                'videos': 0,
                'audio': 0
            }
        }
        
        # Extract text content
        if soup:
            text_content = soup.get_text()
            words = text_content.split()
            
            content_data['word_count'] = len(words)
            content_data['text_length'] = len(text_content)
            content_data['reading_time_minutes'] = max(1, len(words) // 200)  # Average reading speed
        
        # Content type detection
        content_lower = content.lower()
        
        if any(keyword in content_lower for keyword in ['buy', 'sell', 'price', 'cart', 'payment']):
            content_data['content_type'] = 'marketplace'
        elif any(keyword in content_lower for keyword in ['forum', 'thread', 'post', 'reply']):
            content_data['content_type'] = 'forum'
        elif any(keyword in content_lower for keyword in ['blog', 'article', 'news']):
            content_data['content_type'] = 'blog'
        elif any(keyword in content_lower for keyword in ['login', 'register', 'dashboard']):
            content_data['content_type'] = 'service'
        
        # Count elements
        if soup:
            content_data['forms_count'] = len(soup.find_all('form'))
            content_data['tables_count'] = len(soup.find_all('table'))
            content_data['lists_count'] = len(soup.find_all(['ul', 'ol']))
            
            content_data['media_count']['images'] = len(soup.find_all('img'))
            content_data['media_count']['videos'] = len(soup.find_all(['video', 'embed']))
            content_data['media_count']['audio'] = len(soup.find_all('audio'))
        
        # Simple language detection
        content_data['language_detected'] = self.detect_language_simple(text_content if soup else '')
        
        return {'content_info': content_data}
    
    def extract_server_metadata(self, headers: Dict[str, str]) -> Dict[str, Any]:
        """
        Extract server and hosting information
        """
        server_data = {
            'server': headers.get('Server', ''),
            'powered_by': headers.get('X-Powered-By', ''),
            'generator': headers.get('X-Generator', ''),
            'cloudflare': False,
            'compression': False,
            'caching': {},
            'response_time': 0,
            'content_encoding': headers.get('Content-Encoding', ''),
            'content_type': headers.get('Content-Type', ''),
            'last_modified': headers.get('Last-Modified', ''),
            'etag': headers.get('ETag', '')
        }
        
        # Cloudflare detection
        cf_headers = ['cf-ray', 'cf-cache-status', 'cf-connecting-ip']
        if any(header in headers for header in cf_headers):
            server_data['cloudflare'] = True
        
        # Compression detection
        if headers.get('Content-Encoding') in ['gzip', 'deflate', 'br']:
            server_data['compression'] = True
        
        # Caching headers
        cache_headers = ['cache-control', 'expires', 'pragma', 'last-modified']
        for header in cache_headers:
            value = headers.get(header) or headers.get(header.title())
            if value:
                server_data['caching'][header] = value
        
        return {'server_info': server_data}
    
    def detect_language_simple(self, text: str) -> str:
        """
        Simple language detection based on common words
        """
        if not text:
            return 'unknown'
        
        text_lower = text.lower()
        
        # Common words in different languages
        language_indicators = {
            'english': ['the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'was'],
            'russian': ['и', 'в', 'не', 'на', 'с', 'что', 'как', 'по', 'за', 'это'],
            'german': ['der', 'die', 'und', 'in', 'den', 'von', 'zu', 'das', 'mit', 'sich'],
            'french': ['le', 'de', 'et', 'à', 'un', 'il', 'être', 'et', 'en', 'avoir'],
            'spanish': ['de', 'la', 'que', 'el', 'en', 'y', 'a', 'es', 'se', 'no'],
            'chinese': ['的', '一', '是', '在', '了', '不', '和', '有', '大', '为'],
            'japanese': ['の', 'に', 'は', 'を', 'た', 'が', 'で', 'て', 'と', 'し']
        }
        
        scores = {}
        for language, indicators in language_indicators.items():
            score = sum(text_lower.count(word) for word in indicators)
            if score > 0:
                scores[language] = score
        
        if scores:
            return max(scores, key=scores.get)
        
        return 'unknown'
    
    async def extract_multiple(self, urls: List[str]) -> List[Dict[str, Any]]:
        """
        Extract metadata from multiple URLs concurrently
        """
        print(f"📊 Extracting metadata from {len(urls)} URLs")
        
        tasks = [self.extract(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed_results.append({
                    'url': urls[i],
                    'error': str(result),
                    'extracted_at': datetime.utcnow().isoformat()
                })
            else:
                processed_results.append(result)
        
        successful = sum(1 for r in processed_results if 'error' not in r)
        print(f"✅ Metadata extraction completed: {successful}/{len(urls)} successful")
        
        return processed_results
"""
Metadata extraction from web pages
"""

import asyncio
import aiohttp
from bs4 import BeautifulSoup
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

class MetadataExtractor:
    """Extract metadata from web pages"""
    
    def __init__(self):
        self.session = None
    
    async def get_session(self):
        """Get aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def extract(self, url: str) -> Dict[str, Any]:
        """Extract metadata from URL"""
        metadata = {
            'title': '',
            'description': '',
            'keywords': [],
            'language': '',
            'content_type': '',
            'server': '',
            'last_modified': '',
            'content_length': 0
        }
        
        try:
            session = await self.get_session()
            
            async with session.get(url) as response:
                if response.status == 200:
                    content = await response.text()
                    soup = BeautifulSoup(content, 'html.parser')
                    
                    # Extract title
                    title_tag = soup.find('title')
                    if title_tag:
                        metadata['title'] = title_tag.get_text().strip()
                    
                    # Extract meta tags
                    meta_tags = soup.find_all('meta')
                    for meta in meta_tags:
                        name = meta.get('name', '').lower()
                        content = meta.get('content', '')
                        
                        if name == 'description':
                            metadata['description'] = content
                        elif name == 'keywords':
                            metadata['keywords'] = [k.strip() for k in content.split(',')]
                        elif name in ['language', 'lang']:
                            metadata['language'] = content
                    
                    # Extract headers
                    metadata['content_type'] = response.headers.get('content-type', '')
                    metadata['server'] = response.headers.get('server', '')
                    metadata['last_modified'] = response.headers.get('last-modified', '')
                    metadata['content_length'] = len(content)
                    
        except Exception as e:
            logger.error(f"Metadata extraction failed for {url}: {e}")
        
        return metadata
    
    async def close(self):
        """Close session"""
        if self.session and not self.session.closed:
            await self.session.close()
