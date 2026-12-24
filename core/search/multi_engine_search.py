"""
Multi-Engine Search - Enhanced with all features from 23 darkweb scraper projects
Combines Robin's search capabilities with OnionSearch engines and more
"""

import asyncio
import aiohttp
import requests
import random
import re
import time
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, unquote, parse_qs, urlparse
import warnings
warnings.filterwarnings("ignore")


# ---------------------------------------------------------------------------
# Cross-verified against the OnionSearch project (megadose/OnionSearch).
# Each engine uses the exact selector / URL-param extraction that OnionSearch
# proved working. Our earlier single generic <a href> scan missed results for
# engines that wrap links in redirect_url / url / l / u params.
# ---------------------------------------------------------------------------

def _clear(text):
    """Normalize whitespace (matches OnionSearch 'clear')."""
    return ' '.join((text or '').split())


def _get_parameter(url, parameter_name):
    """Extract a query parameter from a URL (matches OnionSearch)."""
    try:
        return parse_qs(urlparse(url).query).get(parameter_name, [None])[0]
    except Exception:
        return None


# Per-engine: (css_selector, link_fn) where link_fn is applied to each matched
# element to derive the final URL. link_fn receives the element.
_ENGINE_SELECTORS = {
    "ahmia": ("li.result h4", "redirect_url"),
    "darksearchenginer": (".table-responsive a", "href"),
    "deeplink": ("tr", "cell"),
    "evosearch": ("#results .title a", "url"),
    "haystack": (".result b a", "url"),
    "multivac": ("dl dt a", "href"),
    "notevil": ("p a", "notevil"),
    "onionland": (".result-block .title a", "onionland"),
    "onionsearchengine": ("table a b", "u"),
    "onionsearchserver": (".osscmnrdr.ossfieldrdr1 a", "href"),
    "phobos": (".serp .titles", "href"),
    "tor66": ("hr", "tor66"),
    "tordex": (".container h5 a", "href"),
    "torgle": ("ul#page a", "torgle"),
    "torgle1": ("#results a.title", "href"),
    "tormax": ("section#search-results article", "tormax"),
}


def _onionland_link(a):
    if a.get('href', '').startswith('/ads/'):
        return None
    p = _get_parameter(a.get('href', ''), 'l')
    if p:
        try:
            return unquote(unquote(p))
        except Exception:
            return p
    return None


def _notevil_link(a):
    href = a.get('href', '')
    try:
        return unquote(href).split('./r2d.php?url=')[1].split('&')[0]
    except Exception:
        return None

# Enhanced user agents from Robin and other projects
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:137.0) Gecko/20100101 Firefox/137.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.7; rv:137.0) Gecko/20100101 Firefox/137.0",
    "Mozilla/5.0 (X11; Linux i686; rv:137.0) Gecko/20100101 Firefox/137.0",
    "Mozilla/5.0 (Windows NT 10.0; rv:78.0) Gecko/20100101 Firefox/78.0",  # Tor Browser
    "Mozilla/5.0 (Android 10; Mobile; rv:91.0) Gecko/91.0 Firefox/91.0",  # Tor Browser Android
]

# Combined search engines from Robin, OnionSearch, and other projects
SEARCH_ENGINES = {
    # From Robin
    "ahmia": "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion/search/?q={query}",
    "onionland": "http://3bbad7fauom4d6sgppalyqddsqbf5u5p56b5k5uk2zxsy3d6ey2jobad.onion/search?q={query}",
    "darkhunt": "http://darkhuntyla64h75a3re5e2l3367lqn7ltmdzpgmr6b4nbz3q2iaxrid.onion/search?q={query}",
    "torgle": "http://iy3544gmoeclh5de6gez2256v6pjh4omhpqdh2wpeeppjtvqmjhkfwad.onion/torgle/?query={query}",
    "amnesia": "http://amnesia7u5odx5xbwtpnqk3edybgud5bmiagu75bnqx2crntw5kry7ad.onion/search?query={query}",
    "kaizer": "http://kaizerwfvp5gxu6cppibp7jhcqptavq3iqef66wbxenh6a2fklibdvid.onion/search?q={query}",
    "anima": "http://anima4ffe27xmakwnseih3ic2y7y3l6e7fucwk4oerdn4odf7k74tbid.onion/search?q={query}",
    "tornado": "http://tornadoxn3viscgz647shlysdy7ea5zqzwda7hierekeuokh5eh5b3qd.onion/search?q={query}",
    "tornet": "http://tornetupfu7gcgidt33ftnungxzyfq2pygui5qdoyss34xbgx2qruzid.onion/search?q={query}",
    "torland": "http://torlbmqwtudkorme6prgfpmsnile7ug2zm4u3ejpcncxuhpu4k2j4kyd.onion/index.php?a=search&q={query}",
    "findtor": "http://findtorroveq5wdnipkaojfpqulxnkhblymc7aramjzajcvpptd4rjqd.onion/search?q={query}",
    "excavator": "http://2fd6cemt4gmccflhm6imvdfvli3nf7zn6rfrwpsy7uhxrgbypvwf5fad.onion/search?query={query}",
    "onionway": "http://oniwayzz74cv2puhsgx4dpjwieww4wdphsydqvf5q7eyz4mxiuh34iid.onion/search.php?s={query}",
    "tor66": "http://tor66sewebgixwhcqfnp5inzp5x5uohhdy3kvtnyfxc2e5mxiuh34iid.onion/search?q={query}",
    "oss": "http://3fzh7yuupdfyjhwt3ugzqqof6ulbcl27ecev33knxe3u7goi3vfn2qqd.onion/oss/index.php?search={query}",
    
    # From OnionSearch project
    "darksearchio": "http://darksearch.io/api/search?query={query}",
    "phobos": "http://phobosxilamwcg75xt22id7aywkzol6q6rfl2flipcqoc4e4ahima5id.onion/search?query={query}",
    "haystack": "http://haystak5njsmn2hqkewecpaxetahtwhsbsa64jom2k22z5afxhnpxfid.onion/search?q={query}",
    "darksearchenginer": "http://l4rsciqnpzdndt2llgjx3luvnxip7vbyj6k6nmdy4xs77tx6gkd24ead.onion/search?query={query}",
    
    # Additional engines for comprehensive coverage
    "duckduckgo_onion": "http://3g2upl4pq6kufc4m.onion/?q={query}",
    "torch": "http://xmh57jrknzkhv6y3ls3ubitzfqnkrwxhopf5aygthi7d6rplyvk3noyd.onion/cgi-bin/omega/omega?P={query}",
}

# Tor proxy configuration
TOR_PROXIES = {
    "http": "socks5h://127.0.0.1:9050",
    "https": "socks5h://127.0.0.1:9050"
}

class MultiEngineSearch:
    """Enhanced multi-engine search combining all scraper project features"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.proxies.update(TOR_PROXIES)
        # Ignore HTTP(S)_PROXY and ALL_PROXY so they cannot route around Tor.
        self.session.trust_env = False
        
    def get_random_headers(self):
        """Get randomized headers for stealth"""
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
    
    def extract_results_from_html(self, html_content, engine_name):
        """Extract search results using OnionSearch-verified per-engine selectors."""
        soup = BeautifulSoup(html_content, "html.parser")
        results = []

        # DarkSearch.io is a JSON API.
        if engine_name == "darksearchio":
            try:
                import json
                data = json.loads(html_content)
                items = data.get('data', data.get('results', []))
                for item in items:
                    if isinstance(item, dict) and item.get('link'):
                        results.append({
                            'title': _clear(item.get('title', '')),
                            'link': item['link'],
                            'description': _clear(item.get('description', '')),
                            'engine': engine_name})
            except Exception:
                pass
            return results

        selector, kind = _ENGINE_SELECTORS.get(engine_name, (None, 'generic'))
        try:
            if engine_name == "ahmia":
                # Verified: Ahmia wraps results as <li class=result><h4><a href="redirect_url=...">.
                for r in soup.select('li.result h4'):
                    a = r.find('a') if r.name != 'a' else r
                    href = a.get('href', '') if a else ''
                    try:
                        link = href.split('redirect_url=')[1]
                    except Exception:
                        link = _get_parameter(href, 'redirect_url') or href
                    try:
                        link = unquote(link)
                    except Exception:
                        pass
                    results.append({'title': _clear(r.get_text()),
                                    'link': link, 'description': '',
                                    'engine': engine_name})
                return results

            elif engine_name == "tor66":
                # Verified: after first <hr>, results are <b><a>.
                hr = soup.find('hr')
                if hr:
                    for i in hr.find_all_next('b'):
                        a = i.find('a')
                        if a and a.get('href'):
                            results.append({'title': _clear(a.get_text()),
                                            'link': _clear(a['href']),
                                            'description': '', 'engine': engine_name})
                return results

            elif engine_name == "deeplink":
                # Verified: <tr> with 4 <td>, name=td[1], link=td[0] a href.
                for tr in soup.find_all('tr'):
                    cels = tr.find_all('td')
                    if cels and len(cels) == 4:
                        a = cels[0].find('a')
                        if a and a.get('href'):
                            results.append({'title': _clear(cels[1].get_text()),
                                            'link': _clear(a['href']),
                                            'description': '', 'engine': engine_name})
                return results

            elif engine_name == "torgle":
                # Verified: <ul id=page> links; URLs are printed as text.
                for i in soup.find_all('ul', attrs={"id": "page"}):
                    name = ''
                    for j in i.find_all('a'):
                        txt = _clear(j.get_text())
                        if txt.startswith("http"):
                            results.append({'title': name, 'link': txt,
                                            'description': '', 'engine': engine_name})
                        else:
                            name = txt
                return results

            elif engine_name == "tormax":
                # Verified: section#search-results article; name=.title a, link=.url div.
                secs = soup.find_all("section", attrs={"id": "search-results"})
                if secs:
                    for art in secs[0].find_all("article"):
                        t = art.find('a', attrs={"class": "title"})
                        u = art.find('div', attrs={"class": "url"})
                        if t and u:
                            results.append({'title': _clear(t.get_text()),
                                            'link': _clear(u.get_text()),
                                            'description': '', 'engine': engine_name})
                return results

            elif selector:
                # Standard selector-based engines.
                for r in soup.select(selector):
                    a = r if r.name == 'a' else (r.find('a') if r.find('a') else r)
                    href = a.get('href', '') if a else ''
                    title = _clear(r.get_text())
                    link = None
                    if kind == 'url':
                        link = _get_parameter(href, 'url')
                    elif kind == 'u':
                        link = _get_parameter(href, 'u')
                    elif kind == 'redirect_url':
                        try:
                            link = href.split('redirect_url=')[1]
                        except Exception:
                            link = _get_parameter(href, 'redirect_url')
                    elif kind == 'onionland':
                        link = _onionland_link(a)
                    elif kind == 'notevil':
                        link = _notevil_link(a)
                    else:
                        link = href
                    if link:
                        results.append({'title': title, 'link': link,
                                        'description': '', 'engine': engine_name})
                return results

            else:
                # Generic fallback: scan for .onion links.
                for a in soup.find_all('a'):
                    href = a.get('href', '')
                    onion_match = re.search(r'https?://[^/]*\.onion[^\s<>"]*', href)
                    if onion_match:
                        results.append({'title': _clear(a.get_text()) or 'Untitled',
                                        'link': onion_match.group(), 'description': '',
                                        'engine': engine_name})
                return results
        except Exception as e:
            print(f"Error parsing results from {engine_name}: {e}")
            return results
    
    def search_single_engine(self, engine_name, engine_url, query, timeout=30):
        """Search a single engine with error handling"""
        try:
            search_url = engine_url.format(query=quote(query))
            headers = self.get_random_headers()
            
            response = self.session.get(
                search_url, 
                headers=headers, 
                timeout=timeout,
                verify=False
            )
            
            if response.status_code == 200:
                results = self.extract_results_from_html(response.text, engine_name)
                return {
                    'engine': engine_name,
                    'results': results,
                    'status': 'success',
                    'count': len(results)
                }
            else:
                return {
                    'engine': engine_name,
                    'results': [],
                    'status': f'error_{response.status_code}',
                    'count': 0
                }
                
        except Exception as e:
            return {
                'engine': engine_name,
                'results': [],
                'status': f'error: {str(e)}',
                'count': 0
            }
    
    def search_multiple_engines(self, query, engines=None, max_workers=10, delay_between_requests=0.1):
        """Search across multiple engines concurrently with rate limiting"""
        if engines is None:
            engines = list(SEARCH_ENGINES.keys())
        
        all_results = []
        engine_stats = {}
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all search tasks
            future_to_engine = {}
            for engine_name in engines:
                if engine_name in SEARCH_ENGINES:
                    engine_url = SEARCH_ENGINES[engine_name]
                    future = executor.submit(
                        self.search_single_engine, 
                        engine_name, 
                        engine_url, 
                        query
                    )
                    future_to_engine[future] = engine_name
                    
                    # Add delay between requests to avoid overwhelming servers
                    time.sleep(delay_between_requests)
            
            # Collect results as they complete
            for future in as_completed(future_to_engine):
                engine_name = future_to_engine[future]
                try:
                    result = future.result()
                    engine_stats[engine_name] = {
                        'status': result['status'],
                        'count': result['count']
                    }
                    all_results.extend(result['results'])
                except Exception as e:
                    engine_stats[engine_name] = {
                        'status': f'exception: {str(e)}',
                        'count': 0
                    }
        
        # Deduplicate results based on URL
        seen_urls = set()
        unique_results = []
        for result in all_results:
            url = result['link']
            if url not in seen_urls:
                seen_urls.add(url)
                unique_results.append(result)
        
        return {
            'query': query,
            'results': unique_results,
            'total_results': len(unique_results),
            'engine_stats': engine_stats,
            'engines_used': len(engines)
        }
    
    async def async_search_engine(self, session, engine_name, engine_url, query):
        """Async version for better performance"""
        try:
            search_url = engine_url.format(query=quote(query))
            headers = self.get_random_headers()
            
            async with session.get(search_url, headers=headers, timeout=30) as response:
                if response.status == 200:
                    html_content = await response.text()
                    results = self.extract_results_from_html(html_content, engine_name)
                    return {
                        'engine': engine_name,
                        'results': results,
                        'status': 'success',
                        'count': len(results)
                    }
                else:
                    return {
                        'engine': engine_name,
                        'results': [],
                        'status': f'error_{response.status}',
                        'count': 0
                    }
        except Exception as e:
            return {
                'engine': engine_name,
                'results': [],
                'status': f'error: {str(e)}',
                'count': 0
            }
    
    async def async_search_multiple_engines(self, query, engines=None, connector_limit=10):
        """Async version of multi-engine search for better performance"""
        if engines is None:
            engines = list(SEARCH_ENGINES.keys())
        
        # Use Tor proxy with aiohttp
        connector = aiohttp.TCPConnector(limit=connector_limit)
        timeout = aiohttp.ClientTimeout(total=30)
        
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            proxy="socks5://127.0.0.1:9050"
        ) as session:
            tasks = []
            for engine_name in engines:
                if engine_name in SEARCH_ENGINES:
                    engine_url = SEARCH_ENGINES[engine_name]
                    task = self.async_search_engine(session, engine_name, engine_url, query)
                    tasks.append(task)
            
            # Execute all searches concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results
        all_results = []
        engine_stats = {}
        
        for result in results:
            if isinstance(result, dict):
                engine_stats[result['engine']] = {
                    'status': result['status'],
                    'count': result['count']
                }
                all_results.extend(result['results'])
            else:
                # Handle exceptions
                print(f"Search error: {result}")
        
        # Deduplicate results
        seen_urls = set()
        unique_results = []
        for result in all_results:
            url = result['link']
            if url not in seen_urls:
                seen_urls.add(url)
                unique_results.append(result)
        
        return {
            'query': query,
            'results': unique_results,
            'total_results': len(unique_results),
            'engine_stats': engine_stats,
            'engines_used': len(engines)
        }
    
    def search(self, query, engines=None, max_workers=10, use_async=False,
               max_results=None):
        """Main search interface - chooses sync or async based on preference"""
        if use_async:
            return asyncio.run(self.async_search_multiple_engines(query, engines))
        result = self.search_multiple_engines(query, engines, max_workers)
        if max_results and isinstance(result, dict) and isinstance(result.get('results'), list):
            result['results'] = result['results'][:max_results]
            result['total_results'] = len(result['results'])
        return result
    
    def get_available_engines(self):
        """Get list of available search engines"""
        return list(SEARCH_ENGINES.keys())
    
    def test_engine_connectivity(self, engine_name=None):
        """Test connectivity to specific engine or all engines"""
        engines_to_test = [engine_name] if engine_name else list(SEARCH_ENGINES.keys())
        results = {}
        
        for engine in engines_to_test:
            if engine in SEARCH_ENGINES:
                try:
                    test_result = self.search_single_engine(engine, SEARCH_ENGINES[engine], "test")
                    results[engine] = {
                        'status': test_result['status'],
                        'accessible': 'success' in test_result['status']
                    }
                except Exception as e:
                    results[engine] = {
                        'status': f'error: {str(e)}',
                        'accessible': False
                    }
        
        return results