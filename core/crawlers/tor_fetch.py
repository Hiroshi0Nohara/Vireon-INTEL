"""The one way Vireon reads a page: Tor-only, onion-only, bounded.

Modelled on Robin's scrape.py, with the same invariants:

* Every request goes through a SOCKS5 proxy to Tor (rdns, so DNS also stays
  inside Tor). Environment proxy variables are ignored (trust_env=False), so
  HTTP_PROXY or ALL_PROXY cannot route a request around Tor.
* Onion-only, checked on the first URL and on every redirect hop. A redirect to
  a clearnet host is refused before any request to that host is made.
* Redirects are followed by hand, at most MAX_REDIRECTS, so no body is read
  from a redirect response.
* A body is read in chunks up to MAX_BODY_BYTES. An endless response costs
  about the cap, not the whole stream.
* Status is classified: ok, blocked (403/429/503), refused (policy),
  not_html, or error. A blocked page is never returned as content.

The browser crawler uses this for its static path, and its Playwright path
applies the same host check to the requests its route handler sees (see
subresource_allowed). Redirects inside the browser are not verified: the
per-hop guarantee above applies to fetch_over_tor only.
"""

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional
from urllib.parse import urljoin

from yarl import URL

TOR_SOCKS = "socks5://127.0.0.1:9050"
MAX_REDIRECTS = 5
MAX_BODY_BYTES = 1_000_000
BODY_CHUNK_BYTES = 8192
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})
BLOCKED_CODES = frozenset({403, 429, 503})
ALLOWED_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
ICON_TYPES = ("image/x-icon", "image/vnd.microsoft.icon", "image/png", "image/gif",
              "image/jpeg", "image/svg+xml")
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36")

STATUS_OK = "ok"
STATUS_REFUSED = "refused"
STATUS_BLOCKED = "blocked"
STATUS_NOT_HTML = "not_html"
STATUS_ERROR = "error"


@dataclass
class FetchResult:
    url: str
    status: str
    final_url: str = ""
    http_status: Optional[int] = None
    content_type: str = ""
    body: str = ""
    content: bytes = b""  # filled by fetch_bytes_over_tor only
    charset: str = ""
    error: str = ""
    hops: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK


_AUTHORITY_RE = re.compile(r"^https?://([^/?#]*)", re.IGNORECASE)


def url_policy_problem(url: str) -> Optional[str]:
    """Why `url` must not be requested, or None if it is allowed."""
    match = _AUTHORITY_RE.match(url or "")
    if not match:
        return "only http and https URLs are allowed"
    authority = match.group(1)
    # Checked on the raw text: parsers disagree on where such a host ends.
    if "@" in authority:
        return "userinfo in the host part"
    if "\\" in authority:
        return "backslash in the host part"
    if any(c.isspace() or not c.isprintable() for c in authority):
        return "whitespace or control character in the host part"
    try:
        host = URL(url).raw_host  # the parser aiohttp itself uses
    except ValueError:
        return "unparseable URL"
    if not (host or "").lower().endswith(".onion"):
        return "not an onion host"
    return None


def subresource_allowed(url: str) -> bool:
    """For the browser: may a page load this URL? Only onion http(s) resources."""
    return url_policy_problem(url) is None


def default_session_factory(proxy: str = TOR_SOCKS, timeout_s: float = 45.0):
    """An aiohttp session that reaches the network only through Tor."""
    import aiohttp
    from aiohttp_socks import ProxyConnector
    return aiohttp.ClientSession(
        connector=ProxyConnector.from_url(proxy, rdns=True),
        timeout=aiohttp.ClientTimeout(total=timeout_s, connect=30),
        trust_env=False,
        headers={"User-Agent": USER_AGENT},
    )


async def _read_capped(resp, max_bytes: int = MAX_BODY_BYTES) -> bytes:
    out, total = [], 0
    async for chunk in resp.content.iter_chunked(BODY_CHUNK_BYTES):
        room = max_bytes - total
        if len(chunk) >= room:
            out.append(chunk[:room])
            break
        out.append(chunk)
        total += len(chunk)
    return b"".join(out)


async def fetch_over_tor(url: str, session_factory: Optional[Callable] = None,
                         max_body_bytes: int = MAX_BODY_BYTES) -> FetchResult:
    """Fetch one onion page as text under the policy above. Never raises."""
    res = await _fetch(url, ALLOWED_TYPES, session_factory, max_body_bytes)
    if res.status == STATUS_OK:
        try:
            res.body = res.content.decode(res.charset or "utf-8", errors="replace")
        except LookupError:
            res.body = res.content.decode("utf-8", errors="replace")
        res.content = b""
    return res


async def fetch_bytes_over_tor(url: str, allowed_types=ICON_TYPES,
                               session_factory: Optional[Callable] = None,
                               max_body_bytes: int = MAX_BODY_BYTES) -> FetchResult:
    """Like fetch_over_tor, for binary files: same checks, result in `content`."""
    return await _fetch(url, allowed_types, session_factory, max_body_bytes)


async def _fetch(url: str, allowed_types, session_factory: Optional[Callable],
                 max_body_bytes: int) -> FetchResult:
    problem = url_policy_problem(url)
    if problem:
        return FetchResult(url=url, status=STATUS_REFUSED, error=f"policy: {problem}")

    factory = session_factory or default_session_factory
    current, hops = url, [url]
    try:
        async with factory() as session:
            for _ in range(MAX_REDIRECTS + 1):
                async with session.get(current, allow_redirects=False) as resp:
                    code = resp.status
                    if code in REDIRECT_CODES:
                        location = resp.headers.get("Location", "")
                        if not location:
                            return FetchResult(url=url, status=STATUS_ERROR, http_status=code,
                                               error="redirect without Location", hops=hops)
                        nxt = urljoin(current, location)
                        problem = url_policy_problem(nxt)
                        if problem:
                            # Refused before any request to the redirect target.
                            return FetchResult(url=url, status=STATUS_REFUSED, http_status=code,
                                               error=f"redirect refused: {problem}", hops=hops)
                        current = nxt
                        hops.append(nxt)
                        continue
                    if code in BLOCKED_CODES:
                        return FetchResult(url=url, status=STATUS_BLOCKED, http_status=code,
                                           final_url=current, hops=hops,
                                           error=f"target refused the request ({code})")
                    ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                    if ctype and ctype not in allowed_types:
                        return FetchResult(url=url, status=STATUS_NOT_HTML, http_status=code,
                                           content_type=ctype, final_url=current, hops=hops,
                                           error=f"content type not readable: {ctype}")
                    raw = await _read_capped(resp, max_body_bytes)
                    return FetchResult(url=url, status=STATUS_OK, http_status=code,
                                       content_type=ctype, final_url=current, content=raw,
                                       charset=resp.charset or "", hops=hops)
            return FetchResult(url=url, status=STATUS_REFUSED, final_url=current,
                               error=f"more than {MAX_REDIRECTS} redirects", hops=hops)
    except Exception as exc:  # network, proxy, timeout: a failure, never 'no result'
        return FetchResult(url=url, status=STATUS_ERROR, final_url=current,
                           error=f"{type(exc).__name__}: {exc}", hops=hops)
