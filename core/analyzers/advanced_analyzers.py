"""
Advanced Analyzers - Comprehensive analysis features from all 23 scraper projects
Includes content analysis, security assessment, threat detection, and more
"""

import re
import hashlib
import json
import sqlite3
import requests
from datetime import datetime
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import warnings
from typing import List, Dict, Any, Optional
warnings.filterwarnings("ignore")

# Optional imports with graceful fallback
try:
    import nltk
    nltk.download('punkt', quiet=True)
    nltk.download('stopwords', quiet=True)
    nltk.download('vader_lexicon', quiet=True)
    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    from nltk.corpus import stopwords
    from nltk.tokenize import word_tokenize
    NLTK_AVAILABLE = True
except ImportError:
    NLTK_AVAILABLE = False
    print("NLTK not available - text analysis features will be limited")

try:
    from textblob import TextBlob
    TEXTBLOB_AVAILABLE = True
except ImportError:
    TEXTBLOB_AVAILABLE = False
    print("TextBlob not available - language detection will be limited")

try:
    import yara
    YARA_AVAILABLE = True
except ImportError:
    YARA_AVAILABLE = False

try:
    import magic
    MAGIC_AVAILABLE = True
except ImportError:
    MAGIC_AVAILABLE = False

class ContentAnalyzer:
    """Analyze webpage content for various patterns and indicators"""
    
    def __init__(self):
        if NLTK_AVAILABLE:
            try:
                self.sentiment_analyzer = SentimentIntensityAnalyzer()
                self.stop_words = set(stopwords.words('english'))
            except:
                self.sentiment_analyzer = None
                self.stop_words = set()
        else:
            self.sentiment_analyzer = None
            self.stop_words = set()
    
    def analyze_text_content(self, text, url=None):
        """Comprehensive text analysis"""
        analysis = {
            'url': url,
            'word_count': len(text.split()),
            'char_count': len(text),
            'language': 'unknown',
            'sentiment': {},
            'keywords': [],
            'suspicious_patterns': [],
            'cryptocurrency_mentions': [],
            'darkweb_indicators': [],
            'illegal_content_indicators': [],
            'contact_information': {
                'emails': [],
                'phone_numbers': [],
                'social_media': [],
                'messaging_apps': []
            }
        }
        
        try:
            # Language detection using TextBlob (if available)
            if TEXTBLOB_AVAILABLE:
                try:
                    blob = TextBlob(text)
                    analysis['language'] = blob.detect_language()
                except:
                    analysis['language'] = 'unknown'
            
            # Sentiment analysis (if NLTK available)
            if self.sentiment_analyzer and NLTK_AVAILABLE:
                try:
                    sentiment_scores = self.sentiment_analyzer.polarity_scores(text)
                    analysis['sentiment'] = sentiment_scores
                except:
                    pass
            
            # Extract keywords (if NLTK available)
            if NLTK_AVAILABLE and self.stop_words:
                try:
                    words = word_tokenize(text.lower())
                    filtered_words = [w for w in words if w.isalpha() and w not in self.stop_words and len(w) > 3]
                    word_freq = {}
                    for word in filtered_words:
                        word_freq[word] = word_freq.get(word, 0) + 1
                    analysis['keywords'] = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:20]
                except:
                    # Fallback to simple word frequency without NLTK
                    words = text.lower().split()
                    word_freq = {}
                    for word in words:
                        if len(word) > 3 and word.isalpha():
                            word_freq[word] = word_freq.get(word, 0) + 1
                    analysis['keywords'] = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:10]
            else:
                # Simple fallback word frequency
                words = text.lower().split()
                word_freq = {}
                for word in words:
                    if len(word) > 3 and word.isalpha():
                        word_freq[word] = word_freq.get(word, 0) + 1
                analysis['keywords'] = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:10]
            
            # Detect suspicious patterns
            suspicious_patterns = {
                'weapon_sales': [r'\b(gun|weapon|firearm|rifle|pistol|ammo|ammunition)\s+(for\s+)?sale\b', 
                               r'\bselling\s+(guns|weapons|firearms)\b'],
                'drug_sales': [r'\b(cocaine|heroin|meth|mdma|lsd|cannabis|weed|pills)\s+(for\s+)?sale\b',
                              r'\bselling\s+(drugs|cocaine|heroin|meth)\b'],
                'fraud_services': [r'\b(credit\s+card|cc|cvv|dumps|fraud|scam|fake\s+id)\b',
                                 r'\b(money\s+laundering|bitcoin\s+mixing|tumbler)\b'],
                'hacking_services': [r'\b(hack|ddos|botnet|malware|ransomware|exploit)\s+service\b',
                                   r'\b(hacking|cracking|phishing)\s+tools?\b'],
                'stolen_data': [r'\b(stolen|leaked|hacked)\s+(database|data|accounts?)\b',
                              r'\b(dumps|combo\s+list|account\s+list)\b']
            }
            
            for category, patterns in suspicious_patterns.items():
                for pattern in patterns:
                    matches = re.findall(pattern, text, re.IGNORECASE)
                    if matches:
                        analysis['suspicious_patterns'].append({
                            'category': category,
                            'pattern': pattern,
                            'matches': matches
                        })
            
            # Cryptocurrency mentions
            crypto_patterns = [
                r'\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b',  # Bitcoin addresses
                r'\b0x[a-fA-F0-9]{40}\b',  # Ethereum addresses
                r'\b(bitcoin|btc|ethereum|eth|monero|xmr|zcash|litecoin|ltc)\b'
            ]
            
            for pattern in crypto_patterns:
                matches = re.findall(pattern, text, re.IGNORECASE)
                analysis['cryptocurrency_mentions'].extend(matches)
            
            # Darkweb indicators
            darkweb_indicators = [
                r'\.onion\b',
                r'\b(tor\s+browser|tails|whonix|vpn)\b',
                r'\b(pgp|encryption|encrypted)\b',
                r'\b(opsec|operational\s+security)\b'
            ]
            
            for pattern in darkweb_indicators:
                if re.search(pattern, text, re.IGNORECASE):
                    analysis['darkweb_indicators'].append(pattern)
            
            # Contact information extraction
            # Emails
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            analysis['contact_information']['emails'] = re.findall(email_pattern, text)
            
            # Phone numbers
            phone_patterns = [
                r'(\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4})',
                r'(\+?[0-9]{1,3}[-.\s]?[0-9]{2,4}[-.\s]?[0-9]{2,4}[-.\s]?[0-9]{2,4})'
            ]
            for pattern in phone_patterns:
                analysis['contact_information']['phone_numbers'].extend(re.findall(pattern, text))
            
            # Social media handles
            social_patterns = {
                'telegram': r'@[A-Za-z0-9_]+|t\.me/[A-Za-z0-9_]+',
                'wickr': r'\bwickr:\s*[A-Za-z0-9_]+',
                'signal': r'\bsignal:\s*[A-Za-z0-9_+]+',
                'jabber': r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(onion|i2p)'
            }
            
            for platform, pattern in social_patterns.items():
                matches = re.findall(pattern, text, re.IGNORECASE)
                if matches:
                    analysis['contact_information']['messaging_apps'].append({
                        'platform': platform,
                        'handles': matches
                    })
            
        except Exception as e:
            print(f"Content analysis error: {e}")
        
        return analysis

    def count_keyword_occurrences(self, text: str, keywords: List[str]) -> Dict[str, int]:
        """Count occurrences of each keyword in text (Darkweb-data-Crawler technique).

        darkweb-data-crawler fetches each found .onion page and counts how many
        times the search keyword appears. This exposes the same signal for a list
        of keywords. Case-insensitive; returns {keyword: count}.
        """
        lower = (text or "").lower()
        out = {}
        for kw in keywords:
            kwl = kw.lower()
            if kwl:
                out[kw] = lower.count(kwl)
        return out

class SecurityAnalyzer:
    """Security analysis inspired by OnionScan"""
    
    def __init__(self):
        self.security_headers = [
            'strict-transport-security',
            'content-security-policy',
            'x-frame-options',
            'x-content-type-options',
            'x-xss-protection',
            'referrer-policy'
        ]
    
    def analyze_security_headers(self, headers):
        """Analyze HTTP security headers"""
        security_analysis = {
            'security_score': 0,
            'missing_headers': [],
            'present_headers': {},
            'vulnerabilities': [],
            'recommendations': []
        }
        
        headers_lower = {k.lower(): v for k, v in headers.items()}
        
        for header in self.security_headers:
            if header in headers_lower:
                security_analysis['present_headers'][header] = headers_lower[header]
                security_analysis['security_score'] += 1
            else:
                security_analysis['missing_headers'].append(header)
        
        # Check for specific vulnerabilities
        if 'strict-transport-security' not in headers_lower:
            security_analysis['vulnerabilities'].append('Missing HSTS header - vulnerable to protocol downgrade attacks')
            security_analysis['recommendations'].append('Add Strict-Transport-Security header')
        
        if 'content-security-policy' not in headers_lower:
            security_analysis['vulnerabilities'].append('Missing CSP header - vulnerable to XSS attacks')
            security_analysis['recommendations'].append('Implement Content Security Policy')
        
        if 'server' in headers_lower:
            server_info = headers_lower['server'].lower()
            if any(tech in server_info for tech in ['apache', 'nginx', 'iis']):
                security_analysis['vulnerabilities'].append('Server information disclosure')
                security_analysis['recommendations'].append('Hide server version information')
        
        return security_analysis
    
    def analyze_ssl_certificate(self, url):
        """Analyze SSL certificate (if available)"""
        ssl_analysis = {
            'has_ssl': False,
            'certificate_info': {},
            'vulnerabilities': []
        }
        
        try:
            import ssl
            import socket
            from urllib.parse import urlparse
            
            parsed_url = urlparse(url)
            hostname = parsed_url.hostname
            port = parsed_url.port or (443 if parsed_url.scheme == 'https' else 80)
            
            if parsed_url.scheme == 'https':
                context = ssl.create_default_context()
                with socket.create_connection((hostname, port), timeout=10) as sock:
                    with context.wrap_socket(sock, server_hostname=hostname) as ssock:
                        cert = ssock.getpeercert()
                        ssl_analysis['has_ssl'] = True
                        ssl_analysis['certificate_info'] = {
                            'subject': dict(x[0] for x in cert['subject']),
                            'issuer': dict(x[0] for x in cert['issuer']),
                            'version': cert['version'],
                            'serial_number': cert['serialNumber'],
                            'not_before': cert['notBefore'],
                            'not_after': cert['notAfter']
                        }
        except Exception as e:
            ssl_analysis['vulnerabilities'].append(f'SSL analysis error: {str(e)}')
        
        return ssl_analysis
    
    def analyze_form_security(self, html_content, url):
        """Analyze forms for security issues"""
        soup = BeautifulSoup(html_content, 'html.parser')
        form_analysis = {
            'total_forms': 0,
            'insecure_forms': [],
            'secure_forms': [],
            'vulnerabilities': []
        }
        
        forms = soup.find_all('form')
        form_analysis['total_forms'] = len(forms)
        
        for i, form in enumerate(forms):
            form_data = {
                'form_index': i,
                'action': form.get('action', ''),
                'method': form.get('method', 'get').lower(),
                'inputs': [],
                'has_csrf_token': False,
                'has_password_field': False,
                'uses_https': False
            }
            
            # Analyze inputs
            for input_tag in form.find_all('input'):
                input_info = {
                    'type': input_tag.get('type', 'text'),
                    'name': input_tag.get('name', ''),
                    'required': input_tag.has_attr('required')
                }
                form_data['inputs'].append(input_info)
                
                if input_info['type'] == 'password':
                    form_data['has_password_field'] = True
                
                if 'csrf' in input_info['name'].lower() or 'token' in input_info['name'].lower():
                    form_data['has_csrf_token'] = True
            
            # Check if form uses HTTPS
            action_url = form_data['action']
            if action_url.startswith('https://') or (not action_url.startswith('http://') and url.startswith('https://')):
                form_data['uses_https'] = True
            
            # Determine if form is secure
            is_secure = True
            vulnerabilities = []
            
            if form_data['has_password_field'] and not form_data['uses_https']:
                is_secure = False
                vulnerabilities.append('Password field over HTTP')
            
            if form_data['method'] == 'get' and form_data['has_password_field']:
                is_secure = False
                vulnerabilities.append('Password field in GET request')
            
            if not form_data['has_csrf_token'] and form_data['method'] == 'post':
                vulnerabilities.append('Missing CSRF token')
            
            form_data['vulnerabilities'] = vulnerabilities
            
            if is_secure:
                form_analysis['secure_forms'].append(form_data)
            else:
                form_analysis['insecure_forms'].append(form_data)
        
        return form_analysis

class ThreatAnalyzer:
    """Threat analysis and pattern detection"""
    
    def __init__(self):
        self.threat_patterns = self.load_threat_patterns()
        
    def load_threat_patterns(self):
        """Load threat detection patterns"""
        return {
            'malware_indicators': [
                r'\b(virus|trojan|malware|ransomware|botnet|rootkit)\b',
                r'\b(payload|shellcode|exploit|backdoor)\b',
                r'\bdownload\s+(exe|zip|rar|7z|bat|cmd|ps1)\b'
            ],
            'phishing_indicators': [
                r'\b(login|password|account)\s+(verification|suspended|expired)\b',
                r'\b(urgent|immediate|action\s+required)\b',
                r'\b(click\s+here|verify\s+now|update\s+payment)\b'
            ],
            'illegal_marketplace': [
                r'\b(escrow|vendor|marketplace|storefront)\b',
                r'\b(shipping|stealth|packaging|discrete)\b',
                r'\b(reviews?|ratings?|feedback)\b.*\b(5/5|⭐|stars?)\b'
            ],
            'financial_fraud': [
                r'\b(money\s+transfer|western\s+union|bank\s+transfer)\b',
                r'\b(laundering|clean\s+money|dirty\s+money)\b',
                r'\b(investment|profit|guaranteed|roi)\s.*(bitcoin|crypto)\b'
            ]
        }
    
    def analyze_threats(self, content, url=None):
        """Comprehensive threat analysis"""
        threat_analysis = {
            'url': url,
            'risk_score': 0,
            'detected_threats': [],
            'threat_categories': {},
            'suspicious_indicators': [],
            'recommendations': []
        }
        
        try:
            content_lower = content.lower()
            
            # Check each threat category
            for category, patterns in self.threat_patterns.items():
                category_matches = []
                for pattern in patterns:
                    matches = re.findall(pattern, content_lower, re.IGNORECASE)
                    if matches:
                        category_matches.extend(matches)
                        threat_analysis['risk_score'] += len(matches)
                
                if category_matches:
                    threat_analysis['threat_categories'][category] = category_matches
                    threat_analysis['detected_threats'].append(category)
            
            # Additional specific checks
            if self.check_marketplace_indicators(content_lower):
                threat_analysis['suspicious_indicators'].append('Marketplace characteristics detected')
                threat_analysis['risk_score'] += 5
            
            if self.check_illegal_services(content_lower):
                threat_analysis['suspicious_indicators'].append('Illegal service offerings detected')
                threat_analysis['risk_score'] += 10
            
            # Generate recommendations based on risk score
            if threat_analysis['risk_score'] > 15:
                threat_analysis['recommendations'].append('High risk content - detailed investigation recommended')
            elif threat_analysis['risk_score'] > 5:
                threat_analysis['recommendations'].append('Medium risk content - monitor for changes')
            else:
                threat_analysis['recommendations'].append('Low risk content - routine monitoring')
            
        except Exception as e:
            print(f"Threat analysis error: {e}")
        
        return threat_analysis
    
    def check_marketplace_indicators(self, content):
        """Check for marketplace-specific indicators"""
        marketplace_indicators = [
            'add to cart', 'checkout', 'order', 'shipping',
            'vendor rating', 'feedback', 'escrow', 'stealth'
        ]
        return sum(1 for indicator in marketplace_indicators if indicator in content) >= 3
    
    def check_illegal_services(self, content):
        """Check for illegal service offerings"""
        illegal_services = [
            'identity theft', 'stolen credit card', 'fake passport',
            'money laundering', 'hitman', 'assassination',
            'child', 'underage', 'illegal weapon'
        ]
        return any(service in content for service in illegal_services)

class DataExtractionAnalyzer:
    """Extract and analyze various data types from content"""
    
    def extract_all_data(self, html_content, url):
        """Extract all possible data from HTML content"""
        soup = BeautifulSoup(html_content, 'html.parser')
        
        extracted_data = {
            'url': url,
            'extraction_timestamp': datetime.now(),
            'metadata': self.extract_metadata(soup),
            'links': self.extract_links(soup, url),
            'media': self.extract_media(soup, url),
            'text_content': self.extract_text_content(soup),
            'structured_data': self.extract_structured_data(soup),
            'contact_info': self.extract_contact_info(html_content),
            'financial_info': self.extract_financial_info(html_content),
            'technical_info': self.extract_technical_info(soup, html_content)
        }
        
        return extracted_data
    
    def extract_metadata(self, soup):
        """Extract metadata from HTML"""
        metadata = {
            'title': '',
            'description': '',
            'keywords': '',
            'author': '',
            'generator': '',
            'robots': ''
        }
        
        # Title
        title_tag = soup.find('title')
        if title_tag:
            metadata['title'] = title_tag.get_text(strip=True)
        
        # Meta tags
        meta_tags = soup.find_all('meta')
        for meta in meta_tags:
            name = meta.get('name', '').lower()
            content = meta.get('content', '')
            
            if name in metadata:
                metadata[name] = content
        
        return metadata
    
    def extract_links(self, soup, base_url):
        """Extract and categorize all links"""
        links = {
            'internal': [],
            'external': [],
            'onion': [],
            'suspicious': []
        }
        
        for a_tag in soup.find_all('a', href=True):
            href = a_tag['href']
            text = a_tag.get_text(strip=True)
            
            link_info = {
                'url': href,
                'text': text,
                'title': a_tag.get('title', '')
            }
            
            if '.onion' in href:
                links['onion'].append(link_info)
            elif href.startswith('http'):
                if urlparse(base_url).netloc in href:
                    links['internal'].append(link_info)
                else:
                    links['external'].append(link_info)
            
            # Check for suspicious links
            suspicious_patterns = ['download', 'crack', 'hack', 'virus', 'malware']
            if any(pattern in text.lower() for pattern in suspicious_patterns):
                links['suspicious'].append(link_info)
        
        return links
    
    def extract_media(self, soup, base_url):
        """Extract media elements"""
        media = {
            'images': [],
            'videos': [],
            'audio': []
        }
        
        # Images
        for img in soup.find_all('img'):
            img_info = {
                'src': img.get('src', ''),
                'alt': img.get('alt', ''),
                'title': img.get('title', ''),
                'width': img.get('width', ''),
                'height': img.get('height', '')
            }
            media['images'].append(img_info)
        
        # Videos
        for video in soup.find_all('video'):
            video_info = {
                'src': video.get('src', ''),
                'controls': video.has_attr('controls'),
                'autoplay': video.has_attr('autoplay')
            }
            media['videos'].append(video_info)
        
        return media
    
    def extract_text_content(self, soup):
        """Extract and analyze text content"""
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        text = soup.get_text()
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        
        return {
            'full_text': text,
            'word_count': len(text.split()),
            'char_count': len(text),
            'paragraphs': len(soup.find_all('p')),
            'headings': {
                'h1': len(soup.find_all('h1')),
                'h2': len(soup.find_all('h2')),
                'h3': len(soup.find_all('h3'))
            }
        }
    
    def extract_structured_data(self, soup):
        """Extract structured data (JSON-LD, microdata, etc.)"""
        structured_data = {
            'json_ld': [],
            'microdata': [],
            'opengraph': {}
        }
        
        # JSON-LD
        json_scripts = soup.find_all('script', type='application/ld+json')
        for script in json_scripts:
            try:
                data = json.loads(script.string)
                structured_data['json_ld'].append(data)
            except:
                pass
        
        # Open Graph
        og_tags = soup.find_all('meta', property=lambda x: x and x.startswith('og:'))
        for tag in og_tags:
            property_name = tag.get('property', '')
            content = tag.get('content', '')
            structured_data['opengraph'][property_name] = content
        
        return structured_data
    
    def extract_contact_info(self, html_content):
        """Extract contact information"""
        contact_patterns = {
            'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            'phone': r'(\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4})',
            'telegram': r'@[A-Za-z0-9_]+|t\.me/[A-Za-z0-9_]+',
            'wickr': r'wickr:\s*[A-Za-z0-9_]+',
            'jabber': r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(onion|i2p)'
        }
        
        contact_info = {}
        for contact_type, pattern in contact_patterns.items():
            matches = re.findall(pattern, html_content, re.IGNORECASE)
            contact_info[contact_type] = list(set(matches))
        
        return contact_info
    
    def extract_financial_info(self, html_content):
        """Extract financial information"""
        financial_patterns = {
            'bitcoin': r'\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b',
            'ethereum': r'\b0x[a-fA-F0-9]{40}\b',
            'monero': r'\b4[0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b',
            'credit_card': r'\b(?:\d{4}[-\s]?){3}\d{4}\b',
            'iban': r'\b[A-Z]{2}\d{2}[A-Z0-9]{4}\d{7}([A-Z0-9]?){0,16}\b'
        }
        
        financial_info = {}
        for fin_type, pattern in financial_patterns.items():
            matches = re.findall(pattern, html_content)
            financial_info[fin_type] = list(set(matches))
        
        return financial_info
    
    def extract_technical_info(self, soup, html_content):
        """Extract technical information"""
        tech_info = {
            'forms': len(soup.find_all('form')),
            'scripts': len(soup.find_all('script')),
            'stylesheets': len(soup.find_all('link', rel='stylesheet')),
            'iframes': len(soup.find_all('iframe')),
            'technologies': []
        }
        
        # Detect technologies
        tech_patterns = {
            'WordPress': r'wp-content|wp-includes',
            'Drupal': r'drupal|sites/default',
            'Joomla': r'joomla|/components/',
            'React': r'react|jsx',
            'Angular': r'angular|ng-',
            'Vue': r'vue\.js|vuejs',
            'jQuery': r'jquery',
            'Bootstrap': r'bootstrap'
        }
        
        for tech, pattern in tech_patterns.items():
            if re.search(pattern, html_content, re.IGNORECASE):
                tech_info['technologies'].append(tech)
        
        return tech_info

class ComprehensiveAnalyzer:
    """Main analyzer that combines all analysis capabilities"""
    
    def __init__(self):
        self.content_analyzer = ContentAnalyzer()
        self.security_analyzer = SecurityAnalyzer()
        self.threat_analyzer = ThreatAnalyzer()
        self.data_extractor = DataExtractionAnalyzer()
    
    def analyze_page(self, url, html_content, headers=None):
        """Perform comprehensive analysis of a webpage"""
        analysis_result = {
            'url': url,
            'analysis_timestamp': datetime.now(),
            'content_analysis': {},
            'security_analysis': {},
            'threat_analysis': {},
            'extracted_data': {},
            'overall_risk_score': 0,
            'recommendations': []
        }
        
        try:
            # Content analysis
            text_content = BeautifulSoup(html_content, 'html.parser').get_text()
            analysis_result['content_analysis'] = self.content_analyzer.analyze_text_content(text_content, url)
            
            # Security analysis
            if headers:
                analysis_result['security_analysis'] = self.security_analyzer.analyze_security_headers(headers)
                ssl_analysis = self.security_analyzer.analyze_ssl_certificate(url)
                analysis_result['security_analysis']['ssl'] = ssl_analysis
                
                form_analysis = self.security_analyzer.analyze_form_security(html_content, url)
                analysis_result['security_analysis']['forms'] = form_analysis
            
            # Threat analysis
            analysis_result['threat_analysis'] = self.threat_analyzer.analyze_threats(text_content, url)
            
            # Data extraction
            analysis_result['extracted_data'] = self.data_extractor.extract_all_data(html_content, url)
            
            # Calculate overall risk score
            risk_factors = [
                analysis_result['threat_analysis'].get('risk_score', 0),
                len(analysis_result['content_analysis'].get('suspicious_patterns', [])) * 2,
                (10 - analysis_result['security_analysis'].get('security_score', 0)) if headers else 0
            ]
            analysis_result['overall_risk_score'] = sum(risk_factors)
            
            # Generate recommendations
            if analysis_result['overall_risk_score'] > 20:
                analysis_result['recommendations'].append('HIGH RISK: Immediate investigation required')
            elif analysis_result['overall_risk_score'] > 10:
                analysis_result['recommendations'].append('MEDIUM RISK: Monitor closely')
            else:
                analysis_result['recommendations'].append('LOW RISK: Standard monitoring')
            
        except Exception as e:
            print(f"Comprehensive analysis error: {e}")
        
        return analysis_result
    
    def store_analysis_result(self, analysis_result):
        """Store analysis result in database"""
        try:
            with sqlite3.connect('data/vireon_intel.db') as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS analysis_results (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        url TEXT,
                        analysis_timestamp DATETIME,
                        overall_risk_score INTEGER,
                        content_analysis TEXT,
                        security_analysis TEXT,
                        threat_analysis TEXT,
                        extracted_data TEXT,
                        recommendations TEXT
                    )
                ''')
                
                cursor.execute('''
                    INSERT INTO analysis_results 
                    (url, analysis_timestamp, overall_risk_score, content_analysis, 
                     security_analysis, threat_analysis, extracted_data, recommendations)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    analysis_result['url'],
                    analysis_result['analysis_timestamp'],
                    analysis_result['overall_risk_score'],
                    json.dumps(analysis_result['content_analysis']),
                    json.dumps(analysis_result['security_analysis']),
                    json.dumps(analysis_result['threat_analysis']),
                    json.dumps(analysis_result['extracted_data']),
                    json.dumps(analysis_result['recommendations'])
                ))
                conn.commit()
        except Exception as e:
            print(f"Error storing analysis result: {e}")