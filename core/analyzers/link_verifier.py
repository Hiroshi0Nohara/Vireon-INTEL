"""
Link verification and status checking
Verify .onion and regular links for accessibility
"""

import asyncio
import aiohttp
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse
import time
from datetime import datetime

class LinkVerifier:
    """
    Link verification and status checking
    Features:
    - HTTP status checking
    - Response time measurement
    - SSL/TLS verification
    - Onion link validation
    - Batch verification
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.session = None
        
        # HTTP status interpretations
        self.status_meanings = {
            200: 'active',
            301: 'redirect',
            302: 'redirect',
            403: 'forbidden',
            404: 'not_found',
            500: 'server_error',
            502: 'bad_gateway',
            503: 'service_unavailable',
            504: 'gateway_timeout'
        }
    
    async def verify(self, url: str) -> str:
        """Verify single URL and return status"""
        result = await self.verify_detailed(url)
        return result.get('status', 'error')
    
    async def verify_detailed(self, url: str) -> Dict[str, Any]:
        """Verify URL with detailed information"""
        start_time = time.time()
        
        try:
            # Parse URL
            parsed = urlparse(url)
            is_onion = parsed.hostname and parsed.hostname.endswith('.onion')
            
            # Choose appropriate session
            if is_onion and self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                session = await self.get_session()
                response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            response_time = time.time() - start_time
            
            async with response:
                status_code = response.status
                status = self.status_meanings.get(status_code, 'unknown')
                
                # Get response headers
                headers = dict(response.headers)
                
                # Basic content analysis
                content_length = headers.get('content-length', 0)
                content_type = headers.get('content-type', 'unknown')
                
                # Server information
                server = headers.get('server', 'unknown')

                # Extract <title> (cross-verified against onioff: active .onion
                # inspection reports the page title alongside status).
                title = ''
                try:
                    body = await response.text()
                    import re as _re
                    m = _re.search(r'<title[^>]*>(.*?)</title>', body[:200000],
                                   _re.IGNORECASE | _re.DOTALL)
                    if m:
                        title = _re.sub(r'\s+', ' ', m.group(1)).strip()[:200]
                except Exception:
                    title = ''
                
                return {
                    'url': url,
                    'status': status,
                    'status_code': status_code,
                    'response_time': round(response_time, 2),
                    'is_onion': is_onion,
                    'title': title,
                    'content_type': content_type,
                    'content_length': content_length,
                    'server': server,
                    'headers': headers,
                    'verified_at': datetime.utcnow().isoformat(),
                    'ssl_info': self.analyze_ssl(response) if not is_onion else None
                }
                
        except asyncio.TimeoutError:
            return {
                'url': url,
                'status': 'timeout',
                'status_code': 0,
                'response_time': time.time() - start_time,
                'error': 'Request timeout',
                'verified_at': datetime.utcnow().isoformat()
            }
        except Exception as e:
            return {
                'url': url,
                'status': 'error',
                'status_code': 0,
                'response_time': time.time() - start_time,
                'error': str(e),
                'verified_at': datetime.utcnow().isoformat()
            }
    
    async def verify_batch(self, urls: List[str], concurrent_limit: int = 10) -> List[Dict[str, Any]]:
        """Verify multiple URLs concurrently"""
        semaphore = asyncio.Semaphore(concurrent_limit)
        
        async def verify_with_semaphore(url):
            async with semaphore:
                return await self.verify_detailed(url)
        
        tasks = [verify_with_semaphore(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions
        verified_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                verified_results.append({
                    'url': urls[i],
                    'status': 'error',
                    'error': str(result),
                    'verified_at': datetime.utcnow().isoformat()
                })
            else:
                verified_results.append(result)
        
        return verified_results
    
    async def get_session(self):
        """Get or create aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30, connect=10)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    def analyze_ssl(self, response) -> Dict[str, Any]:
        """Analyze SSL/TLS information"""
        try:
            # This is a simplified SSL analysis
            # In a real implementation, you'd want more detailed SSL cert analysis
            ssl_info = {
                'https': response.url.scheme == 'https',
                'ssl_version': 'unknown',
                'cipher': 'unknown',
                'certificate_valid': True  # Simplified - would need actual cert validation
            }
            
            # Check security headers
            headers = response.headers
            security_headers = {
                'strict_transport_security': 'strict-transport-security' in headers,
                'content_security_policy': 'content-security-policy' in headers,
                'x_frame_options': 'x-frame-options' in headers,
                'x_content_type_options': 'x-content-type-options' in headers
            }
            
            ssl_info['security_headers'] = security_headers
            return ssl_info
            
        except Exception as e:
            return {'error': str(e)}
    
    def is_onion_url(self, url: str) -> bool:
        """Check if URL is a .onion address"""
        try:
            parsed = urlparse(url)
            return parsed.hostname and parsed.hostname.endswith('.onion')
        except:
            return False
    
    def validate_onion_address(self, url: str) -> Dict[str, Any]:
        """Validate .onion address format"""
        try:
            parsed = urlparse(url)
            hostname = parsed.hostname
            
            if not hostname or not hostname.endswith('.onion'):
                return {'valid': False, 'reason': 'Not an onion address'}
            
            # Remove .onion suffix
            onion_part = hostname[:-6]
            
            # V2 onion addresses are 16 characters, V3 are 56 characters
            if len(onion_part) == 16:
                version = 'v2'
                valid = onion_part.isalnum()
            elif len(onion_part) == 56:
                version = 'v3'
                valid = onion_part.isalnum()
            else:
                return {'valid': False, 'reason': 'Invalid onion address length'}
            
            return {
                'valid': valid,
                'version': version,
                'length': len(onion_part),
                'hostname': hostname
            }
            
        except Exception as e:
            return {'valid': False, 'reason': str(e)}
    
    async def check_connectivity(self, urls: List[str]) -> Dict[str, Any]:
        """Check overall connectivity statistics"""
        results = await self.verify_batch(urls)
        
        total = len(results)
        active = sum(1 for r in results if r.get('status') == 'active')
        errors = sum(1 for r in results if r.get('status') == 'error')
        timeouts = sum(1 for r in results if r.get('status') == 'timeout')
        
        avg_response_time = sum(r.get('response_time', 0) for r in results) / total if total > 0 else 0
        
        return {
            'total_checked': total,
            'active': active,
            'errors': errors,
            'timeouts': timeouts,
            'success_rate': (active / total * 100) if total > 0 else 0,
            'average_response_time': round(avg_response_time, 2),
            'checked_at': datetime.utcnow().isoformat()
        }

    async def check_availability_head(self, url: str) -> Dict[str, Any]:
        """Lightweight availability check via HTTP HEAD (tor-onion-site-scraper technique).

        Returns {url, reachable, status_code} using a HEAD request (lighter than
        a full GET). Falls back to GET if the server rejects HEAD (405/501).
        """
        try:
            session = await self.get_session()
            try:
                async with session.head(url, timeout=aiohttp.ClientTimeout(total=10),
                                        allow_redirects=True) as resp:
                    if resp.status in (405, 501):
                        raise aiohttp.ClientResponseError(
                            resp.request_info, resp.history, status=resp.status,
                            message="HEAD not allowed")
                    return {'url': url, 'reachable': resp.status < 400,
                            'status_code': resp.status, 'method': 'HEAD'}
            except aiohttp.ClientResponseError:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15),
                                       allow_redirects=True) as resp:
                    return {'url': url, 'reachable': resp.status < 400,
                            'status_code': resp.status, 'method': 'GET'}
        except Exception as e:
            return {'url': url, 'reachable': False, 'status_code': 0,
                    'error': str(e), 'method': 'HEAD'}

    
    async def close(self):
        """Close the session"""
        if self.session and not self.session.closed:
            await self.session.close()