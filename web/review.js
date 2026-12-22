"use strict";
const $ = (id) => document.getElementById(id);
const eur = (n) =>
  new Intl.NumberFormat("en-IE", {
    style: "currency",
    currency: "EUR",
    maximumFractionDigits: 0,
  }).format(n);
const fmt = (s) =>
  new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(s + "T00:00:00Z"));
const escapeHTML = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const list = (a, fn) => a.map(fn).join("");
let graph,
  traceSet,
  result,
  last = 0,
  debounce;
const get = async (url) => {
  const r = await fetch(url);
  if (!r.ok) throw Error("Request failed");
  return await r.json();
};
const metric = (k, v) =>
  '<div class="metric"><span>' + k + "</span><strong>" + v + "</strong></div>";
const productName = (k) => graph.nodes[k].name;
const route = (path) =>
  path.items.map((k) => k + " " + productName(k)).join(" / ");
function draw(r) {
  const root = r.matches[0],
    part = root.part;
  const items = Object.keys(r.products);
  const middle = [
    ...new Set(
      Object.values(r.products)
        .flat()
        .map((x) => x.items[1]),
    ),
  ].sort();
  const xs = [0, 255, 515, 780],
    widths = [200, 204, 205, 216],
    positions = {};
  let boxes = "",
    edges = "";
  function node(key, index, y, title, sub, active = false) {
    const x = xs[index],
      w = widths[index];
    positions[key] = [x, y + 30, w];
    boxes +=
      '<g transform="translate(' +
      x +
      " " +
      y +
      ')"><rect class="node ' +
      (active ? "item-green" : "") +
      '" x="1" y="0" rx="8" width="' +
      (w - 2) +
      '" height="60"/><text x="15" y="25" class="item">' +
      escapeHTML(title) +
      '</text><text x="15" y="45" class="label">' +
      escapeHTML(sub) +
      "</text></g>";
  }
  function connect(a, b) {
    const [ax, y, w] = positions[a],
      [x2, y2] = positions[b],
      x = ax + w - 1,
      mid = (x + x2) / 2;
    edges +=
      '<path class="edge" d="M' +
      x +
      " " +
      y +
      " C " +
      mid +
      " " +
      y +
      " " +
      mid +
      " " +
      y2 +
      " " +
      x2 +
      " " +
      y2 +
      '"/><circle fill="#398271" cx="' +
      (x2 - 1) +
      '" cy="' +
      y2 +
      '" r="3.5"/>';
  }
  const count = Math.max(2, items.length);
  const height = 80 * count + 24;
  const top = (group, i) => 32 + 40 * (count - group.length) + 80 * i;
  const y = top([0], 0);
  node(
    "source",
    0,
    y,
    r.supplier + " / " + r.alias,
    "Crosswalk " + root.mapping,
  );
  node(part, 1, y, root.name, part, true);
  middle.forEach((key, i) =>
    node(key, 2, top(middle, i), productName(key), key),
  );
  items.forEach((key, i) => {
    const n = r.lines.filter((q) => q.product === key).length;
    node(
      key,
      3,
      top(items, i),
      productName(key),
      key + "  /  " + n + " open " + (n === 1 ? "line" : "lines"),
      n > 0,
    );
  });
  connect("source", part);
  for (const e of graph.links) {
    if (positions[e.child] && positions[e.parent]) connect(e.child, e.parent);
  }
  const titles = list(
    ["SUPPLIER CODE", "INTERNAL PART", "ASSEMBLY", "PRODUCT"],
    (s, i) =>
      '<text class="tag" x="' + (xs[i] + 1) + '" y="15">' + s + "</text>",
  );
  const mobile =
    '<div class="fast mini"><strong>' +
    r.supplier +
    " / " +
    r.alias +
    " maps to " +
    part +
    " " +
    escapeHTML(root.name) +
    "</strong>" +
    list(
      items,
      (k) =>
        "<div><b>" +
        productName(k) +
        "</b><br><span>via " +
        r.products[k].map((p) => productName(p.items[1])).join(" and ") +
        "</span></div>",
    ) +
    "</div>";
  $("network").innerHTML =
    '<svg class="map" viewBox="0 0 998 ' +
    height +
    '" role="img" aria-label="Supplier reference ' +
    r.alias +
    " maps to " +
    part +
    " and is used by " +
    items.map(productName).join(", ") +
    '">' +
    titles +
    edges +
    boxes +
    "</svg>" +
    mobile;
}
function drawLines(r) {
  $("rows-title").textContent = r.lines.length + " open order lines";
  $("how").textContent =
    "Select a line to inspect its source records, owner and every usage path. Only open lines due on or after " +
    fmt(r.as_of) +
    " qualify.";
  $("lines").innerHTML = r.lines.length
    ? list(r.lines, (x) => {
        const line = graph.orders.find((n) => n.line === x.line);
        return (
          '<button type="button" class="line" aria-expanded="false" aria-controls="proof-' +
          x.line +
          '"><span class="id">' +
          x.order +
          "<small>Line " +
          x.line +
          "</small></span><span>" +
          productName(x.product) +
          "<small>" +
          x.owner +
          "</small></span><span>" +
          fmt(x.due) +
          '<small>Due date</small></span><span class="sum">' +
          eur(x.eur) +
          "<small>" +
          line.units +
          " × " +
          eur(line.unit_eur) +
          '</small></span><span class="plus" aria-hidden="true">+</span></button><div class="details" id="proof-' +
          x.line +
          '" hidden><p><strong>' +
          x.owner +
          "</strong> should check the drawing revision and the lots allocated to this order.</p><p><code>" +
          r.id +
          " / " +
          r.matches[0].mapping +
          "</code> &nbsp; " +
          r.supplier +
          " / " +
          r.alias +
          " matched " +
          r.matches[0].part +
          ".</p>" +
          list(
            r.products[x.product],
            (p) =>
              "<p><code>" +
              p.edges.join(" / ") +
              "</code> &nbsp; " +
              route(p) +
              "</p>",
          ) +
          "<p><code>orders.csv#" +
          x.line +
          "</code> &nbsp; " +
          line.units +
          " units at " +
          eur(line.unit_eur) +
          " each. This line counts once.</p></div>"
        );
      })
    : '<p class="insight">The part is identified, but there are no qualifying open lines at this date.</p>';
  $("excluded").hidden = false;
  $("excluded-label").textContent =
    "Why " + r.excluded.length + " other order lines were excluded";
  const reasons = {
    earlier: "due before the effective date",
    cancelled: "cancelled",
    shipped: "already shipped",
    unrelated: "product does not use this part",
  };
  $("no").innerHTML = list(r.excluded, (e) => {
    const a = graph.orders.find((x) => x.line === e.line);
    return (
      "<p><code>" +
      a.order +
      " / " +
      a.line +
      "</code> &nbsp; " +
      productName(a.product) +
      ", " +
      fmt(a.due) +
      " — " +
      reasons[e.reason] +
      ".</p>"
    );
  });
}
function drawSteps(r) {
  const t = traceSet.traces.find((x) => x.notice === r.id);
  const descriptions = {
    identify_part: [
      "Resolve the supplier reference",
      (x) =>
        x.matches.length === 1
          ? "Matched " +
            x.matches[0].part +
            " via " +
            x.matches[0].mapping +
            "."
          : "Found " +
            x.matches.length +
            " candidate parts. No automatic selection.",
    ],
    trace_products: [
      "Trace part usage",
      (x) =>
        Object.values(x).flat().length +
        " usage paths lead to " +
        Object.keys(x).length +
        " products.",
    ],
    find_open_orders: [
      "Check the original order book",
      (x) =>
        x.lines.length +
        " lines across " +
        x.orders +
        " orders total " +
        eur(x.amount_eur) +
        ".",
    ],
    prepare_review: [
      "Draft a review for the owners",
      (x) => x.assigned_teams.join(", ") + ". No external write.",
    ],
    ask_supplier_quality: ["Ask for clarification", (x) => x.message],
  };
  $("steps").innerHTML = list(t.calls, (e) => {
    const [title, describe] = descriptions[e.tool];
    return (
      "<details><summary>" +
      title +
      "</summary><p>" +
      escapeHTML(describe(e.output)) +
      "</p><pre>" +
      escapeHTML(JSON.stringify(e, null, 2)) +
      "</pre></details>"
    );
  });
}
function show(r) {
  const notice = graph.notices.find((n) => n.id === r.id),
    ambig = r.state === "needs_identity";
  $("stamp").textContent = r.id + "  /  Effective " + fmt(r.as_of);
  $("title").textContent = ambig
    ? "Confirm the part before counting orders"
    : notice.title;
  $("context").textContent = notice.description;
  $("draft").disabled = false;
  $("draft").textContent = ambig ? "Draft clarification" : "Prepare review";
  $("metrics").hidden = ambig;
  $("network").hidden = ambig;
  $("excluded").open = false;
  if (ambig) {
    $("explanation").innerHTML =
      '<p class="warn"><strong>Review paused.</strong> ' +
      r.supplier +
      " / " +
      r.alias +
      " matches two internal parts. The affected order count and value are unknown.</p>";
    $("rows-title").textContent = "Two records need disambiguation";
    $("how").textContent =
      "Supplier quality must confirm the internal part number before engineering can proceed.";
    $("lines").innerHTML =
      '<div class="fast">' +
      list(
        r.matches,
        (x) =>
          "<div><b>" +
          x.part +
          " " +
          x.name +
          "</b><br><span>Supplier " +
          r.supplier +
          " / " +
          r.alias +
          " &nbsp; · &nbsp; crosswalk.csv#" +
          x.mapping +
          "</span></div>",
      ) +
      "</div>";
    $("excluded").hidden = true;
  } else {
    $("metrics").innerHTML =
      metric("Products using part", Object.keys(r.products).length) +
      metric("Open orders", r.orders) +
      metric("Order lines", r.lines.length) +
      metric("Value for review", eur(r.amount_eur));
    draw(r);
    const twice = Object.keys(r.products).find((k) => r.products[k].length > 1);
    const note = twice
      ? productName(twice) +
        " uses this part via two assemblies. Every order line counts once."
      : "Open lines are counted once at the product level.";
    $("explanation").innerHTML =
      '<p class="insight"><strong>' +
      note +
      "</strong> The amount is the gross value of lines to check. It is not a loss estimate.</p>";
    drawLines(r);
  }
  drawSteps(r);
}
async function refresh() {
  const ticket = ++last;
  const url =
    "/api/impact?notice=" +
    encodeURIComponent($("case").value) +
    "&shift=" +
    $("days").value;
  $("draft").disabled = true;
  $("error").hidden = true;
  try {
    const fresh = await get(url);
    if (ticket !== last) return;
    result = fresh;
    $("raw").href = url;
    show(result);
  } catch {
    if (ticket === last) {
      $("error").hidden = false;
      $("error").textContent =
        "Could not refresh this scenario. The previous figures may be stale. Reset to try again.";
    }
  }
}
function adjust(instant = false) {
  const v = Number($("days").value);
  $("delay").textContent = v + " day" + (v === 1 ? "" : "s");
  clearTimeout(debounce);
  last++;
  $("draft").disabled = true;
  if (instant) refresh();
  else debounce = setTimeout(refresh, 100);
}
function draft() {
  const r = result;
  const memo = [
    "DRAFT  /  " + r.id,
    "Supplier " + r.supplier + "  /  Reference " + r.alias,
    "Effective " + fmt(r.as_of),
    "",
  ];
  if (r.state === "needs_identity") {
    memo.push(
      "For supplier quality",
      "Please confirm the drawing revision for this supplier reference.",
      "Possible matches are " +
        r.matches
          .map((x) => x.part + " " + x.name + " (" + x.mapping + ")")
          .join(" and ") +
        ".",
      "Keep the impact review on hold until the identity is resolved.",
    );
  } else {
    memo.push(
      "Engineering review for " + r.matches[0].part + " " + r.matches[0].name,
      r.orders +
        " orders, " +
        r.lines.length +
        " lines, " +
        eur(r.amount_eur) +
        " under review.",
      "Check stock, lot effectivity and drawing revisions before taking action.",
      "",
    );
    for (const l of r.lines) {
      memo.push(
        l.order +
          " / " +
          l.line +
          "  " +
          productName(l.product) +
          "  " +
          fmt(l.due) +
          "  " +
          eur(l.eur),
        "Owner  " + l.owner,
        "Evidence  " +
          r.matches[0].mapping +
          " / " +
          r.products[l.product].map((p) => p.edges.join(" + ")).join(" or ") +
          " / " +
          l.line,
        "",
      );
    }
  }
  memo.push(
    "Synthetic example. Human approval required. No operational change has been made.",
  );
  $("memo").value = memo.join("\n");
  $("modal-title").textContent =
    r.state === "needs_identity"
      ? "Clarification draft"
      : "Engineering review draft";
  $("modal").showModal();
}
function calculate() {
  const fields = ["volume", "rate", "manual", "assisted"].map($);
  if (!fields.every((x) => x.value !== "" && x.validity.valid)) {
    $("hours").textContent = "Check your inputs.";
    $("value-eur").textContent = "";
    $("economics").textContent = "Enter whole numbers in the permitted ranges.";
    return;
  }
  const [n, c, a, b] = fields.map((x) => x.valueAsNumber);
  const hours = (12 * n * (a - b)) / 60;
  $("hours").textContent =
    Math.abs(hours).toLocaleString("en-GB", { maximumFractionDigits: 1 }) +
    (hours < 0 ? " extra hours per year" : " hours released per year");
  $("value-eur").textContent = eur(Math.abs(hours * c));
  $("economics").textContent =
    hours < 0
      ? "Illustrative extra annual labour cost."
      : "Illustrative annual capacity value before implementation and operating costs.";
}
async function start() {
  [graph, traceSet] = await Promise.all([
    get("/api/graph"),
    get("/api/traces"),
  ]);
  $("case").replaceChildren(
    ...graph.notices.map((n) => new Option(n.id + "  /  " + n.title, n.id)),
  );
  $("case").disabled = false;
  $("case").addEventListener("change", () => {
    $("days").value = 0;
    adjust(true);
  });
  $("days").addEventListener("input", () => adjust());
  $("reset").onclick = () => {
    $("days").value = 0;
    adjust(true);
  };
  $("later").onclick = () => {
    $("days").value = 14;
    adjust(true);
  };
  $("lines").addEventListener("click", (e) => {
    const row = e.target.closest("button.line");
    if (!row) return;
    const dest = $(row.getAttribute("aria-controls"));
    dest.hidden = !dest.hidden;
    row.setAttribute("aria-expanded", String(!dest.hidden));
    row.querySelector(".plus").textContent = dest.hidden ? "+" : "−";
  });
  $("draft").onclick = draft;
  $("close").onclick = () => $("modal").close();
  $("save").onclick = () => {
    const link = document.createElement("a");
    link.download = result.id + "-review-draft.txt";
    link.href = URL.createObjectURL(
      new Blob([$("memo").value], { type: "text/plain;charset=utf-8" }),
    );
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  for (const i of document.querySelectorAll(".inputs input"))
    i.addEventListener("input", calculate);
  calculate();
  await refresh();
}
start().catch(() => {
  $("error").hidden = false;
  $("error").textContent =
    "The demo could not load its evidence. Refresh to try again.";
});
