"""MCP tool surface (Dec-2026 blueprint §A.7).

Exposes the retrieval/frontier tools to MCP clients (and to the RLM):
  * search_hybrid        — RRF fusion over bm25 + trigram + vec + SAG2
  * sag2_expand          — 2-hop entity-graph expansion from seed passages
  * fetch_passages       — passage records by id
  * get_service_history  — document/version history for a service host
  * frontier_status      — frontier state counts + dead-host cooldowns

The handler class (`McpSurface`) is dependency-light: it works with a
plain GoldDB + HybridRetriever and is unit-testable without the MCP SDK.
`serve()` lazily imports the SDK (`mcp`, FastMCP) and registers the same
methods as MCP tools; if the SDK is absent it raises an actionable
error instead of failing obscurely at import time.
"""

import os
from typing import Dict, List, Optional

from db import GoldDB
from retrieval_sag2 import HybridRetriever

TOOL_DEFINITIONS: List[Dict] = [
    {"name": "search_hybrid",
     "description": "Hybrid passage search (BM25 + trigram + vec + SAG2, RRF).",
     "inputSchema": {"type": "object",
                     "properties": {"query": {"type": "string"},
                                    "top_k": {"type": "integer", "default": 12}},
                     "required": ["query"]}},
    {"name": "sag2_expand",
     "description": "Expand seed passages two entity hops (SAG2).",
     "inputSchema": {"type": "object",
                     "properties": {"seed_ids": {"type": "array",
                                                  "items": {"type": "integer"}},
                                    "hops": {"type": "integer", "default": 2}},
                     "required": ["seed_ids"]}},
    {"name": "fetch_passages",
     "description": "Fetch passage records (id, doc_id, text, url) by id.",
     "inputSchema": {"type": "object",
                     "properties": {"passage_ids": {"type": "array",
                                                     "items": {"type": "integer"}}},
                     "required": ["passage_ids"]}},
    {"name": "get_service_history",
     "description": "Document/version history for an onion host or URL.",
     "inputSchema": {"type": "object",
                     "properties": {"target": {"type": "string"}},
                     "required": ["target"]}},
    {"name": "frontier_status",
     "description": "Frontier state counts and dead-host cooldown summary.",
     "inputSchema": {"type": "object", "properties": {}}},
]


class McpSurface:
    def __init__(self, db: GoldDB, retriever: Optional[HybridRetriever] = None):
        self.db = db
        self.retriever = retriever or HybridRetriever(db)

    # -- tools -------------------------------------------------------------------
    def search_hybrid(self, query: str, top_k: int = 12) -> List[Dict]:
        return self.retriever.retrieve(query, top_k=int(top_k))

    def sag2_expand(self, seed_ids: List[int], hops: int = 2) -> List[Dict]:
        return self.retriever.sag2_expand([int(i) for i in seed_ids],
                                          hops=int(hops))

    def fetch_passages(self, passage_ids: List[int]) -> List[Dict]:
        return self.retriever.fetch_passages([int(i) for i in passage_ids])

    def get_service_history(self, target: str) -> List[Dict]:
        return self.retriever.service_history(target)

    def frontier_status(self) -> Dict:
        states: Dict[str, int] = {}
        dead_hosts: List[Dict] = []
        with self.db.connect() as conn:
            for state, count in conn.execute(
                    "SELECT state, COUNT(*) FROM frontier GROUP BY state").fetchall():
                states[state] = int(count)
            try:
                dead_hosts = [
                    {"host": h, "failures": int(f), "dead_until": d}
                    for h, f, d in conn.execute(
                        "SELECT host, failures, dead_until FROM host_health"
                        " WHERE dead_until IS NOT NULL ORDER BY dead_until"
                    ).fetchall()]
            except Exception:
                dead_hosts = []
        return {"states": states, "dead_hosts": dead_hosts,
                "total": sum(states.values())}

    def call_tool(self, name: str, arguments: Optional[Dict] = None) -> Dict:
        """Dispatch one tool call (namechecked against TOOL_DEFINITIONS)."""
        args = arguments or {}
        known = {t["name"] for t in TOOL_DEFINITIONS}
        if name not in known:
            return {"error": f"unknown tool {name!r}", "known_tools": sorted(known)}
        handler = getattr(self, name)
        return {"tool": name, "result": handler(**args)}


def build_default_surface() -> McpSurface:
    db_path = os.environ.get("VIREON_DB", "data/vireon.db")
    return McpSurface(GoldDB(db_path))


def serve() -> None:
    """Run the MCP server (stdio). Requires the `mcp` SDK.

    SDK 2.x renamed FastMCP to MCPServer (`mcp.server.mcpserver`);
    both expose the same `.tool()` decorator + `.run()` surface, so we
    try 2.x first and fall back to 1.x.
    """
    server_cls = None
    try:
        from mcp.server.mcpserver import MCPServer
        server_cls = MCPServer
    except Exception:
        try:
            from mcp.server.fastmcp import FastMCP
            server_cls = FastMCP
        except Exception as exc:
            raise RuntimeError(
                "MCP SDK not available; install with: pip install mcp "
                "(the McpSurface handlers work without it via call_tool)"
            ) from exc
    surface = build_default_surface()
    mcp = server_cls("vireon-intel")

    @mcp.tool()
    def search_hybrid(query: str, top_k: int = 12) -> List[Dict]:
        """Hybrid passage search (BM25 + trigram + vec + SAG2, RRF)."""
        return surface.search_hybrid(query, top_k=top_k)

    @mcp.tool()
    def sag2_expand(seed_ids: List[int], hops: int = 2) -> List[Dict]:
        """Expand seed passages two entity hops (SAG2)."""
        return surface.sag2_expand(seed_ids, hops=hops)

    @mcp.tool()
    def fetch_passages(passage_ids: List[int]) -> List[Dict]:
        """Fetch passage records by id."""
        return surface.fetch_passages(passage_ids)

    @mcp.tool()
    def get_service_history(target: str) -> List[Dict]:
        """Document/version history for an onion host or URL."""
        return surface.get_service_history(target)

    @mcp.tool()
    def frontier_status() -> Dict:
        """Frontier state counts and dead-host cooldown summary."""
        return surface.frontier_status()

    mcp.run()


if __name__ == "__main__":
    serve()
