"""Business and lineage checks separate from the model."""

import json
import unittest

from rdflib import RDF, Literal

import tools_server as tools
from agent import allowed, enforce
from impact import ROOT, C, export, make_graph, paths_to_products, resolve, review


class TestChange(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = make_graph()
        cls.base = review(cls.g, "EC-017")

    def test_correct_vendor(self):
        self.assertEqual(
            self.base["matches"],
            [{"part": "P204", "mapping": "X01", "name": "Seal ring"}],
        )

    def test_diamond_paths(self):
        self.assertEqual(
            [x["edges"] for x in self.base["products"]["K20"]],
            [["B01", "B07"], ["B02", "B08"]],
        )
        self.assertEqual(set(self.base["products"]), {"K10", "K20", "K30"})

    def test_dedup_at_line_level(self):
        self.assertEqual(
            [x["line"] for x in self.base["lines"]],
            ["L01", "L02", "L03", "L04", "L05", "L06"],
        )
        self.assertEqual(self.base["orders"], 5)
        self.assertEqual(
            self.base["amount_eur"],
            3 * 4200 + 2 * 18500 + 23400 + 4 * 4200 + 18500 + 2 * 23400,
        )

    def test_status_and_date(self):
        self.assertEqual(self.base["lines"][0]["due"], self.base["as_of"])
        excluded = {x["line"]: x["reason"] for x in self.base["excluded"]}
        self.assertEqual(
            excluded,
            {
                "L07": "earlier",
                "L08": "cancelled",
                "L09": "shipped",
                "L10": "unrelated",
                "L11": "unrelated",
                "L12": "unrelated",
            },
        )

    def test_two_weeks(self):
        x = review(self.g, "EC-017", 14)
        self.assertEqual((x["orders"], len(x["lines"]), x["amount_eur"]), (2, 3, 82100))

    def test_second_vendor(self):
        x = review(self.g, "EC-024")
        self.assertEqual((x["orders"], len(x["lines"]), x["amount_eur"]), (3, 3, 45500))
        self.assertEqual([q["line"] for q in x["lines"]], ["L12", "L10", "L05"])

    def test_ambiguous_is_not_zero(self):
        x = review(self.g, "EC-031")
        self.assertEqual(len(x["matches"]), 2)
        for k in ("lines", "products", "orders", "amount_eur"):
            self.assertIsNone(x[k])

    def test_zero_impact_is_explicit(self):
        x = review(self.g, "EC-017", 45)
        self.assertEqual((x["orders"], x["amount_eur"], x["lines"]), (0, 0, []))

    def test_no_mapping(self):
        g = make_graph()
        g.set((C["EC-017"], C.alias, Literal("Z99")))
        self.assertEqual(resolve(g, "EC-017")["matches"], [])
        self.assertIsNone(review(g, "EC-017")["amount_eur"])

    def test_cycles_stop_traversal(self):
        g = make_graph()
        for edge in [
            (C.loop, C.child, C.A10),
            (C.loop, C.parent, C.P204),
            (C.A10, C.usedIn, C.P204),
        ]:
            g.add(edge)
        with self.assertRaisesRegex(ValueError, "cyclic"):
            paths_to_products(g, "P204")

    def test_reject_invalid_scope(self):
        for v in [-1, 46, 1.5, True, "7"]:
            with self.assertRaises(ValueError):
                review(self.g, "EC-017", v)
        with self.assertRaises(ValueError):
            review(self.g, "unknown")

    def test_order_line_provenance(self):
        for line in self.base["lines"]:
            key = line["line"]
            self.assertIn((C[key], C.source, Literal("orders.csv#" + key)), self.g)
            self.assertIn((C[key], RDF.type, C.OrderLine), self.g)

    def test_graph_export(self):
        self.assertEqual(
            export(self.g), json.loads((ROOT / "evidence/graph.json").read_text())
        )

    def test_model_cannot_switch_context(self):
        for name, arg in [
            ("find_open_orders", "EC-017"),
            ("identify_part", "EC-031"),
            ("delete", "EC-017"),
        ]:
            with self.assertRaises(ValueError):
                enforce([], "EC-017", name, {"notice_id": arg})

    def test_clarification_only(self):
        for call in [
            tools.trace_products,
            tools.prepare_review,
            tools.find_open_orders,
        ]:
            self.assertIn("error", call("EC-031"))
        self.assertEqual(
            tools.ask_supplier_quality("EC-031")["candidates"], ["P204", "P205"]
        )

    def test_recorded_tools(self):
        run = json.loads((ROOT / "evidence/agent.json").read_text())
        self.assertEqual(
            [x["notice"] for x in run["traces"]], ["EC-017", "EC-024", "EC-031"]
        )
        for trace in run["traces"]:
            events = []
            for event in trace["calls"]:
                name, args = event["tool"], event["arguments"]
                enforce(events, trace["notice"], name, args)
                self.assertEqual(event["output"], getattr(tools, name)(**args))
                events.append(event)
            self.assertIsNone(allowed(events))
            self.assertTrue(events[-1]["output"]["draft_only"])


if __name__ == "__main__":
    unittest.main()
