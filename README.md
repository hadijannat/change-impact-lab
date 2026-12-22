# Engineering change review

[Open the interactive demo](https://change-impact-lab.aeroshariati.chatgpt.site/) · [Trace the model calls](evidence/agent.json) · [Inspect the ontology](data/ontology.ttl) · [See the checks](https://github.com/hadijannat/change-impact-lab/actions/workflows/check.yml)

[![Verify change review](https://github.com/hadijannat/change-impact-lab/actions/workflows/check.yml/badge.svg)](https://github.com/hadijannat/change-impact-lab/actions/workflows/check.yml)

**A supplier changes a seal compound. Which open orders need an engineer’s attention?** In this fictional example, one seal appears in two assemblies and three products. The mixing skid uses both assemblies. Counting paths would count its order lines twice.

The workflow resolves the supplier reference, follows each usage path, identifies the lines due on or after the change date and prepares an editable review for the responsible teams. No purchase order or delivery is changed.

## Try it in 90 seconds

1. Open [EC-017](https://change-impact-lab.aeroshariati.chatgpt.site/). Expand order SO-109. Two paths lead to one mixing skid. The €37,000 line contributes once.
2. Select **Try 14 days**. The first three lines are due before the revised date. The review falls from five orders to two.
3. Choose **EC-031**. Two internal parts share the same vendor reference. The agent requests a drawing revision. An unknown amount stays unknown.
4. Open **Agent run** to inspect the recorded tool calls. The **Business case** inputs let you test whether the time saving would justify a pilot.

## Reproducible results

| Scenario | Products using part | Orders | Lines | Gross line value for review |
|---|---:|---:|---:|---:|
| [Seal, 1 March](https://change-impact-lab.aeroshariati.chatgpt.site/api/impact?notice=EC-017&shift=0) | 3 | 5 | 6 | €155,100 |
| [Seal, 15 March](https://change-impact-lab.aeroshariati.chatgpt.site/api/impact?notice=EC-017&shift=14) | 3 | 2 | 3 | €82,100 |
| [Bearing, 12 March](https://change-impact-lab.aeroshariati.chatgpt.site/api/impact?notice=EC-024&shift=0) | 2 | 3 | 3 | €45,500 |
| [Ambiguous reference](https://change-impact-lab.aeroshariati.chatgpt.site/api/impact?notice=EC-031&shift=0) | Unknown | Unknown | Unknown | Awaiting clarification |

These figures represent the gross value requiring review. They do not measure losses, savings or confirmed defects. The orders, dates, products and supplier codes are synthetic.

## What runs where

| Component | Responsibility |
|---|---|
| [Synthetic inputs](data/) | Supplier notices, supplier-to-part mappings, item master, bill of materials and sales lines. |
| [RDFLib compiler](impact.py) | Builds a typed RDF graph with row provenance, resolves vendor-specific aliases using SPARQL and enumerates every usage path. |
| [MCP tools](tools_server.py) | Five narrowly scoped functions expose the graph and draft two types of review. No external writes. |
| [Local agent](agent.py) | Qwen 2.5 7B Instruct proposes one MCP call at a time through Ollama. A local policy checks the tool, notice and order of operations before every call. |
| [Recorded traces](evidence/agent.json) | Three actual local runs, ten tool calls in total. Two cases end in engineering review, one in supplier clarification. Only tool names, arguments, results and model metadata are stored. |
| [Live service](worker.mjs) | A Cloudflare Worker recomputes the impact for each chosen notice and delay from the RDF export. Model calls are replayed at their original dates. Browser traffic never reaches the local model. |
| [Review interface](web/) | Explains inclusion and exclusion, shows line-level provenance and prepares a local text draft for human review. |

The language model never supplies order totals. The policy deliberately constrains the valid paths. This example tests tool integration and the behaviour of the approval boundary. Three cases cannot establish general model reliability.

## Rebuild and verify

Use Python 3.12 and Node.js 22. The standard checks use the recorded tool calls and require no model download, hosted LLM or API key.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
python impact.py
git diff --exit-code -- evidence/graph.json evidence/graph.nt
python -m unittest discover -s tests -v
python build.py runs/service.mjs
node tests/check-worker.mjs runs/service.mjs
node local.mjs runs/service.mjs
```

Open [the local review](http://127.0.0.1:8126/). The 16 Python tests check identity, date boundaries, shared assemblies, exclusions, cyclic structures, missing mappings, tool scope and the recorded tool outputs. The independent JavaScript traversal must match the Python reference for all three notices at every delay from 0 to 45 days, giving 138 comparisons.

### Optional live model run

With Ollama running locally and the model available, run the following in the same Python environment.

```sh
ollama pull qwen2.5:7b-instruct
python agent.py --out runs/new-trace.json
```

The script contacts the local Ollama service on loopback and launches the MCP server over standard input and output. It fails on multiple calls per turn, invalid tool choices or an attempted change of notice. Model outputs can vary by version and runtime. See the [stored run](evidence/agent.json) for the exact digest.

## What a real pilot must establish

- First ask engineering and procurement which actual change took longest to review and who signed off. Reconstruct that decision from historical data before requesting write access.
- Compare suggested orders with a human-approved answer set. Track missed lines, false alarms, identity conflicts and the time to correct them.
- Model plant, revision, lot, stock allocation and substitution rules before treating due date as sufficient evidence. Here the date is only a conservative screening rule.
- Keep human approval on outbound actions. Production use would require tenant-aware authorisation, audit retention, monitoring and organisation-specific access controls.
- Estimate annual capacity from the difference in review minutes multiplied by notices per year and hourly cost. Subtract deployment and operating costs to calculate a business case. The demo’s default numbers are illustrative.

Independent portfolio exercise developed with Codex assistance. All data are fictional. No employer systems, customer records or proprietary platform APIs were used.
