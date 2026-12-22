"""Compile a synthetic engineering change into a source-linked RDF graph."""

import csv
import json
from datetime import date, timedelta
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Literal, Namespace

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
C = Namespace("https://example.org/change/")


def rows(name):
    with (DATA / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def identifier(uri):
    return str(uri).removeprefix(str(C))


def text(g, obj, pred):
    value = g.value(obj, pred, any=False)
    if value is None:
        raise ValueError(f"{obj} is missing {pred}")
    return str(value)


def make_graph():
    g = Graph().parse(DATA / "ontology.ttl", format="turtle")
    seen = set()

    def node(key, cls, source):
        if key in seen:
            raise ValueError(f"duplicate row or item {key}")
        seen.add(key)
        ref = C[key]
        g.add((ref, RDF.type, C[cls]))
        g.add((ref, C.source, Literal(source + "#" + key)))
        return ref

    def lit(ref, prop, value):
        g.add((ref, C[prop], Literal(value)))

    def vendor(ref, row):
        v = C[row["supplier"]]
        g.add((v, RDF.type, C.Supplier))
        g.add((ref, C.vendor, v))
        lit(ref, "alias", row["alias"])

    for r in rows("items.csv"):
        n = node(r["id"], r["kind"], "items.csv")
        g.add((n, RDFS.label, Literal(r["label"])))
        lit(n, "owner", r["owner"])
    for r in rows("crosswalk.csv"):
        n = node(r["record"], "Mapping", "crosswalk.csv")
        vendor(n, r)
        if (C[r["part"]], RDF.type, C.Part) not in g:
            raise ValueError("crosswalk target is not a part")
        g.add((n, C.mapsTo, C[r["part"]]))
    for r in rows("bom.csv"):
        n = node(r["record"], "BomEdge", "bom.csv")
        for p in ("child", "parent"):
            if not (C[r[p]], RDFS.label, None) in g:
                raise ValueError("unknown item")
            g.add((n, C[p], C[r[p]]))
        g.add((C[r["child"]], C.usedIn, C[r["parent"]]))
    for r in rows("orders.csv"):
        n = node(r["line"], "OrderLine", "orders.csv")
        if (C[r["product"]], RDF.type, C.Product) not in g:
            raise ValueError("unknown product")
        g.add((n, C.product, C[r["product"]]))
        g.add((n, C.order, C[r["order"]]))
        g.add((C[r["order"]], RDF.type, C.Order))
        lit(n, "due", date.fromisoformat(r["due"]))
        lit(n, "status", r["status"])
        for p in ("units", "unit_eur"):
            val = int(r[p])
            if val <= 0:
                raise ValueError("nonpositive value")
            lit(n, p, val)
    for r in json.loads((DATA / "notices.json").read_text()):
        n = node(r["id"], "Notice", "notices.json")
        vendor(n, r)
        lit(n, "effective", date.fromisoformat(r["effective"]))
        g.add((n, RDFS.label, Literal(r["change"])))
        g.add((n, RDFS.comment, Literal(r["description"])))
    return g


def resolve(g, notice_id):
    n = C[notice_id]
    if (n, RDF.type, C.Notice) not in g:
        raise ValueError("unknown notice")
    query = """
    SELECT ?m ?p WHERE {
      ?n c:vendor ?v ; c:alias ?a .
      ?m a c:Mapping ; c:vendor ?v ; c:alias ?a ; c:mapsTo ?p .
    } ORDER BY ?m"""
    result = g.query(query, initBindings={"n": n}, initNs={"c": C})
    matches = [
        {
            "mapping": identifier(m),
            "part": identifier(p),
            "name": text(g, p, RDFS.label),
        }
        for m, p in result
    ]
    return {
        "id": notice_id,
        "supplier": identifier(g.value(n, C.vendor)),
        "alias": text(g, n, C.alias),
        "effective": text(g, n, C.effective),
        "matches": matches,
        "state": "resolved" if len(matches) == 1 else "needs_identity",
    }


def paths_to_products(g, part):
    if (C[part], RDF.type, C.Part) not in g:
        raise ValueError("invalid root")
    found = {}

    def walk(item, path, edges):
        if item in path:
            raise ValueError("cyclic bill of materials")
        path = path + [item]
        if (item, RDF.type, C.Product) in g:
            found.setdefault(identifier(item), []).append(
                {"items": [identifier(x) for x in path], "edges": edges}
            )
        for edge in sorted(g.subjects(C.child, item)):
            parent = g.value(edge, C.parent, any=False)
            if (item, C.usedIn, parent) not in g:
                raise ValueError("missing usage link")
            walk(parent, path, edges + [identifier(edge)])

    walk(C[part], [], [])
    return dict(sorted(found.items()))


def review(g, notice_id, shift=0):
    if type(shift) is not int or not 0 <= shift <= 45:
        raise ValueError("choose a whole number of days from 0 to 45")
    result = resolve(g, notice_id)
    day = date.fromisoformat(result["effective"]) + timedelta(days=shift)
    result["as_of"] = day.isoformat()
    if result["state"] != "resolved":
        return {
            **result,
            "amount_eur": None,
            "orders": None,
            "products": None,
            "lines": None,
            "action": "Ask supplier quality for a drawing revision.",
        }
    paths = paths_to_products(g, result["matches"][0]["part"])
    included, excluded = [], []
    for line in sorted(g.subjects(RDF.type, C.OrderLine)):
        product = identifier(g.value(line, C.product))
        status = text(g, line, C.status)
        due = text(g, line, C.due)
        reason = (
            "unrelated"
            if product not in paths
            else status
            if status != "open"
            else "earlier"
            if due < day.isoformat()
            else None
        )
        if reason:
            excluded.append({"line": identifier(line), "reason": reason})
            continue
        included.append(
            {
                "line": identifier(line),
                "order": identifier(g.value(line, C.order)),
                "product": product,
                "due": due,
                "owner": text(g, C[product], C.owner),
                "eur": int(text(g, line, C.units)) * int(text(g, line, C.unit_eur)),
            }
        )
    included.sort(key=lambda x: (x["due"], x["line"]))
    return {
        **result,
        "products": paths,
        "lines": included,
        "excluded": excluded,
        "orders": len({x["order"] for x in included}),
        "amount_eur": sum(x["eur"] for x in included),
        "action": "Prepare a review for engineering."
        if included
        else "No open order lines match.",
    }


def export(g):
    out = {"nodes": {}, "notices": [], "orders": [], "links": [], "crosswalk": []}
    for ref, kind in sorted(g.subject_objects(RDF.type)):
        key = identifier(ref)
        if kind in (C.Part, C.Assembly, C.Product):
            out["nodes"][key] = {
                "id": key,
                "type": identifier(kind),
                "name": text(g, ref, RDFS.label),
                "owner": text(g, ref, C.owner),
            }
        elif kind == C.Notice:
            out["notices"].append(
                {
                    "id": key,
                    "title": text(g, ref, RDFS.label),
                    "supplier": identifier(g.value(ref, C.vendor)),
                    "alias": text(g, ref, C.alias),
                    "effective": text(g, ref, C.effective),
                    "description": text(g, ref, RDFS.comment),
                }
            )
        elif kind == C.Mapping:
            out["crosswalk"].append(
                {
                    "id": key,
                    "part": identifier(g.value(ref, C.mapsTo)),
                    "supplier": identifier(g.value(ref, C.vendor)),
                    "alias": text(g, ref, C.alias),
                }
            )
        elif kind == C.BomEdge:
            out["links"].append(
                {
                    "id": key,
                    "child": identifier(g.value(ref, C.child)),
                    "parent": identifier(g.value(ref, C.parent)),
                }
            )
        elif kind == C.OrderLine:
            out["orders"].append(
                {
                    "line": key,
                    "order": identifier(g.value(ref, C.order)),
                    "product": identifier(g.value(ref, C.product)),
                    "status": text(g, ref, C.status),
                    "due": text(g, ref, C.due),
                    "units": int(text(g, ref, C.units)),
                    "unit_eur": int(text(g, ref, C.unit_eur)),
                }
            )
    return out


if __name__ == "__main__":
    graph = make_graph()
    out = ROOT / "evidence"
    out.mkdir(exist_ok=True)
    (out / "graph.nt").write_text(
        "\n".join(sorted(graph.serialize(format="nt").splitlines())) + "\n"
    )
    (out / "graph.json").write_text(
        json.dumps(export(graph), indent=2, sort_keys=True) + "\n"
    )
    for n in export(graph)["notices"]:
        print(n["id"], json.dumps(review(graph, n["id"])))
