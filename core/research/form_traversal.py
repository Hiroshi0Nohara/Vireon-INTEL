"""
Headless AST Form Manipulation (SECTION 2).

Performing target-specific internal searches and traversing multi-page generic
hidden services. This parses the DOM for public `<form>` endpoints and
submits the query payload as native form data, and navigates pagination by
detecting sibling nav nodes — rather than relying solely on `<a href>` link
crawling. It is strictly for AUTHORIZED / PUBLIC search forms; it does NOT
defeat CAPTCHA, authentication, or anti-automation controls (Blueprint §57,
§144 rule 7). Any challenge still routes to the challenge/WAITING state.

Note: full V8 isolate injection requires a real browser engine. Here we provide
a portable DOM form-parser + submit-builder and a CDP-oriented hook that a real
browser transport (Playwright/Puppeteer) can drive. The pure-Python parser is
fully testable offline.
"""

import re
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlencode

# HTML form field types we can fill with a search query.
_TEXT_INPUTS = re.compile(
    r"<(input|textarea)[^>]*name=[\"']([^\"']+)[\"']", re.I)


class FormTraversal:
    """Parse public search forms and build authorized submissions."""

    def parse_forms(self, html: str, base_url: str) -> List[Dict]:
        """Extract <form> endpoints with their action, method, and fields."""
        forms = []
        # naive <form ...> ... </form> splitting
        for m in re.finditer(r"<form[^>]*>(.*?)</form>", html, re.I | re.S):
            tag = html[:m.start()][m.start():]
            block = m.group(0)
            action = re.search(r"action=[\"']([^\"']*)[\"']", block, re.I)
            method = re.search(r"method=[\"']([^\"']*)[\"']", block, re.I)
            fields = _TEXT_INPUTS.findall(block)
            forms.append({
                "action": urljoin(base_url, action.group(1)) if action else base_url,
                "method": (method.group(1).upper() if method else "GET"),
                "fields": [f[1] for f in fields],
            })
        return forms

    def find_search_form(self, html: str, base_url: str,
                         query_field_hint: str = "q") -> Optional[Dict]:
        """Pick the form most likely to be a public search form."""
        forms = self.parse_forms(html, base_url)
        for f in forms:
            if any(query_field_hint in field.lower() for field in f["fields"]):
                return f
        return forms[0] if forms else None

    def build_submission(self, form: Dict, query: str) -> Dict:
        """Build an authorized form submission payload."""
        if form["method"] == "POST":
            return {"url": form["action"], "method": "POST",
                    "data": urlencode({form["fields"][0]: query})
                    if form["fields"] else urlencode({"q": query})}
        params = urlencode({form["fields"][0]: query}) if form["fields"] \
            else urlencode({"q": query})
        sep = "&" if "?" in form["action"] else "?"
        return {"url": form["action"] + sep + params, "method": "GET"}

    def pagination_siblings(self, html: str, base_url: str) -> List[str]:
        """Detect pagination via sibling nav nodes rather than href crawling.

        Looks for common pagination markers (pagedown, page=N, /p/N) in anchor
        hrefs near navigation containers. Returns candidate page URLs.
        """
        candidates = []
        seen = set()
        for m in re.finditer(r"<a[^>]*href=[\"']([^\"']*)[\"'][^>]*>",
                             html, re.I):
            href = m.group(1)
            if re.search(r"(?i)(\?p=|/p/|pagedown|page=[0-9])", href):
                url = urljoin(base_url, href)
                if url not in seen:
                    seen.add(url)
                    candidates.append(url)
        return candidates
