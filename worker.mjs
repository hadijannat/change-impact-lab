/* The build prepends immutable GRAPH, TRACES and front-end assets. */
function shiftDate(iso, days) {
  const date = new Date(iso + "T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}
export function review(graph, id, days = 0) {
  const n = graph.notices.find((x) => x.id === id);
  if (!n || !Number.isInteger(days) || days < 0 || days > 45)
    throw Error("Unknown notice or day offset");
  const matches = graph.crosswalk
    .filter((x) => x.supplier === n.supplier && x.alias === n.alias)
    .map((x) => ({
      part: x.part,
      mapping: x.id,
      name: graph.nodes[x.part].name,
    }));
  const base = {
    id,
    supplier: n.supplier,
    alias: n.alias,
    effective: n.effective,
    matches,
    as_of: shiftDate(n.effective, days),
  };
  if (matches.length !== 1)
    return {
      ...base,
      state: "needs_identity",
      products: null,
      lines: null,
      orders: null,
      amount_eur: null,
      action: "Ask supplier quality for a drawing revision.",
    };
  const products = {};
  function walk(id, visited, edges) {
    if (visited.includes(id)) throw Error("Cycle");
    const items = visited.concat(id);
    if (graph.nodes[id].type === "Product") {
      products[id] ??= [];
      products[id].push({ items, edges });
    }
    for (const e of graph.links.filter((x) => x.child === id))
      walk(e.parent, items, edges.concat(e.id));
  }
  walk(matches[0].part, [], []);
  const lines = [],
    excluded = [];
  for (const x of graph.orders) {
    let reason;
    if (!Object.hasOwn(products, x.product)) reason = "unrelated";
    else if (x.status !== "open") reason = x.status;
    else if (x.due < base.as_of) reason = "earlier";
    if (reason) {
      excluded.push({ line: x.line, reason });
      continue;
    }
    const { line, order, product, due } = x;
    lines.push({
      line,
      order,
      product,
      due,
      owner: graph.nodes[product].owner,
      eur: x.units * x.unit_eur,
    });
  }
  lines.sort(
    (a, b) => a.due.localeCompare(b.due) || a.line.localeCompare(b.line),
  );
  return {
    ...base,
    state: "resolved",
    products,
    lines,
    excluded,
    orders: new Set(lines.map((x) => x.order)).size,
    amount_eur: lines.reduce((s, x) => s + x.eur, 0),
    action: lines.length
      ? "Prepare a review for engineering."
      : "No open order lines match.",
  };
}
function serve(value, mime = "application/json", status = 200) {
  return new Response(
    mime === "application/json" ? JSON.stringify(value) : value,
    {
      status,
      headers: {
        "Content-Type": mime + "; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Robots-Tag": "noindex",
        "Content-Security-Policy":
          "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
      },
    },
  );
}
export default {
  async fetch(request) {
    if (request.method !== "GET")
      return serve({ error: "Read-only service" }, "application/json", 405);
    const url = new URL(request.url);
    switch (url.pathname) {
      case "/":
      case "/index.html":
        return serve(HTML, "text/html");
      case "/review.css":
        return serve(CSS, "text/css");
      case "/review.js":
        return serve(JS, "application/javascript");
      case "/api/graph":
        return serve(GRAPH);
      case "/api/traces":
        return serve(TRACES);
      case "/api/impact": {
        const p = url.searchParams;
        const keys = [...p.keys()];
        if (
          new Set(keys).size !== keys.length ||
          keys.some((k) => !["notice", "shift"].includes(k)) ||
          !/^\d{1,2}$/.test(p.get("shift") ?? "0")
        )
          return serve(
            { error: "Invalid parameters" },
            "application/json",
            400,
          );
        try {
          return serve(
            review(
              GRAPH,
              p.get("notice") ?? "EC-017",
              Number(p.get("shift") ?? 0),
            ),
          );
        } catch {
          return serve(
            { error: "Unknown notice or day offset" },
            "application/json",
            400,
          );
        }
      }
      default:
        return serve({ error: "Unknown path" }, "application/json", 404);
    }
  },
};
