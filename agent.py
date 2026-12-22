"""Run an actual local tool-calling model against a restricted MCP server.

The model selects the next tool. A stage validator checks ordering and scope,
and the order values come solely from read-only tool results.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).parent.resolve()
SYSTEM = """You are an engineering change triage assistant. Make EXACTLY ONE tool call at each turn.
Use the EC number from the question as notice_id in every call.
Start by identifying the part. If the result has state needs_identity, the next and last action must be to ask supplier quality. Do not select a part.
If the state is resolved, trace the products. Then find the open orders. Finally prepare a review. All actions are drafts. No prose or extra calls."""
TOOLS = {
    "identify_part",
    "trace_products",
    "find_open_orders",
    "prepare_review",
    "ask_supplier_quality",
}


def allowed(events):
    if not events:
        return "identify_part"
    if events[0]["output"]["state"] == "needs_identity":
        return "ask_supplier_quality" if len(events) == 1 else None
    return {1: "trace_products", 2: "find_open_orders", 3: "prepare_review"}.get(
        len(events)
    )


def enforce(events, notice, name, args):
    if name not in TOOLS or name != allowed(events) or args != {"notice_id": notice}:
        raise ValueError(f"out-of-scope tool call {name} with {args}")


async def run_one(session, client, tools, model, notice):
    question = f"Review {notice}. Which products and open orders require attention? Prepare the appropriate draft."
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]
    events = []
    while allowed(events):
        r = await client.post(
            "/api/chat",
            json={
                "model": model,
                "messages": messages,
                "tools": tools,
                "stream": False,
                "options": {
                    "temperature": 0,
                    "seed": 7,
                    "num_predict": 250,
                    "num_ctx": 8192,
                },
            },
        )
        r.raise_for_status()
        message = r.json()["message"]
        calls = message.get("tool_calls", [])
        if len(calls) != 1:
            raise ValueError("one call required, got " + str(len(calls)))
        name = calls[0]["function"]["name"]
        args = calls[0]["function"]["arguments"]
        print(notice, name, args, flush=True)
        enforce(events, notice, name, args)
        result = await session.call_tool(name, args)
        if result.isError:
            raise ValueError("tool failure")
        output = result.structuredContent
        if not output:
            output = json.loads(result.content[0].text)
        if "error" in output:
            raise ValueError(output["error"])
        messages.extend(
            [
                message,
                {
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(output, sort_keys=True),
                },
            ]
        )
        events.append({"tool": name, "arguments": args, "output": output})
    return {"notice": notice, "question": question, "calls": events}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--model", default="qwen2.5:7b-instruct")
    parser.add_argument("--out", type=Path, default=Path("runs/agent.json"))
    opts = parser.parse_args()
    params = StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "tools_server.py")]
    )
    async with (
        stdio_client(params) as (r, w),
        ClientSession(r, w) as session,
        httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{opts.port}", timeout=120, trust_env=False
        ) as client,
    ):
        await session.initialize()
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.inputSchema,
                },
            }
            for t in (await session.list_tools()).tools
        ]
        assert {t["function"]["name"] for t in tools} == TOOLS
        tags = (await client.get("/api/tags")).json()["models"]
        version = next(t["digest"] for t in tags if t["name"] == opts.model)
        out = {
            "model": opts.model,
            "model_digest": version,
            "runtime": (await client.get("/api/version")).json()["version"],
            "method": "local Ollama tool calls over MCP stdio",
            "traces": [],
        }
        for notice in ("EC-017", "EC-024", "EC-031"):
            out["traces"].append(
                await run_one(session, client, tools, opts.model, notice)
            )
        opts.out.parent.mkdir(parents=True, exist_ok=True)
        opts.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
        print(
            "validated",
            sum(len(t["calls"]) for t in out["traces"]),
            "model-selected calls",
        )


if __name__ == "__main__":
    asyncio.run(main())
