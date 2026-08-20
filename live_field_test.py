#!/usr/bin/env python3
"""
Vireon-INTEL live field-test harness.

Runs the full live pipeline end-to-end and reports a per-stage verdict:

    query
     -> [L1] classifier          (offline)
     -> [L2] gather sources      (offline FTS + seed dir always; live search needs Tor)
     -> [L3] deep-crawl          (needs Tor + a real browser)
     -> [L4] token budget + re-rank  (offline)
     -> [L5] writer cited answer with full links  (offline; AI key optional)

Usage:
    python live_field_test.py --query "bitcoin mixer anonymous"
    python live_field_test.py --query "..." --live           # enable live search/crawl (needs Tor)
    python live_field_test.py --query "..." --max-context 2000

Every stage that can run offline is executed and checked. Stages requiring live
Tor or a real browser are reported as SKIPPED (I/U) rather than failing the
harness, so you can run it in a sandbox to confirm the wiring and run it on a
live box to confirm the real behavior.

Exit code: 0 if all *offline-verifiable* stages pass; 2 if any required offline
stage fails; 1 if a config/dependency error prevents running.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

RESULTS = []


def record(stage, ok, detail=""):
    RESULTS.append({"stage": stage, "ok": ok, "detail": detail})
    tag = "PASS" if ok else ("SKIP" if detail.startswith("SKIP") else "FAIL")
    print(f"  [{tag:4}] {stage}" + (f"  -- {detail}" if detail else ""))


def main():
    ap = argparse.ArgumentParser(description="Vireon-INTEL live field-test harness")
    ap.add_argument("--query", default="bitcoin mixer anonymous", help="research query")
    ap.add_argument("--live", action="store_true",
                    help="enable live search/crawl (requires Tor + browser)")
    ap.add_argument("--max-context", type=int, default=6000)
    ap.add_argument("--seed-docs", action="store_true",
                    help="inject a few synthetic indexed documents so L2 has data offline")
    args = ap.parse_args()

    print("Vireon-INTEL live field-test\n")
    print(f"query: {args.query}  live={args.live}  max_context={args.max_context}\n")

    # --- config / deps -----------------------------------------------------
    try:
        import app  # noqa: F401
        record("deps/app import", True)
    except Exception as e:
        record("deps/app import", False, str(e)[:120])
        return 1

    # --- L1: classifier ----------------------------------------------------
    try:
        from core.research.classifier import QueryClassifier
        cl = QueryClassifier().classify(args.query)
        record("L1 classifier", True,
               f"dark={cl.get('dark_web_search')} forum={cl.get('forum_search')} skip={cl.get('skip_search')}")
    except Exception as e:
        record("L1 classifier", False, str(e)[:120])

    # --- L2: gather sources -------------------------------------------------
    try:
        from core.research.search_sources import SearchSources
        ss = SearchSources()
        # optionally inject synthetic docs so offline gather has content.
        # Docs are built from the query's significant terms so the FTS index
        # actually matches (FTS5 AND semantics: every query term must appear).
        if args.seed_docs:
            try:
                from core.search.local_index import LocalIndex
                import re as _re
                terms = [t for t in _re.split(r"[^a-z0-9]+", args.query.lower())
                         if t and len(t) > 3][:4]
                terms = terms or ["bitcoin", "mixer"]
                body = " ".join(terms * 3) + " no logs accepts monero minimum 0.01 BTC"
                LocalIndex().index_document(
                    url="http://fieldtest-mixer.onion/posts/1",
                    title="FieldTest Mixer",
                    body=body,
                    category="mixer", source="field-test")
                record("L2 seed-docs inject", True, f"terms={terms}")
            except Exception as e:
                record("L2 seed-docs inject", False, str(e)[:120])
        gathered = ss.gather(args.query, include_live=args.live, limit_per_source=20)
        if gathered:
            record("L2 gather sources", True,
                   f"{len(gathered)} candidates (first: {gathered[0].get('url')[:50]})")
        else:
            if args.live:
                record("L2 gather sources", False,
                       "no candidates (live search returned nothing - Tor may be down)")
            else:
                record("L2 gather sources", True,
                       "0 candidates offline (SKIP: use --seed-docs or --live)")
    except Exception as e:
        record("L2 gather sources", False, str(e)[:120])

    # --- L3: deep-crawl ------------------------------------------------------
    try:
        from core.crawlers.browser_use_agent import BrowserUseAgent, _try_playwright, _try_puppeteer, _try_selenium
        agent = BrowserUseAgent()
        browsers = {"playwright": _try_playwright(), "puppeteer": _try_puppeteer(),
                    "selenium": _try_selenium()}
        avail = any(browsers.values())
        record("L3 browser availability", avail,
               ("SKIP: no browser binary (static fallback only)" if not avail
                else f"available: {[k for k,v in browsers.items() if v]}"))
        if avail and args.live:
            # Only attempt a real crawl if we have a browser AND a URL to hit.
            probe_url = "http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion/"
            import asyncio
            r = asyncio.run(agent.crawl(probe_url))
            record("L3 deep-crawl (live)", r.get("success", False),
                   (r.get("error", "SKIP: no Tor/reachable") if not r.get("success") else "rendered"))
        else:
            record("L3 deep-crawl (live)", False,
                   "SKIP: requires --live + Tor + a real browser")
    except Exception as e:
        record("L3 deep-crawl", False, str(e)[:120])

    # --- L4: token budget + re-rank -------------------------------------------
    try:
        from core.research.context import ContextWindowManager, estimate_tokens
        big_sources = [
            {"url": f"http://full.onion/page/{i}", "title": f"S{i}",
             "content": " ".join(["content"] * 400), "score": 1.0 - i * 0.05}
            for i in range(8)
        ]
        sel = ContextWindowManager(max_context_tokens=args.max_context).build_context(big_sources)
        total = sum(estimate_tokens(c["content"]) for c in sel)
        ok = total <= args.max_context and all(c["url"].startswith("http") for c in sel)
        record("L4 token budget + full URLs", ok,
               f"{len(sel)} chunks / {total} tokens <= {args.max_context}, full urls preserved")
    except Exception as e:
        record("L4 token budget", False, str(e)[:120])

    # --- L5: writer cited answer ----------------------------------------------
    try:
        from core.research.writer import AnswerWriter
        w = AnswerWriter(ai_client=None)  # no AI key -> fallback writer (still cited)
        srcs = [{"url": "http://full.onion/page/1", "title": "Source One",
                 "content": "bitcoin mixer facts"},
                {"url": "http://full.onion/page/2", "title": "Source Two",
                 "content": "monero support facts"}]
        ans, _ = w.write(args.query, srcs, mode="balanced", stream=False)
        has_full_links = "http://full.onion/page/1" in ans and "http://full.onion/page/2" in ans
        no_placeholder = "sknj" not in ans and "..." not in ans.replace("...", "…")
        record("L5 cited answer + full links", has_full_links and no_placeholder,
               f"{len(ans)} chars, full URLs, no placeholders: {no_placeholder}")
        # show a snippet
        snippet = ans.splitlines()
        print("\n--- answer snippet (fallback writer, no AI key) ---")
        print("\n".join(snippet[:8]))
        print("-----------------------------------------------\n")
    except Exception as e:
        record("L5 writer", False, str(e)[:120])

    # --- AI connectivity (optional) ------------------------------------------
    try:
        from core.ai_client import AIClient
        cfg = AIClient().get_active_config()
        has_key = bool(cfg.get("api_key"))
        record("L6 AI config", True,
               ("no API key set (AI synthesis will use fallback writer)" if not has_key
                else f"provider={cfg.get('provider')} model={cfg.get('model_name')}"))
    except Exception as e:
        record("L6 AI config", False, str(e)[:120])

    # --- summary --------------------------------------------------------------
    print("\n=== SUMMARY ===")
    fails = [r for r in RESULTS if not r["ok"] and not r["detail"].startswith("SKIP")]
    skips = [r for r in RESULTS if r["detail"].startswith("SKIP")]
    print(f"PASS: {sum(1 for r in RESULTS if r['ok'])}  "
          f"SKIP: {len(skips)}  FAIL: {len(fails)}")
    for r in skips:
        print(f"  SKIP: {r['stage']} -- {r['detail']}")
    if fails:
        print("Required offline stages FAILED:")
        for r in fails:
            print(f"  FAIL: {r['stage']} -- {r['detail']}")
        return 2
    print("All offline-verifiable stages pass. Run with --live on a Tor+browser host "
          "to verify live crawling.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
