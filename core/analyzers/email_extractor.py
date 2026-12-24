"""
Email extraction from web pages
Advanced email address detection and validation
"""

import re
import asyncio
from typing import List, Set, Dict, Any, Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup

class EmailExtractor:
    """
    Email address extraction from web content
    Features:
    - Multiple regex patterns for different email formats
    - Domain validation
    - Context extraction around found emails
    - Duplicate removal
    """
    
    def __init__(self, tor_manager=None):
        self.tor_manager = tor_manager
        self.last_error = None  # why the last extract() returned nothing
        
        # Email regex patterns (multiple for comprehensive matching)
        self.email_patterns = [
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            r'\b[A-Za-z0-9._%+-]+\[at\][A-Za-z0-9.-]+\[dot\][A-Z|a-z]{2,}\b',
            r'\b[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}\b',
            r'\b[A-Za-z0-9._%+-]+\s*\[at\]\s*[A-Za-z0-9.-]+\s*\[dot\]\s*[A-Z|a-z]{2,}\b'
        ]
        
        # Compiled patterns for performance
        self.compiled_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in self.email_patterns]
        
        # Common obfuscation replacements
        self.obfuscation_map = {
            '[at]': '@',
            '(at)': '@',
            ' at ': '@',
            '[dot]': '.',
            '(dot)': '.',
            ' dot ': '.',
            '[dash]': '-',
            '(dash)': '-'
        }
    
    async def extract(self, url: str) -> List[str]:
        """Extract email addresses from an onion URL, over Tor only."""
        self.last_error = None
        if not (self.tor_manager and self.tor_manager.is_connected()):
            return self._nothing(url, "no connected Tor manager; page was not requested")
        try:
            from core.crawlers.tor_fetch import fetch_over_tor, STATUS_OK
            res = await fetch_over_tor(url)
            if res.status != STATUS_OK:
                return self._nothing(url, f"{res.status}: {res.error}")
            if res.http_status != 200:
                return self._nothing(url, f"HTTP {res.http_status}")
            return self.extract_from_content(res.body)
        except Exception as e:
            return self._nothing(url, str(e))

    def _nothing(self, url: str, reason: str) -> List[str]:
        self.last_error = reason
        print(f"Email extraction skipped or failed for {url}: {reason}")
        return []
    
    def extract_from_content(self, content: str) -> List[str]:
        """Extract emails from HTML content"""
        # Parse HTML to get text content
        soup = BeautifulSoup(content, 'html.parser')
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Get text content
        text = soup.get_text()
        
        # Also search in HTML attributes
        html_text = str(soup)
        
        # Combine both sources
        full_text = text + "\n" + html_text
        
        # Extract emails using all patterns
        found_emails = set()
        
        for pattern in self.compiled_patterns:
            matches = pattern.findall(full_text)
            found_emails.update(matches)
        
        # Deobfuscate emails
        deobfuscated_emails = set()
        for email in found_emails:
            deobfuscated = self.deobfuscate_email(email)
            if self.is_valid_email(deobfuscated):
                deobfuscated_emails.add(deobfuscated)
        
        return sorted(list(deobfuscated_emails))
    
    def deobfuscate_email(self, email: str) -> str:
        """Remove common email obfuscation"""
        deobfuscated = email.lower()
        
        for obfuscation, replacement in self.obfuscation_map.items():
            deobfuscated = deobfuscated.replace(obfuscation, replacement)
        
        # Remove extra spaces
        deobfuscated = re.sub(r'\s+', '', deobfuscated)
        
        return deobfuscated
    
    def is_valid_email(self, email: str) -> bool:
        """Basic email validation"""
        if not email or '@' not in email:
            return False
        
        # Basic format check
        if not re.match(r'^[^@]+@[^@]+\.[^@]+$', email):
            return False
        
        # Check for suspicious patterns
        suspicious_patterns = [
            r'\.{2,}',  # Multiple dots
            r'@{2,}',   # Multiple @
            r'^\.|\.$',  # Starts or ends with dot
            r'@\.',     # @ followed by dot
            r'\.@'      # Dot followed by @
        ]
        
        for pattern in suspicious_patterns:
            if re.search(pattern, email):
                return False
        
        return True
    
    def get_email_context(self, content: str, email: str, context_length: int = 100) -> str:
        """Get context around found email"""
        try:
            # Find email position in content
            email_pos = content.lower().find(email.lower())
            if email_pos == -1:
                return ""
            
            # Extract context
            start = max(0, email_pos - context_length)
            end = min(len(content), email_pos + len(email) + context_length)
            
            context = content[start:end].strip()
            
            # Clean up context
            context = re.sub(r'\s+', ' ', context)
            
            return context
        except:
            return ""
    
    def extract_with_context(self, content: str) -> List[Dict[str, Any]]:
        """Extract emails with their surrounding context"""
        emails = self.extract_from_content(content)
        
        results = []
        for email in emails:
            context = self.get_email_context(content, email)
            domain = email.split('@')[-1] if '@' in email else ''
            
            results.append({
                'email': email,
                'domain': domain,
                'context': context,
                'extraction_method': 'regex_pattern'
            })
        
        return results
    
    def analyze_email_domains(self, emails: List[str]) -> Dict[str, Any]:
        """Analyze domains from extracted emails"""
        if not emails:
            return {}
        
        domains = [email.split('@')[-1] for email in emails if '@' in email]
        domain_counts = {}
        
        for domain in domains:
            domain_counts[domain] = domain_counts.get(domain, 0) + 1
        
        # Sort by frequency
        sorted_domains = sorted(domain_counts.items(), key=lambda x: x[1], reverse=True)
        
        return {
            'total_emails': len(emails),
            'unique_domains': len(domain_counts),
            'domain_distribution': dict(sorted_domains),
            'top_domain': sorted_domains[0] if sorted_domains else None
        }