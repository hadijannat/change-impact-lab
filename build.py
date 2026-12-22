"""Bundle the Python graph export, recorded tool calls and UI as one Worker module."""

import argparse
import json
from pathlib import Path

from impact import ROOT, export, make_graph


def build():
    graph = json.loads((ROOT / "evidence/graph.json").read_text())
    if export(make_graph()) != graph:
        raise ValueError("Recompile the RDF graph with python impact.py")
    assets = {
        "GRAPH": graph,
        "TRACES": json.loads((ROOT / "evidence/agent.json").read_text()),
        "HTML": (ROOT / "web/index.html").read_text(),
        "CSS": (ROOT / "web/review.css").read_text(),
        "JS": (ROOT / "web/review.js").read_text(),
    }
    constants = "".join(
        f"const {name} = {json.dumps(value, sort_keys=True)};\n"
        for name, value in assets.items()
    )
    return constants + (ROOT / "worker.mjs").read_text()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", type=Path)
    target = p.parse_args().target
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(build())
