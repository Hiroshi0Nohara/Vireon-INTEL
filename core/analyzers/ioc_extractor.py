"""
Indicators of Compromise (IOC) extraction. Local, deterministic, no network.
"""

import re
from typing import Dict, List
from urllib.parse import urlparse

_EMAIL_DEFANG = [
    (re.compile(r"\s*\[?\s*\(?\s*at\s*\)?\s*\]?\s*", re.IGNORECASE), "@"),
    (re.compile(r"\s*\[?\s*\(?\s*dot\s*\)?\s*\]?\s*", re.IGNORECASE), "."),
]
_URL_DEFANG = [(re.compile(r"\s*hxxp\s*:", re.IGNORECASE), "http:")]


def _clean_email_candidates(text: str) -> str:
    for pat, repl in _EMAIL_DEFANG:
        text = pat.sub(repl, text)
    return text


_PATTERNS: Dict[str, re.Pattern] = {
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "bitcoin": re.compile(r"\b(bc1[a-zA-HJ-NP-Z0-9]{25,39}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"),
    "ethereum": re.compile(r"\b0x[a-fA-F0-9]{40}\b"),
    "monero": re.compile(r"\b4[0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b"),
    "litecoin": re.compile(r"\bL[a-km-zA-HJ-NP-Z1-9]{26,33}\b"),
    "dogecoin": re.compile(r"\bD[a-km-zA-HJ-NP-Z1-9]{26,33}\b"),
    "ipv4": re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
    "ipv6": re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}\b"),
    "phone": re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]){2,3}\d{2,4}"),
    "telegram": re.compile(r"(?<![A-Za-z0-9._%+\-])@[A-Za-z0-9_]{5,32}\b|t\.me/[A-Za-z0-9_]+"),
    "wickr": re.compile(r"\bwickr[:\s]*[A-Za-z0-9_]+", re.IGNORECASE),
    "session": re.compile(r"\bsession\s*/\s*[0-9a-fA-F]{66}\b"),
    "onion": re.compile(r"\b[a-z2-7]{16,56}\.onion(?:\/[\w\-./?=&%#]*)?\b", re.IGNORECASE),
    "url": re.compile(r"https?://[^\s<>\"']+"),
    "md5": re.compile(r"\b[a-fA-F0-9]{32}\b"),
    "sha1": re.compile(r"\b[a-fA-F0-9]{40}\b"),
    "sha256": re.compile(r"\b[a-fA-F0-9]{64}\b"),
    "pgp_fingerprint": re.compile(r"\b[0-9A-Fa-f]{4}(?: [0-9A-Fa-f]{4}){9}\b"),
    "xpub": re.compile(r"\b(xpub|xprv)[1-9A-HJ-NP-Za-km-z]{107,108}\b"),
    "credit_card": re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b"),
}


class IOCExtractor:
    def __init__(self, apply_luhn: bool = True):
        self.apply_luhn = apply_luhn

    def extract(self, text: str) -> Dict[str, List[str]]:
        if not text:
            return self._empty()
        email_text = _clean_email_candidates(text)
        url_text = _URL_DEFANG[0][0].sub(_URL_DEFANG[0][1], text)
        result = {
            "emails": self._dedupe(_PATTERNS["email"].findall(email_text)),
            "bitcoin": self._dedupe(_PATTERNS["bitcoin"].findall(text)),
            "ethereum": self._dedupe(_PATTERNS["ethereum"].findall(text)),
            "monero": self._dedupe(_PATTERNS["monero"].findall(text)),
            "litecoin": self._dedupe(_PATTERNS["litecoin"].findall(text)),
            "dogecoin": self._dedupe(_PATTERNS["dogecoin"].findall(text)),
            "ipv4": self._dedupe(_PATTERNS["ipv4"].findall(text)),
            "ipv6": self._dedupe(_PATTERNS["ipv6"].findall(text)),
            "phone": self._dedupe(_PATTERNS["phone"].findall(text)),
            "telegram": self._dedupe(_PATTERNS["telegram"].findall(text)),
            "wickr": self._dedupe(_PATTERNS["wickr"].findall(text)),
            "session": self._dedupe(_PATTERNS["session"].findall(text)),
            "onion": self._dedupe(self._norm_onions(_PATTERNS["onion"].findall(text))),
            "url": self._dedupe(self._filter_urls(_PATTERNS["url"].findall(url_text))),
            "pgp_fingerprint": self._dedupe(_PATTERNS["pgp_fingerprint"].findall(text)),
            "xpub": self._dedupe(_PATTERNS["xpub"].findall(text)),
            "hashes": {
                "md5": self._dedupe(_PATTERNS["md5"].findall(text)),
                "sha1": self._dedupe(_PATTERNS["sha1"].findall(text)),
                "sha256": self._dedupe(_PATTERNS["sha256"].findall(text)),
            },
        }
        result["credit_card"] = (self._valid_cc(_PATTERNS["credit_card"].findall(text))
                                 if self.apply_luhn else self._dedupe(_PATTERNS["credit_card"].findall(text)))
        sha1set = {s.lower() for s in result["hashes"]["sha1"]}
        result["hashes"]["md5"] = [h for h in result["hashes"]["md5"] if h.lower() not in sha1set]
        return result

    def counts(self, iocs):
        out = {}
        for k, v in iocs.items():
            if isinstance(v, dict):
                for ht, hl in v.items():
                    out[f"hash_{ht}"] = len(hl)
            else:
                out[k] = len(v)
        return out

    @staticmethod
    def _dedupe(items):
        seen = []
        for i in items:
            n = i.strip()
            if n and n not in seen:
                seen.append(n)
        return seen

    @staticmethod
    def _norm_onions(items):
        out = []
        for item in items:
            item = item.strip().lower()
            if item.startswith("http"):
                p = urlparse(item)
                host = p.hostname or ""
                if not host.endswith(".onion"):
                    continue
                port = f":{p.port}" if p.port else ""
                out.append(f"http://{host}{port}{p.path or '/'}")
            else:
                out.append(f"http://{item}")
        return out

    @staticmethod
    def _filter_urls(items):
        out = []
        for item in items:
            item = item.rstrip(".,;:)]}>'\"")
            host = urlparse(item).hostname or ""
            if host.endswith(".onion"):
                continue
            out.append(item)
        return out

    @staticmethod
    def _valid_cc(cards):
        valid = []
        for card in cards:
            digits = [int(c) for c in card if c.isdigit()]
            if len(digits) < 13 or len(digits) > 19:
                continue
            check = 0
            for i, d in enumerate(reversed(digits)):
                if i % 2 == 1:
                    d *= 2
                    if d > 9:
                        d -= 9
                check += d
            if check % 10 == 0:
                valid.append(card)
        return valid

    @staticmethod
    def _empty():
        return {
            "emails": [], "bitcoin": [], "ethereum": [], "monero": [], "litecoin": [],
            "dogecoin": [], "ipv4": [], "ipv6": [], "phone": [], "telegram": [],
            "wickr": [], "session": [], "onion": [], "url": [], "pgp_fingerprint": [],
            "xpub": [], "credit_card": [], "hashes": {"md5": [], "sha1": [], "sha256": []},
        }
