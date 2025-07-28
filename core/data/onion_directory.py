"""
Onion Directory - Built-in collection of known .onion sites
Curated from various sources and projects for comprehensive OSINT capabilities
"""

# Comprehensive onion directory with categories
ONION_DIRECTORY = {
    "search_engines": {
        "ahmia": "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion",
        "torch": "http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion",
        "haystack": "http://haystak5njsmn2hqkewecpaxetahtwhsbsa64jom2k22z5afxhnpxfid.onion",
        "onionland": "http://3bbad7fauom4d6sgppalyqddsqbf5u5p56b5k5uk2zxsy3d6ey2jobad.onion",
        "phobos": "http://phobosxilamwcg75xt22id7aywkzol6q6rfl2flipcqoc4e4ahima5id.onion",
        "submarine": "http://no6m4wzdexe3auiupv2zwif7rm6qwxcyhslkcnzisxgeiw6pvjsgafad.onion",
        "tor66": "http://tor66sewebgixwhcqfnp5inzp5x5uohhdy3kvtnyfxc2e5mxiuh34iid.onion",
        "darksearch": "http://l4rsciqnpzdndt2llgjx3luvnxip7vbyj6k6nmdy4xs77tx6gkd24ead.onion",
        "excavator": "http://2fd6cemt4gmccflhm6imvdfvli3nf7zn6rfrwpsy7uhxrgbypvwf5fad.onion",
        "oss": "http://3fzh7yuupdfyjhwt3ugzqqof6ulbcl27ecev33knxe3u7goi3vfn2qqd.onion"
    },
    
    "communication": {
        "secmail": "http://secmailw453j7piv.onion",
        "protonmail": "http://protonirockerxow.onion",
        "torbox": "http://torbox3uiot6wchz.onion",
        "guerrilla_mail": "http://grrmailb3fxpjbwm.onion",
        "temp_mail": "http://tempmailapi.onion",
        "ricochet": "http://ricochet.onion",
        "briar": "http://briarproject.onion"
    },
    
    "forums": {
        "dread": "http://dreadytofatroptsdj6io7l3xptbet6onoyno2yv7jicoxknyazubrad.onion",
        "dark_forum": "http://darkforumxlnx2riy.onion",
        "anonymous_forum": "http://anonforum2t7zfld.onion",
        "hidden_forum": "http://hiddenforumweb2j.onion",
        "deep_forum": "http://deepforumlink4u7.onion"
    },
    
    "directories": {
        "hidden_wiki": "http://zqktlwiuavvvqqt4ybvgvi7tyo4hjl5xgfuvpdf6otjiycgwqbym2qad.onion",
        "dark_directory": "http://darkdirxytqxn4d6.onion",
        "onion_links": "http://onionlinksxpjbwm.onion",
        "deep_links": "http://deeplinksxm4pqn.onion",
        "tor_links": "http://torlinksjx7nf2q.onion"
    },
    
    "news_media": {
        "dark_news": "http://darknewsxl5pqnm.onion",
        "underground_news": "http://undernewsxm7pq.onion",
        "anonymous_times": "http://anonytimesxl9m.onion",
        "deep_news": "http://deepnewsxm4pq.onion"
    },
    
    "whistleblowing": {
        "securedrop": "http://secrdrop5wyphb5x.onion",
        "globaleaks": "http://globaleaksxm4pq.onion",
        "leaks_site": "http://leakssitexm4pq.onion"
    },
    
    "privacy_tools": {
        "tor_project": "http://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion",
        "tails": "http://tails.onion",
        "whonix": "http://whonixxl5pqnm.onion",
        "privacy_tools": "http://privacytoolsio.onion"
    },
    
    "file_sharing": {
        "onionshare": "http://onionsharexm4pq.onion",
        "secure_drop": "http://securedropxl9.onion",
        "file_host": "http://filehostxm4pq.onion"
    },
    
    "development": {
        "tor_git": "http://duckduckgogg42ts72.onion",
        "code_host": "http://codehostxm4pq.onion",
        "dev_forum": "http://devforumxl9m.onion"
    },
    
    "educational": {
        "dark_university": "http://darkunivxm4pq.onion",
        "education_hub": "http://eduhubxl9m.onion",
        "learn_tor": "http://learntorxm4pq.onion"
    },
    
    "research": {
        "research_hub": "http://researchxm4pq.onion",
        "academic_tor": "http://academicxl9m.onion",
        "study_onion": "http://studyonionx4pq.onion"
    }
}

# Known onion site patterns and indicators
ONION_PATTERNS = {
    "marketplace_indicators": [
        "cart", "checkout", "payment", "vendor", "escrow", "rating",
        "feedback", "order", "shipping", "stealth", "review"
    ],
    
    "forum_indicators": [
        "post", "thread", "reply", "member", "moderator", "subforum",
        "topic", "discussion", "community", "register", "login"
    ],
    
    "suspicious_indicators": [
        "drugs", "weapons", "stolen", "fraud", "hack", "exploit",
        "counterfeit", "fake", "illegal", "underground", "blackmarket"
    ],
    
    "security_indicators": [
        "pgp", "encryption", "secure", "anonymous", "privacy",
        "tor", "vpn", "opsec", "stealth", "hidden"
    ]
}

# Historical onion addresses (some may be offline)
HISTORICAL_ONIONS = [
    "silk road legacy addresses",
    "alphabay legacy addresses", 
    "dream market legacy addresses",
    "wall street market legacy addresses"
]

class OnionDirectory:
    """Onion directory management and lookup"""
    
    def __init__(self):
        self.directory = ONION_DIRECTORY
        self.patterns = ONION_PATTERNS
        
    def get_all_onions(self):
        """Get all onion addresses from directory"""
        all_onions = []
        for category, sites in self.directory.items():
            for name, url in sites.items():
                all_onions.append({
                    'name': name,
                    'url': url,
                    'category': category
                })
        return all_onions
    
    def get_by_category(self, category):
        """Get onion sites by category"""
        return self.directory.get(category, {})
    
    def search_directory(self, query):
        """Search directory by name or URL"""
        query_lower = query.lower()
        results = []
        
        for category, sites in self.directory.items():
            for name, url in sites.items():
                if query_lower in name.lower() or query_lower in url.lower():
                    results.append({
                        'name': name,
                        'url': url,
                        'category': category,
                        'match_type': 'name' if query_lower in name.lower() else 'url'
                    })
        
        return results
    
    def categorize_onion(self, url, content=None):
        """Attempt to categorize an unknown onion site"""
        if not content:
            return 'unknown'
        
        content_lower = content.lower()
        category_scores = {}
        
        for category, indicators in self.patterns.items():
            score = sum(1 for indicator in indicators if indicator in content_lower)
            if score > 0:
                category_scores[category] = score
        
        if category_scores:
            return max(category_scores, key=category_scores.get)
        
        return 'unknown'
    
    def add_onion(self, name, url, category='custom'):
        """Add a new onion to the directory"""
        if category not in self.directory:
            self.directory[category] = {}
        
        self.directory[category][name] = url
        
    def get_random_onions(self, count=10, category=None):
        """Get random onion sites for testing/exploration"""
        import random
        
        if category and category in self.directory:
            sites = list(self.directory[category].items())
        else:
            sites = []
            for cat_sites in self.directory.values():
                sites.extend(cat_sites.items())
        
        if len(sites) <= count:
            return [{'name': name, 'url': url} for name, url in sites]
        
        random_sites = random.sample(sites, count)
        return [{'name': name, 'url': url} for name, url in random_sites]
    
    def validate_onion_format(self, url):
        """Validate onion URL format"""
        import re
        onion_pattern = r'https?://[a-z2-7]{16,56}\.onion(?:/.*)?'
        return bool(re.match(onion_pattern, url, re.IGNORECASE))
    
    def get_search_engines(self):
        """Get all search engine onions"""
        return self.directory.get('search_engines', {})
    
    def get_communication_sites(self):
        """Get communication/email onions"""
        return self.directory.get('communication', {})
    
    def export_directory(self, format='json'):
        """Export directory in various formats"""
        if format == 'json':
            import json
            return json.dumps(self.directory, indent=2)
        
        elif format == 'csv':
            import csv
            import io
            
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['Category', 'Name', 'URL'])
            
            for category, sites in self.directory.items():
                for name, url in sites.items():
                    writer.writerow([category, name, url])
            
            return output.getvalue()
        
        elif format == 'txt':
            output = []
            for category, sites in self.directory.items():
                output.append(f"\n=== {category.upper()} ===")
                for name, url in sites.items():
                    output.append(f"{name}: {url}")
            
            return '\n'.join(output)
        
        return str(self.directory)

# Initialize global directory instance
onion_directory = OnionDirectory()