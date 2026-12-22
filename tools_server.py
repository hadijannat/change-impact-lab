"""Small, read-only MCP interface to the synthetic enterprise graph."""

from mcp.server.fastmcp import FastMCP

from impact import make_graph, paths_to_products, resolve, review

graph = make_graph()
mcp = FastMCP("engineering-change-review")


@mcp.tool()
def identify_part(notice_id: str) -> dict:
    """Look up one supplier notice by EC number. Resolve its vendor-specific part reference first."""
    return resolve(graph, notice_id)


@mcp.tool()
def trace_products(notice_id: str) -> dict:
    """Trace all usage paths and affected products after identity is resolved."""
    r = resolve(graph, notice_id)
    if r["state"] != "resolved":
        return {"error": "Ambiguous identity. Ask supplier quality to clarify."}
    return paths_to_products(graph, r["matches"][0]["part"])


@mcp.tool()
def find_open_orders(notice_id: str) -> dict:
    """Find open order lines after tracing products. Return exact order value for review, not loss."""
    r = review(graph, notice_id)
    if r["state"] != "resolved":
        return {"error": "Resolve identity before calculating exposure."}
    return {k: r[k] for k in ("as_of", "lines", "orders", "amount_eur")}


@mcp.tool()
def prepare_review(notice_id: str) -> dict:
    """Create an unsigned engineering review draft for an identified change. Never contact anyone."""
    r = review(graph, notice_id)
    if r["state"] != "resolved":
        return {"error": "Resolve identity before preparing a review."}
    return {
        "draft_only": True,
        "notice": notice_id,
        "assigned_teams": sorted({x["owner"] for x in r["lines"]}),
        "lines": [x["line"] for x in r["lines"]],
        "reason": r["action"],
    }


@mcp.tool()
def ask_supplier_quality(notice_id: str) -> dict:
    """Draft an identity clarification when multiple or no part records match. No external delivery."""
    r = resolve(graph, notice_id)
    if r["state"] != "needs_identity":
        return {"error": "The mapping is unique."}
    return {
        "draft_only": True,
        "notice": notice_id,
        "recipient": "Supplier quality",
        "message": "Confirm the internal part number and drawing revision for "
        + r["supplier"]
        + " / "
        + r["alias"]
        + ".",
        "candidates": [x["part"] for x in r["matches"]],
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
