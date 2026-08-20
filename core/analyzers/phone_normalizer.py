"""
Phone-number normalization (E.164), cross-verified against pryingdeep's
`pkg/pryingtools/phonenumber` which uses libphonenumber to parse phone numbers
into international + national formats with a country code.

Uses the `phonenumbers` library when available; falls back to a lightweight
normalizer (strip non-digits, prepend +) so the pipeline works without it.
"""

import logging
import re
from typing import List, Optional

logger = logging.getLogger(__name__)

try:
    import phonenumbers
    _HAS_LIB = True
except Exception:
    _HAS_LIB = False


def normalize_phone(raw: str, default_region: str = "US") -> Optional[dict]:
    """
    Normalize a raw phone string into {e164, national, country_code, valid}.
    Returns None if unparseable.
    """
    raw = (raw or "").strip()
    if not raw:
        return None
    if _HAS_LIB:
        try:
            num = phonenumbers.parse(raw, default_region)
            if not phonenumbers.is_possible_number(num):
                return None
            return {
                "e164": phonenumbers.format_number(
                    num, phonenumbers.PhoneNumberFormat.E164),
                "national": phonenumbers.format_number(
                    num, phonenumbers.PhoneNumberFormat.NATIONAL),
                "country_code": num.country_code,
                "valid": phonenumbers.is_valid_number(num),
            }
        except Exception:
            return None
    # Fallback: just strip and prepend +
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 7 or len(digits) > 15:
        return None
    return {"e164": "+" + digits, "national": digits,
            "country_code": None, "valid": True}


def normalize_phones(raw_list: List[str], default_region: str = "US") -> List[dict]:
    out = []
    seen = set()
    for r in raw_list:
        n = normalize_phone(r, default_region)
        if n and n.get("e164") not in seen:
            seen.add(n["e164"])
            out.append(n)
    return out
