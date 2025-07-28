"""
Email address extraction from web content
Supports various email patterns and obfuscation techniques
"""

import re
import asyncio
from typing import List, Dict, Any, Set, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from datetime import datetime

from core.tor_manager import TorManager

class EmailExtractor:
    """
    Advanced email extraction from web content
    Features:
    - Multiple email pattern detection
    - Obfuscation handling
    - Contact form detection
    - Email validation
    - Domain analysis
    """
    
    def __init__(self, tor_manager: Optional[TorManager] = None):
        self.tor_manager = tor_manager
        
        # Email regex patterns
        self.email_patterns = [
            # Standard email pattern
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            
            # Email with optional spaces (obfuscation)
            r'\b[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}\b',
            
            # Email with [at] and [dot] obfuscation
            r'\b[A-Za-z0-9._%+-]+\s*\[?at\]?\s*[A-Za-z0-9.-]+\s*\[?dot\]?\s*[A-Z|a-z]{2,}\b',
            
            # Email with (at) and (dot) obfuscation
            r'\b[A-Za-z0-9._%+-]+\s*\(?at\)?\s*[A-Za-z0-9.-]+\s*\(?dot\)?\s*[A-Z|a-z]{2,}\b',
            
            # Mailto links
            r'mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',
        ]
        
        # Common email obfuscation patterns
        self.obfuscation_patterns = {
            ' at ': '@',
            '[at]': '@',
            '(at)': '@',
            ' dot ': '.',
            '[dot]': '.',
            '(dot)': '.',
            ' AT ': '@',
            ' DOT ': '.',
            '_at_': '@',
            '_dot_': '.',
            '--at--': '@',
            '--dot--': '.',
        }
        
        # Suspicious email indicators
        self.suspicious_indicators = [
            'admin', 'support', 'contact', 'info', 'sales', 'help',
            'noreply', 'no-reply', 'donotreply', 'abuse', 'security'
        ]
        
        # Temporary/disposable email domains
        self.disposable_domains = {
            '10minutemail.com', 'guerrillamail.com', 'mailinator.com',
            'tempmail.org', 'throwaway.email', 'temp-mail.org',
            'yopmail.com', 'maildrop.cc', 'sharklasers.com'
        }
    
    async def extract(self, url: str) -> List[str]:
        """
        Extract emails from a single URL
        """
        print(f"📧 Extracting emails from: {url}")
        
        try:
            # Fetch page content
            if self.tor_manager and self.tor_manager.is_connected():
                response = await self.tor_manager.get_with_tor(url)
            else:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    response = await session.get(url, timeout=aiohttp.ClientTimeout(total=30))
            
            async with response:
                if response.status != 200:
                    print(f"❌ HTTP {response.status} for {url}")
                    return []
                
                content = await response.text()
                
                # Extract emails from content
                emails = self.extract_from_content(content)
                
                print(f"✅ Found {len(emails)} emails in {url}")
                return emails
                
        except Exception as e:
            print(f"❌ Email extraction failed for {url}: {e}")
            return []
    
    def extract_from_content(self, content: str) -> List[str]:
        """
        Extract emails from HTML content
        """
        all_emails = set()
        
        # Parse HTML
        soup = BeautifulSoup(content, 'html.parser')
        
        # Extract from text content
        text_content = soup.get_text()
        all_emails.update(self.extract_from_text(text_content))
        
        # Extract from HTML attributes
        all_emails.update(self.extract_from_html_attributes(soup))
        
        # Extract from mailto links
        all_emails.update(self.extract_from_mailto_links(soup))
        
        # Extract from contact forms
        all_emails.update(self.extract_from_contact_forms(soup))
        
        # Extract from JavaScript (simple patterns)
        all_emails.update(self.extract_from_javascript(content))
        
        # Clean and validate emails
        cleaned_emails = []
        for email in all_emails:
            cleaned = self.clean_email(email)
            if cleaned and self.is_valid_email(cleaned):
                cleaned_emails.append(cleaned)
        
        # Remove duplicates and sort
        return sorted(list(set(cleaned_emails)))
    
    def extract_from_text(self, text: str) -> Set[str]:
        """
        Extract emails from plain text using regex patterns
        """
        emails = set()
        
        for pattern in self.email_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                if isinstance(match, tuple):
                    # For groups in regex
                    email = match[0] if match[0] else match
                else:
                    email = match
                
                if email:
                    emails.add(email)
        
        return emails
    
    def extract_from_html_attributes(self, soup: BeautifulSoup) -> Set[str]:
        """
        Extract emails from HTML attributes
        """
        emails = set()
        
        # Check data attributes
        elements_with_data = soup.find_all(attrs=lambda x: x and any(
            'email' in attr.lower() for attr in x.keys()
        ))
        
        for element in elements_with_data:
            for attr, value in element.attrs.items():
                if 'email' in attr.lower() and isinstance(value, str):
                    found_emails = self.extract_from_text(value)
                    emails.update(found_emails)
        
        # Check href attributes (not just mailto)
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href', '')
            if '@' in href and not href.startswith('mailto:'):
                found_emails = self.extract_from_text(href)
                emails.update(found_emails)
        
        return emails
    
    def extract_from_mailto_links(self, soup: BeautifulSoup) -> Set[str]:
        """
        Extract emails from mailto links
        """
        emails = set()
        
        mailto_links = soup.find_all('a', href=lambda x: x and x.startswith('mailto:'))
        
        for link in mailto_links:
            href = link.get('href', '')
            # Remove mailto: prefix
            email_part = href.replace('mailto:', '')
            
            # Handle multiple emails and parameters
            if '?' in email_part:
                email_part = email_part.split('?')[0]
            
            if '&' in email_part:
                email_part = email_part.split('&')[0]
            
            # Split multiple emails
            if ',' in email_part:
                email_list = email_part.split(',')
                for email in email_list:
                    emails.add(email.strip())
            else:
                emails.add(email_part.strip())
        
        return emails
    
    def extract_from_contact_forms(self, soup: BeautifulSoup) -> Set[str]:
        """
        Extract emails from contact forms and their context
        """
        emails = set()
        
        forms = soup.find_all('form')
        for form in forms:
            # Check form action
            action = form.get('action', '')
            if action:
                found_emails = self.extract_from_text(action)
                emails.update(found_emails)
            
            # Check surrounding text
            parent = form.find_parent(['div', 'section', 'article'])
            if parent:
                form_context = parent.get_text()
                found_emails = self.extract_from_text(form_context)
                emails.update(found_emails)
            
            # Check for hidden inputs with emails
            hidden_inputs = form.find_all('input', type='hidden')
            for hidden in hidden_inputs:
                value = hidden.get('value', '')
                if value:
                    found_emails = self.extract_from_text(value)
                    emails.update(found_emails)
        
        return emails
    
    def extract_from_javascript(self, content: str) -> Set[str]:
        """
        Extract emails from JavaScript code (simple patterns)
        """
        emails = set()
        
        # Find script tags
        soup = BeautifulSoup(content, 'html.parser')
        scripts = soup.find_all('script')
        
        for script in scripts:
            if script.string:
                script_content = script.string
                
                # Look for common JS email patterns
                js_patterns = [
                    r'["\']([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})["\']',
                    r'email\s*:\s*["\']([^"\']+@[^"\']+)["\']',
                    r'contact\s*:\s*["\']([^"\']+@[^"\']+)["\']',
                ]
                
                for pattern in js_patterns:
                    matches = re.findall(pattern, script_content, re.IGNORECASE)
                    emails.update(matches)
        
        return emails
    
    def clean_email(self, email: str) -> str:
        """
        Clean and normalize email address
        """
        if not email:
            return ''
        
        # Remove extra whitespace
        email = email.strip()
        
        # Handle obfuscation
        for obfuscated, replacement in self.obfuscation_patterns.items():
            email = email.replace(obfuscated, replacement)
        
        # Remove surrounding quotes
        email = email.strip('\'"')
        
        # Convert to lowercase
        email = email.lower()
        
        # Remove any remaining HTML entities
        email = re.sub(r'&[a-zA-Z]+;', '', email)
        
        # Remove any non-email characters at the beginning/end
        email = re.sub(r'^[^a-zA-Z0-9]', '', email)
        email = re.sub(r'[^a-zA-Z0-9]$', '', email)
        
        return email
    
    def is_valid_email(self, email: str) -> bool:
        """
        Validate email address format
        """
        if not email or len(email) < 5:
            return False
        
        # Basic email validation regex
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(pattern, email):
            return False
        
        # Check for common invalid patterns
        invalid_patterns = [
            r'^[0-9]+@',  # Starts with only numbers
            r'@[0-9]+$',  # Ends with only numbers after @
            r'\.{2,}',    # Multiple consecutive dots
            r'@\.|\@',    # @ followed by dot or @ at start
        ]
        
        for invalid_pattern in invalid_patterns:
            if re.search(invalid_pattern, email):
                return False
        
        # Check domain length
        domain = email.split('@')[-1]
        if len(domain) < 3 or len(domain) > 255:
            return False
        
        return True
    
    def analyze_emails(self, emails: List[str]) -> Dict[str, Any]:
        """
        Analyze extracted emails for patterns and insights
        """
        if not emails:
            return {'total': 0}
        
        analysis = {
            'total': len(emails),
            'domains': {},
            'suspicious_count': 0,
            'disposable_count': 0,
            'role_based_count': 0,
            'unique_domains': 0,
            'domain_analysis': [],
            'suspicious_emails': [],
            'role_based_emails': []
        }
        
        # Analyze each email
        for email in emails:
            domain = email.split('@')[-1]
            
            # Count by domain
            analysis['domains'][domain] = analysis['domains'].get(domain, 0) + 1
            
            # Check for suspicious indicators
            local_part = email.split('@')[0]
            if any(indicator in local_part for indicator in self.suspicious_indicators):
                analysis['suspicious_count'] += 1
                analysis['suspicious_emails'].append(email)
            
            # Check for disposable/temporary emails
            if domain in self.disposable_domains:
                analysis['disposable_count'] += 1
            
            # Check for role-based emails
            role_keywords = ['admin', 'support', 'info', 'contact', 'sales', 'help']
            if any(keyword in local_part for keyword in role_keywords):
                analysis['role_based_count'] += 1
                analysis['role_based_emails'].append(email)
        
        # Domain analysis
        analysis['unique_domains'] = len(analysis['domains'])
        
        # Sort domains by frequency
        sorted_domains = sorted(analysis['domains'].items(), key=lambda x: x[1], reverse=True)
        analysis['domain_analysis'] = [
            {'domain': domain, 'count': count, 'percentage': (count/len(emails))*100}
            for domain, count in sorted_domains
        ]
        
        return analysis
    
    async def extract_multiple(self, urls: List[str]) -> Dict[str, List[str]]:
        """
        Extract emails from multiple URLs concurrently
        """
        print(f"📧 Extracting emails from {len(urls)} URLs")
        
        tasks = [self.extract(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        email_results = {}
        for i, result in enumerate(results):
            url = urls[i]
            if isinstance(result, Exception):
                print(f"❌ Failed to extract emails from {url}: {result}")
                email_results[url] = []
            else:
                email_results[url] = result
        
        # Summary
        total_emails = sum(len(emails) for emails in email_results.values())
        successful_extractions = sum(1 for emails in email_results.values() if emails)
        
        print(f"✅ Email extraction completed: {total_emails} emails from {successful_extractions}/{len(urls)} URLs")
        
        return email_results
    
    def extract_contact_info(self, content: str) -> Dict[str, List[str]]:
        """
        Extract various contact information from content
        """
        contact_info = {
            'emails': [],
            'phone_numbers': [],
            'addresses': [],
            'social_media': []
        }
        
        # Extract emails
        contact_info['emails'] = self.extract_from_content(content)
        
        # Extract phone numbers
        phone_patterns = [
            r'\+?1?[-.\s]?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}',  # US/Canada
            r'\+?[0-9]{1,3}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,9}',  # International
        ]
        
        for pattern in phone_patterns:
            matches = re.findall(pattern, content)
            contact_info['phone_numbers'].extend(matches)
        
        # Extract social media handles
        social_patterns = {
            'telegram': r'(?:@|telegram\.me/|t\.me/)([a-zA-Z0-9_]{5,32})',
            'twitter': r'(?:@|twitter\.com/)([a-zA-Z0-9_]{1,15})',
            'facebook': r'facebook\.com/([a-zA-Z0-9.]{5,50})',
        }
        
        for platform, pattern in social_patterns.items():
            matches = re.findall(pattern, content, re.IGNORECASE)
            for match in matches:
                contact_info['social_media'].append(f"{platform}: {match}")
        
        # Clean up duplicates
        for key in contact_info:
            contact_info[key] = list(set(contact_info[key]))
        
        return contact_info
    
    def get_extraction_stats(self) -> Dict[str, Any]:
        """
        Get statistics about email extraction patterns
        """
        return {
            'patterns_used': len(self.email_patterns),
            'obfuscation_patterns': len(self.obfuscation_patterns),
            'disposable_domains_known': len(self.disposable_domains),
            'suspicious_indicators': len(self.suspicious_indicators)
        }
"""
Email address extraction from web content
"""

import re
import asyncio
import aiohttp
from typing import List
import logging

logger = logging.getLogger(__name__)

class EmailExtractor:
    """Extract email addresses from web content"""
    
    def __init__(self):
        self.session = None
        self.email_pattern = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
    
    async def get_session(self):
        """Get aiohttp session"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=30)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session
    
    async def extract(self, url: str) -> List[str]:
        """Extract email addresses from URL"""
        emails = []
        
        try:
            session = await self.get_session()
            
            async with session.get(url) as response:
                if response.status == 200:
                    content = await response.text()
                    
                    # Find all email addresses
                    found_emails = self.email_pattern.findall(content)
                    
                    # Remove duplicates and filter out common false positives
                    emails = list(set(found_emails))
                    emails = [email for email in emails if not email.endswith('.png') and not email.endswith('.jpg')]
                    
        except Exception as e:
            logger.error(f"Email extraction failed for {url}: {e}")
        
        return emails
    
    async def close(self):
        """Close session"""
        if self.session and not self.session.closed:
            await self.session.close()
