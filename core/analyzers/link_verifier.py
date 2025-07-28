"""
Link verification and status checking for .onion sites
Checks link availability, response times, and basic security
"""

import asyncio
import aiohttp
from typing import Dict, List, Any, Optional, Tuple
from urllib.parse import urlparse, urljoin
from datetime import datetime, timedelta
import time
import ssl

from core.tor_manager import TorManager
from config import Config

class LinkVerifier:
    """
    Comprehensive link verification for .onion sites
    Features:
    - Link availability checking
    - Response time measurement
    - Basic security analysis
    - Bulk verification with concurrency control
    - Caching for performance
    """
    
    def __init__(self, tor_manager: Optional[TorManager] = None):
        self.config = Config()
        self.tor_manager = tor_manager or TorManager()
        
        # Verification cache
        self.verification_cache = {}
        self.cache_duration = timedelta(minutes=30)  # Cache results for 30 minutes
        
        # Statistics
        self.stats = {
            'total_verified': 0,
            'active_links': 0,
            'inactive_links': 0,
            'error_links': 0,
            'cache_hits': 0
        }
    
    async def verify(self, url: str) -> str:
        """
        Verify a single URL and return status
        Returns: 'active', 'inactive', 'error', 'timeout'
        """
        # Check cache first
        cache_key = url
        if cache_key in self.verification_cache:
            cached_result, cached_time = self.verification_cache[cache_key]
            if datetime.utcnow() - cached_time < self.cache_duration:
                self.stats['cache_hits'] += 1
                return cached_result['status']
        
        print(f"🔗 Verifying link: {url}")
        
        try:
            start_time = time.time()
            
            # Use Tor if available and it's an .onion URL
            if self.is_onion_url(url) and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                # For clearnet URLs or when Tor is not available
                connector = aiohttp.TCPConnector(ssl=False)  # Disable SSL verification for .onion
                timeout = aiohttp.ClientTimeout(total=15)
                
                async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                    response = await session.get(url)
            
            response_time = time.time() - start_time
            
            async with response:
                status = self.determine_status(response.status)
                
                verification_result = {
                    'url': url,
                    'status': status,
                    'status_code': response.status,
                    'response_time': response_time,
                    'headers': dict(response.headers),
                    'verified_at': datetime.utcnow().isoformat()
                }
                
                # Cache the result
                self.verification_cache[cache_key] = (verification_result, datetime.utcnow())
                
                # Update statistics
                self.stats['total_verified'] += 1
                if status == 'active':
                    self.stats['active_links'] += 1
                elif status == 'inactive':
                    self.stats['inactive_links'] += 1
                else:
                    self.stats['error_links'] += 1
                
                return status
                
        except asyncio.TimeoutError:
            print(f"⏰ Timeout for {url}")
            result = {
                'url': url,
                'status': 'timeout',
                'error': 'Request timeout',
                'verified_at': datetime.utcnow().isoformat()
            }
            self.verification_cache[cache_key] = (result, datetime.utcnow())
            self.stats['total_verified'] += 1
            self.stats['error_links'] += 1
            return 'timeout'
            
        except Exception as e:
            print(f"❌ Error verifying {url}: {e}")
            result = {
                'url': url,
                'status': 'error',
                'error': str(e),
                'verified_at': datetime.utcnow().isoformat()
            }
            self.verification_cache[cache_key] = (result, datetime.utcnow())
            self.stats['total_verified'] += 1
            self.stats['error_links'] += 1
            return 'error'
    
    def determine_status(self, status_code: int) -> str:
        """
        Determine link status based on HTTP status code
        """
        if 200 <= status_code < 300:
            return 'active'
        elif 300 <= status_code < 400:
            return 'active'  # Redirects are considered active
        elif status_code == 404:
            return 'inactive'
        elif 400 <= status_code < 500:
            return 'inactive'
        elif 500 <= status_code < 600:
            return 'error'  # Server errors
        else:
            return 'error'
    
    async def verify_detailed(self, url: str) -> Dict[str, Any]:
        """
        Perform detailed verification with additional analysis
        """
        print(f"🔍 Detailed verification for: {url}")
        
        try:
            start_time = time.time()
            
            # Use appropriate method based on URL type
            if self.is_onion_url(url) and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                connector = aiohttp.TCPConnector(ssl=False)
                timeout = aiohttp.ClientTimeout(total=20)
                
                async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
                    response = await session.get(url)
            
            response_time = time.time() - start_time
            
            async with response:
                content = await response.text()
                headers = dict(response.headers)
                
                # Basic analysis
                analysis = {
                    'url': url,
                    'status': self.determine_status(response.status),
                    'status_code': response.status,
                    'response_time': response_time,
                    'content_length': len(content),
                    'headers': headers,
                    'security_analysis': self.analyze_security_headers(headers),
                    'content_analysis': self.analyze_content(content),
                    'server_info': self.extract_server_info(headers),
                    'verified_at': datetime.utcnow().isoformat()
                }
                
                return analysis
                
        except Exception as e:
            return {
                'url': url,
                'status': 'error',
                'error': str(e),
                'verified_at': datetime.utcnow().isoformat()
            }
    
    async def verify_multiple(self, urls: List[str], max_concurrent: int = 10) -> Dict[str, str]:
        """
        Verify multiple URLs concurrently
        """
        print(f"🔗 Verifying {len(urls)} links with {max_concurrent} concurrent connections")
        
        # Create semaphore to limit concurrent connections
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def verify_with_semaphore(url):
            async with semaphore:
                return await self.verify(url)
        
        # Execute verifications
        tasks = [verify_with_semaphore(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        verification_results = {}
        for i, result in enumerate(results):
            url = urls[i]
            if isinstance(result, Exception):
                verification_results[url] = 'error'
                print(f"❌ Exception verifying {url}: {result}")
            else:
                verification_results[url] = result
        
        # Summary
        active_count = sum(1 for status in verification_results.values() if status == 'active')
        print(f"✅ Verification completed: {active_count}/{len(urls)} active links")
        
        return verification_results
    
    def analyze_security_headers(self, headers: Dict[str, str]) -> Dict[str, Any]:
        """
        Analyze security-related headers
        """
        security_analysis = {
            'security_score': 0,
            'secure_headers': [],
            'missing_headers': [],
            'issues': []
        }
        
        # Important security headers
        important_headers = {
            'strict-transport-security': 'HSTS protection',
            'content-security-policy': 'CSP protection',
            'x-frame-options': 'Clickjacking protection',
            'x-content-type-options': 'MIME type sniffing protection',
            'x-xss-protection': 'XSS protection',
            'referrer-policy': 'Referrer policy'
        }
        
        headers_lower = {k.lower(): v for k, v in headers.items()}
        
        for header, description in important_headers.items():
            if header in headers_lower:
                security_analysis['secure_headers'].append({
                    'header': header,
                    'value': headers_lower[header],
                    'description': description
                })
                security_analysis['security_score'] += 1
            else:
                security_analysis['missing_headers'].append({
                    'header': header,
                    'description': description
                })
        
        # Check for potentially problematic headers
        server_header = headers_lower.get('server', '')
        if server_header:
            # Check if server reveals too much information
            revealing_indicators = ['apache/', 'nginx/', 'iis/', 'php/']
            if any(indicator in server_header.lower() for indicator in revealing_indicators):
                security_analysis['issues'].append('Server header reveals version information')
        
        # Check for insecure cookies
        set_cookie = headers_lower.get('set-cookie', '')
        if set_cookie and 'secure' not in set_cookie.lower():
            security_analysis['issues'].append('Cookies may not be secure')
        
        return security_analysis
    
    def analyze_content(self, content: str) -> Dict[str, Any]:
        """
        Analyze page content for basic insights
        """
        content_analysis = {
            'content_type': 'unknown',
            'has_forms': False,
            'external_resources': False,
            'javascript_present': False,
            'title': '',
            'word_count': 0
        }
        
        content_lower = content.lower()
        
        # Detect content type
        if any(keyword in content_lower for keyword in ['buy', 'sell', 'price', 'cart']):
            content_analysis['content_type'] = 'marketplace'
        elif any(keyword in content_lower for keyword in ['forum', 'thread', 'post']):
            content_analysis['content_type'] = 'forum'
        elif any(keyword in content_lower for keyword in ['blog', 'article', 'news']):
            content_analysis['content_type'] = 'blog'
        elif any(keyword in content_lower for keyword in ['search', 'engine']):
            content_analysis['content_type'] = 'search_engine'
        
        # Check for forms
        if '<form' in content_lower:
            content_analysis['has_forms'] = True
        
        # Check for external resources
        if 'http://' in content or 'https://' in content:
            content_analysis['external_resources'] = True
        
        # Check for JavaScript
        if '<script' in content_lower:
            content_analysis['javascript_present'] = True
        
        # Extract title
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content, 'html.parser')
            title_tag = soup.find('title')
            if title_tag:
                content_analysis['title'] = title_tag.get_text().strip()
            
            # Word count from text content
            text_content = soup.get_text()
            words = text_content.split()
            content_analysis['word_count'] = len(words)
            
        except Exception:
            pass
        
        return content_analysis
    
    def extract_server_info(self, headers: Dict[str, str]) -> Dict[str, Any]:
        """
        Extract server and hosting information
        """
        server_info = {
            'server': '',
            'powered_by': '',
            'cloudflare': False,
            'technology_stack': []
        }
        
        headers_lower = {k.lower(): v for k, v in headers.items()}
        
        # Server information
        server_info['server'] = headers_lower.get('server', '')
        server_info['powered_by'] = headers_lower.get('x-powered-by', '')
        
        # Cloudflare detection
        cf_headers = ['cf-ray', 'cf-cache-status', 'server']
        if any('cloudflare' in headers_lower.get(h, '').lower() for h in cf_headers):
            server_info['cloudflare'] = True
        
        # Technology detection
        for header, value in headers_lower.items():
            value_lower = value.lower()
            
            if 'php' in value_lower:
                server_info['technology_stack'].append('PHP')
            elif 'asp.net' in value_lower:
                server_info['technology_stack'].append('ASP.NET')
            elif 'express' in value_lower:
                server_info['technology_stack'].append('Express.js')
            elif 'django' in value_lower:
                server_info['technology_stack'].append('Django')
            elif 'flask' in value_lower:
                server_info['technology_stack'].append('Flask')
        
        return server_info
    
    def is_onion_url(self, url: str) -> bool:
        """
        Check if URL is a .onion address
        """
        try:
            parsed = urlparse(url)
            return parsed.hostname and parsed.hostname.endswith('.onion')
        except:
            return False
    
    async def monitor_links(self, urls: List[str], interval_minutes: int = 60) -> None:
        """
        Monitor links continuously and track status changes
        """
        print(f"📊 Starting link monitoring for {len(urls)} URLs (interval: {interval_minutes} minutes)")
        
        monitoring_data = {}
        
        while True:
            try:
                # Verify all URLs
                results = await self.verify_multiple(urls)
                
                # Check for status changes
                for url, status in results.items():
                    if url in monitoring_data:
                        previous_status = monitoring_data[url]['last_status']
                        if previous_status != status:
                            print(f"🔄 Status change for {url}: {previous_status} -> {status}")
                            
                            # Update monitoring data
                            monitoring_data[url]['status_changes'].append({
                                'from': previous_status,
                                'to': status,
                                'timestamp': datetime.utcnow().isoformat()
                            })
                    else:
                        monitoring_data[url] = {
                            'first_seen': datetime.utcnow().isoformat(),
                            'status_changes': []
                        }
                    
                    monitoring_data[url]['last_status'] = status
                    monitoring_data[url]['last_check'] = datetime.utcnow().isoformat()
                
                # Wait for next check
                await asyncio.sleep(interval_minutes * 60)
                
            except Exception as e:
                print(f"❌ Error in link monitoring: {e}")
                await asyncio.sleep(60)  # Wait 1 minute before retrying
    
    def clear_cache(self):
        """
        Clear verification cache
        """
        self.verification_cache.clear()
        print("🗑️ Link verification cache cleared")
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        Get verification statistics
        """
        cache_size = len(self.verification_cache)
        
        return {
            **self.stats,
            'cache_size': cache_size,
            'cache_hit_rate': (self.stats['cache_hits'] / max(1, self.stats['total_verified'])) * 100
        }
    
    def export_verification_results(self) -> List[Dict[str, Any]]:
        """
        Export all cached verification results
        """
        results = []
        
        for url, (result, cached_time) in self.verification_cache.items():
            export_result = result.copy()
            export_result['cached_at'] = cached_time.isoformat()
            results.append(export_result)
        
        return results
