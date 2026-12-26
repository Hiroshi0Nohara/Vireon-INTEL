"""RLM guardrails (Gold Master blueprint §A.4, Dec-2026 revision).

Three deterministic, provider-agnostic mechanisms:

1. **Mathematical token-budget governor** — before EVERY LLM call the
   prompt must satisfy
   `prompt_tokens <= context_window - output_reserve - system_reserve - 1024`.
   Slices are shrunk (in order) until they fit, so an 8K free API never
   receives a raw corpus dump and `context_length_exceeded` cannot occur.
   Estimation reuses the codebase's single estimator
   (`core.research.context.estimate_tokens`) so the guarantee is checked
   with the same ruler the writer budgets with.

2. **Untrusted-data wrapping** — crawled excerpts entering a prompt are
   wrapped in `<untrusted_onion_data_7f3a>…</untrusted_onion_data_7f3a>`;
   any embedded closing tag in the hostile text is neutralized first.

3. **Deterministic span validator (no LLM-as-judge)** — every `[E:<id>]`
   citation in a synthesized answer is resolved in Python against stored
   evidence. Valid citations gain the complete untruncated URL,
   `retrieved_at`, the verbatim byte slice `text[byte_start:byte_end]`,
   and the independent-source count. Hallucinated ids are stripped and
   logged as warnings before display.
"""

import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from core.research.context import estimate_tokens

SAFETY_MARGIN_TOKENS = 1024
UNTRUSTED_OPEN = "<untrusted_onion_data_7f3a>"
UNTRUSTED_CLOSE = "</untrusted_onion_data_7f3a>"
_CITATION_RE = re.compile(r"\[E:(\d+)\]")


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Longest prefix of `text` whose token estimate fits `max_tokens`.
    Binary search over characters — guaranteed w.r.t. estimate_tokens."""
    text = text or ""
    if max_tokens <= 0:
        return ""
    if estimate_tokens(text) <= max_tokens:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if estimate_tokens(text[:mid]) <= max_tokens:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


@dataclass(frozen=True)
class ProviderBudget:
    context_window: int
    output_reserve: int = 1024
    system_reserve: int = 512

    @property
    def prompt_budget(self) -> int:
        """Blueprint inequality RHS, floored at 256 so a misconfigured
        provider degrades to tiny prompts instead of negative budgets."""
        return max(256, self.context_window - self.output_reserve
                   - self.system_reserve - SAFETY_MARGIN_TOKENS)

    def fits(self, *texts: str) -> bool:
        return estimate_tokens("\n".join(t for t in texts if t)) <= self.prompt_budget

    def assert_fits(self, *texts: str) -> None:
        total = estimate_tokens("\n".join(t for t in texts if t))
        if total > self.prompt_budget:
            raise ValueError(
                f"token budget exceeded: {total} > {self.prompt_budget} "
                f"(window={self.context_window}, reserves="
                f"{self.output_reserve}+{self.system_reserve}+{SAFETY_MARGIN_TOKENS})")


def fit_slices(slices: List[Dict], budget: ProviderBudget,
               system_prompt: str = "") -> Dict:
    """Greedily keep slices (each with a `text` field) in order while the
    running estimate stays within the prompt budget. A single slice larger
    than the whole budget is truncated, never dropped silently.
    Returns {kept, dropped, prompt_tokens}."""
    kept: List[Dict] = []
    dropped = 0
    used = estimate_tokens(system_prompt)
    room_fn = lambda: budget.prompt_budget - used  # noqa: E731
    for s in slices:
        text = s.get("text") or s.get("content") or ""
        cost = estimate_tokens(text)
        if used + cost <= budget.prompt_budget:
            kept.append(s)
            used += cost
        elif estimate_tokens(system_prompt) < budget.prompt_budget and not kept:
            trimmed = truncate_to_tokens(text, max(0, room_fn()))
            if trimmed:
                kept.append({**s, "text": trimmed, "content": trimmed,
                             "truncated": True})
                used += estimate_tokens(trimmed)
            else:
                dropped += 1
        else:
            dropped += 1
    # Per-slice floor estimates can sum to less than the joined estimate
    # (rounding), so enforce the inequality on the JOINED prompt text:
    # truncate the last kept slice until the joined estimate fits.
    def _joined() -> int:
        return estimate_tokens(system_prompt + "".join(
            (k.get("text") or k.get("content") or "") for k in kept))
    while kept and _joined() > budget.prompt_budget:
        last = kept[-1]
        text = last.get("text") or last.get("content") or ""
        over = _joined() - budget.prompt_budget
        trimmed = truncate_to_tokens(text, max(0, estimate_tokens(text) - over - 1))
        if not trimmed or trimmed == text:
            kept.pop()
            dropped += 1
        else:
            kept[-1] = {**last, "text": trimmed, "content": trimmed,
                        "truncated": True}
    return {"kept": kept, "dropped": dropped, "prompt_tokens": _joined()}


def wrap_untrusted(text: str) -> str:
    """Wrap a crawled excerpt for safe inclusion in an LLM prompt. Embedded
    closing tags are neutralized so hostile text cannot break out."""
    clean = (text or "").replace(UNTRUSTED_CLOSE, "< /untrusted_onion_data_7f3a>")
    return f"{UNTRUSTED_OPEN}{clean}{UNTRUSTED_CLOSE}"


def build_evidence_manifest(items: List[Dict], max_tokens: int = 1600) -> Dict:
    """Compact manifest for RLM surgical-inspection turns (≤1,600 tokens):
    ids, URLs, hosts, dates, entity hits — never body text."""
    manifest: List[Dict] = []
    used = 0
    for it in items:
        entry = {
            "evidence_id": it.get("evidence_id") or it.get("id"),
            "url": it.get("url", ""),  # full, untruncated
            "host": it.get("host", ""),
            "retrieved_at": it.get("retrieved_at", ""),
            "independent_source_count": it.get("independent_source_count", 1),
            "entities": list(it.get("entities", []))[:8],
        }
        cost = estimate_tokens(str(entry))
        if used + cost > max_tokens and manifest:
            break
        manifest.append(entry)
        used += cost
    return {"manifest": manifest, "manifest_tokens": used,
            "truncated": len(manifest) < len(items)}


class SpanValidator:
    """Resolve [E:<id>] citations against stored evidence, deterministically.

    The resolver maps evidence_id -> record with keys:
    url, text (full normalized text), byte_start, byte_end, retrieved_at,
    independent_source_count. Byte offsets slice the UTF-8 encoding of
    `text` (identical to char offsets for ASCII; documented blueprint path).
    """

    def __init__(self, resolver: Callable[[int], Optional[Dict]]):
        self._resolver = resolver

    @classmethod
    def from_records(cls, records: Dict[int, Dict]) -> "SpanValidator":
        return cls(lambda eid: records.get(eid))

    def validate(self, answer: str) -> Dict:
        warnings: List[Dict] = []
        citations: List[Dict] = []
        seen = set()

        def _resolve(m: "re.Match") -> str:
            eid = int(m.group(1))
            rec = self._resolver(eid)
            if not rec:
                warnings.append({"evidence_id": eid,
                                 "reason": "hallucinated citation stripped"})
                return ""
            if eid not in seen:
                seen.add(eid)
                raw = (rec.get("text") or "").encode("utf-8", "ignore")
                start = int(rec.get("byte_start") or 0)
                end = int(rec.get("byte_end") or len(raw))
                quote = raw[start:end].decode("utf-8", "ignore")
                citations.append({
                    "evidence_id": eid,
                    "full_url": rec.get("url", ""),   # complete, untruncated
                    "retrieved_at": rec.get("retrieved_at", ""),
                    "byte_start": start, "byte_end": end,
                    "verbatim_quote": quote,
                    "independent_source_count": rec.get("independent_source_count", 1),
                    "epistemic_status": rec.get("epistemic_status", "Reported"),
                })
            return m.group(0)

        cleaned = _CITATION_RE.sub(_resolve, answer or "")
        return {"answer": cleaned, "citations": citations, "warnings": warnings}


def assert_citations_supported(result: Dict) -> None:
    """Raise if any citation in a validated result lacks a full URL or a
    verbatim quote — the two fields the UI Source Rail depends on."""
    for c in result.get("citations", []):
        if not c.get("full_url"):
            raise ValueError(f"citation E:{c.get('evidence_id')} has no full_url")
        if not c.get("verbatim_quote"):
            raise ValueError(f"citation E:{c.get('evidence_id')} has empty quote")
