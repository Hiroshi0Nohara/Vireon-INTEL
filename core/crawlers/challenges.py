"""
Anti-bot challenge detection + graceful wait handling.

Real dark-web forums (Dread etc.) gate scraping behind CAPTCHAs and arbitrary
waits (often 1-3 minutes). This module detects common challenge signatures in a
page and tells the caller whether to (a) wait for a JS-issued redirect, (b) wait
for a timer/captcha to pass, or (c) treat it as a soft-404. It does NOT attempt
to solve CAPTCHAs (that would be bypassing anti-abuse controls); it detects and
paces so the scraper can retry after the documented wait.

Challenge signatures are matched heuristically; a page is a challenge if enough
of these signals appear together.
"""

import logging
import re
from typing import Dict, List

logger = logging.getLogger(__name__)

# Signals commonly present on anti-bot / challenge pages.
_TITLE_SIGNALS = ["captcha", "attention required", "checking your browser",
                  "verifying you are human", "ddos-guard", "just a moment",
                  "access denied", "sorry, you have been blocked",
                  "enable javascript", "are you a human?"]
_META_SIGNALS = ["captcha", "challenge", "http-equiv=\"refresh\"",
                 "cf-challenge", "ddos", "cloudflare"]
_TEXT_SIGNALS = ["captcha", "please wait", "seconds", "redirecting",
                 "checking your browser", "prove you are human",
                 "enable javascript", "click to continue"]
_JS_HOOKS = ["cf-chl", "challenge-platform", "ddos-guard", "_cf_chl",
             "turnstile", "hcaptcha", "recaptcha"]


def detect_challenge(html: str, title: str = "", url: str = "") -> Dict:
    """
    Inspect a page for anti-bot challenge signals.

    Returns {challenged: bool, kind: str|None, requires_wait: bool,
             wait_hint_s: float|None, signals: [...]}.
    """
    lowered = (html or "").lower()
    title_l = (title or "").lower()
    signals: List[str] = []
    wait_hint: float = None

    if any(s in title_l for s in _TITLE_SIGNALS):
        signals.append("title")
    if any(s in lowered for s in _META_SIGNALS):
        signals.append("meta")
    if any(s in lowered for s in _TEXT_SIGNALS):
        signals.append("text")
    if any(h in lowered for h in _JS_HOOKS):
        signals.append("js_hook")

    # Try to read an explicit wait/timer from common patterns.
    m = re.search(r"wait\s+([0-9]+)\s+seconds", lowered) or \
        re.search(r"([0-9]+)\s+seconds?\s+redirect", lowered) or \
        re.search(r"countdown[^0-9]{0,20}([0-9]+)", lowered)
    if m:
        try:
            wait_hint = float(m.group(1))
        except Exception:
            wait_hint = None

    challenged = len(signals) >= 2
    kind = None
    if challenged:
        if "ddos" in lowered or "ddos-guard" in lowered:
            kind = "ddos-guard"
        elif "cf-" in lowered or "cloudflare" in lowered or "cf_chl" in lowered:
            kind = "cloudflare"
        elif "hcaptcha" in lowered or "recaptcha" in lowered or "turnstile" in lowered:
            kind = "captcha"
        elif "checking your browser" in lowered or "just a moment" in lowered:
            kind = "browser-check"
        else:
            kind = "challenge"

    return {
        "challenged": challenged,
        "kind": kind,
        "requires_wait": challenged and (wait_hint is not None or kind in ("browser-check", "ddos-guard")),
        "wait_hint_s": wait_hint,
        "signals": signals,
        "url": url,
    }


def recommended_wait(challenge: Dict, base_wait: float = 90.0) -> float:
    """Return a sensible wait duration (seconds) before retrying a challenged page."""
    if challenge.get("wait_hint_s"):
        return min(max(float(challenge["wait_hint_s"]) + 5, 10), 300)
    # Dread-style sites often need 1-3 minutes.
    return base_wait
