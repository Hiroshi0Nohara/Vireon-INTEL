"""
Metadata extraction from web pages and documents
Advanced metadata analysis and information extraction
"""

import asyncio
import aiohttp
from typing import Dict, Any, List, Optional
from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin
from datetime import datetime
import re
import hashlib

class MetadataExtractor:
    """
    Extract comprehensive metadata from web pages
    Features:
    - HTML meta tags
    - Social media metadata (Open Graph, Twitter Cards)
    - Technical metadata (headers, response info)
    - Content analysis
    - Link analysis
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.session = None
    
    async def extract(self, url: str) -> Dict[str, Any]:
        """Extract metadata from a URL"""
        print(f"📊 Extracting metadata from: {url}")
        
        try:
            # Fetch page content
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status != 200:
                    return {
                        'url': url,
                        'status': 'error',
                        'status_code': response.status,
                        'error': f'HTTP {response.status}',
                        'extracted_at': datetime.utcnow().isoformat()
                    }
                
                content = await response.text()
                return await self.extract_from_content(content, url, response)
                
        except Exception as e:
            print(f"Metadata extraction failed for {url}: {e}")
            return {
                'url': url,
                'status': 'error',
                'error': str(e),
                'extracted_at': datetime.utcnow().isoformat()
            }
    
    async def extract_from_content(self, content: str, url: str, response) -> Dict[str, Any]:
        """Extract metadata from HTML content"""
        soup = BeautifulSoup(content, 'html.parser')
        
        metadata = {
            'url': url,
            'status': 'success',
            'extracted_at': datetime.utcnow().isoformat(),
            
            # Basic page info
            'basic': self.extract_basic_metadata(soup),
            
            # HTML meta tags
            'meta_tags': self.extract_meta_tags(soup),
            
            # Social media metadata
            'social': self.extract_social_metadata(soup),
            
            # Technical metadata
            'technical': self.extract_technical_metadata(soup, response, content),
            
            # Content analysis
            'content': self.extract_content_metadata(soup),
            
            # Link analysis
            'links': self.extract_link_metadata(soup, url),
            
            # Security metadata
            'security': self.extract_security_metadata(response, soup)
        }
        
        return metadata
    
    def extract_basic_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract basic page metadata"""
        basic = {}
        
        # Title
        title_elem = soup.find('title')
        basic['title'] = title_elem.get_text().strip() if title_elem else 'No Title'
        
        # Language
        html_elem = soup.find('html')
        if html_elem and html_elem.get('lang'):
            basic['language'] = html_elem['lang']
        
        # Character encoding
        charset_meta = soup.find('meta', attrs={'charset': True})
        if charset_meta:
            basic['charset'] = charset_meta['charset']
        else:
            # Check http-equiv content-type
            content_type_meta = soup.find('meta', attrs={'http-equiv': 'content-type'})
            if content_type_meta:
                content = content_type_meta.get('content', '')
                charset_match = re.search(r'charset=([^;]+)', content)
                if charset_match:
                    basic['charset'] = charset_match.group(1)
        
        # Viewport
        viewport_meta = soup.find('meta', attrs={'name': 'viewport'})
        if viewport_meta:
            basic['viewport'] = viewport_meta.get('content', '')
        
        return basic
    
    def extract_meta_tags(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract all meta tags"""
        meta_tags = {}
        
        for meta in soup.find_all('meta'):
            # Get meta name and content
            name = meta.get('name') or meta.get('property') or meta.get('http-equiv')
            content = meta.get('content')
            
            if name and content:
                meta_tags[name.lower()] = content
        
        return meta_tags
    
    def extract_social_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract social media metadata (Open Graph, Twitter Cards)"""
        social = {
            'open_graph': {},
            'twitter': {},
            'facebook': {}
        }
        
        # Open Graph
        for meta in soup.find_all('meta', property=re.compile(r'^og:')):
            prop = meta.get('property')
            content = meta.get('content')
            if prop and content:
                key = prop.replace('og:', '')
                social['open_graph'][key] = content
        
        # Twitter Cards
        for meta in soup.find_all('meta', attrs={'name': re.compile(r'^twitter:')}):
            name = meta.get('name')
            content = meta.get('content')
            if name and content:
                key = name.replace('twitter:', '')
                social['twitter'][key] = content
        
        # Facebook specific
        for meta in soup.find_all('meta', property=re.compile(r'^fb:')):
            prop = meta.get('property')
            content = meta.get('content')
            if prop and content:
                key = prop.replace('fb:', '')
                social['facebook'][key] = content
        
        return social
    
    def extract_technical_metadata(self, soup: BeautifulSoup, response, content: str) -> Dict[str, Any]:
        """Extract technical metadata"""
        technical = {}
        
        # Response headers
        technical['headers'] = dict(response.headers)
        technical['status_code'] = response.status
        
        # Content analysis
        technical['content_length'] = len(content)
        technical['content_hash'] = hashlib.md5(content.encode()).hexdigest()
        
        # HTML structure
        technical['html_structure'] = {
            'total_elements': len(soup.find_all()),
            'div_count': len(soup.find_all('div')),
            'span_count': len(soup.find_all('span')),
            'p_count': len(soup.find_all('p')),
            'img_count': len(soup.find_all('img')),
            'a_count': len(soup.find_all('a')),
            'form_count': len(soup.find_all('form')),
            'input_count': len(soup.find_all('input')),
            'script_count': len(soup.find_all('script')),
            'style_count': len(soup.find_all('style'))
        }
        
        # Scripts and stylesheets
        scripts = []
        for script in soup.find_all('script', src=True):
            scripts.append(script['src'])
        technical['external_scripts'] = scripts
        
        stylesheets = []
        for link in soup.find_all('link', rel='stylesheet'):
            if link.get('href'):
                stylesheets.append(link['href'])
        technical['external_stylesheets'] = stylesheets
        
        # Forms analysis
        forms = []
        for form in soup.find_all('form'):
            form_data = {
                'action': form.get('action', ''),
                'method': form.get('method', 'GET').upper(),
                'inputs': len(form.find_all('input')),
                'has_file_upload': bool(form.find('input', type='file'))
            }
            forms.append(form_data)
        technical['forms'] = forms
        
        return technical
    
    def extract_content_metadata(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract content-related metadata"""
        content = {}
        
        # Text content analysis
        text = soup.get_text()
        words = text.split()
        
        content['word_count'] = len(words)
        content['character_count'] = len(text)
        content['paragraph_count'] = len(soup.find_all('p'))
        
        # Headings
        headings = {}
        for i in range(1, 7):
            h_elements = soup.find_all(f'h{i}')
            if h_elements:
                headings[f'h{i}'] = [h.get_text().strip() for h in h_elements]
        content['headings'] = headings
        
        # Images
        images = []
        for img in soup.find_all('img'):
            img_data = {
                'src': img.get('src', ''),
                'alt': img.get('alt', ''),
                'title': img.get('title', ''),
                'width': img.get('width', ''),
                'height': img.get('height', '')
            }
            images.append(img_data)
        content['images'] = images[:20]  # Limit to first 20 images
        
        # Tables
        tables = []
        for table in soup.find_all('table'):
            table_data = {
                'rows': len(table.find_all('tr')),
                'columns': len(table.find('tr').find_all(['td', 'th'])) if table.find('tr') else 0,
                'has_header': bool(table.find('th'))
            }
            tables.append(table_data)
        content['tables'] = tables
        
        return content
    
    def extract_link_metadata(self, soup: BeautifulSoup, base_url: str) -> Dict[str, Any]:
        """Extract link-related metadata"""
        links = {
            'internal': [],
            'external': [],
            'onion': [],
            'email': [],
            'total_count': 0
        }
        
        base_domain = urlparse(base_url).netloc
        
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            
            if not href or href.startswith('#') or href.startswith('javascript:'):
                continue
            
            # Convert relative URLs to absolute
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)
            
            link_data = {
                'url': full_url,
                'text': link.get_text().strip(),
                'title': link.get('title', ''),
                'rel': link.get('rel', [])
            }
            
            if href.startswith('mailto:'):
                links['email'].append(link_data)
            elif parsed.netloc.endswith('.onion'):
                links['onion'].append(link_data)
            elif parsed.netloc == base_domain:
                links['internal'].append(link_data)
            else:
                links['external'].append(link_data)
        
        links['total_count'] = (len(links['internal']) + len(links['external']) + 
                              len(links['onion']) + len(links['email']))
        
        # Limit results
        for category in ['internal', 'external', 'onion', 'email']:
            links[category] = links[category][:50]
        
        return links
    
    def extract_security_metadata(self, response, soup: BeautifulSoup) -> Dict[str, Any]:
        """Extract security-related metadata"""
        security = {}
        
        # Check security headers
        headers = response.headers
        security_headers = {
            'strict_transport_security': headers.get('strict-transport-security'),
            'content_security_policy': headers.get('content-security-policy'),
            'x_frame_options': headers.get('x-frame-options'),
            'x_content_type_options': headers.get('x-content-type-options'),
            'x_xss_protection': headers.get('x-xss-protection'),
            'referrer_policy': headers.get('referrer-policy')
        }
        security['headers'] = {k: v for k, v in security_headers.items() if v}
        
        # HTTPS analysis
        security['https'] = response.url.scheme == 'https'
        
        # Forms security
        forms_security = []
        for form in soup.find_all('form'):
            form_security = {
                'action': form.get('action', ''),
                'method': form.get('method', 'GET').upper(),
                'has_csrf_token': bool(form.find('input', attrs={'name': re.compile(r'csrf|token')})),
                'posts_to_https': form.get('action', '').startswith('https://') if form.get('action') else False
            }
            forms_security.append(form_security)
        security['forms'] = forms_security
        
        return security
    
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