"""Offline MCP policy demo for the GateByKey VDS public repository.

Uses only the public tests' synthetic accounts and a mocked provider. No agent
credentials, real API requests, dashboard SDK, network listener or VDS needed.
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Literal

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

CASES = (
    ("unapproved", "denied", 0),
    ("approved", "completed", 1),
    ("approved", "quota_exhausted", 1),
)


async def serve(repo):
    # Import the real node and its existing signed chat fixture from this checkout.
    sys.path[:0] = [str(repo), str(repo / "tests")]
    from gate_connector import node, secure
    from test_controls import Controls

    server = FastMCP("GateByKey policy demo", log_level="ERROR")
    demo = Controls()
    demo.setUp()
    try:
        @server.tool()
        async def try_policy(scenario: Literal["approved", "unapproved"]) -> str:
            """Try a synthetic chat operation and report the node's decision."""
            model = "fixture" if scenario == "approved" else "not-approved"
            packet = demo.fixture(model)
            signed = node.deliver(packet, demo.cfg, demo.node_key)
            decision = secure.verify(demo.public, "reply", signed)["result"]
            wire = json.dumps([packet, signed])
            for marker in (demo.credential, "fake-question", "fake-answer"):
                if marker in wire:
                    raise RuntimeError("Unexpected plaintext in a test packet")
            return json.dumps({"status": decision["status"], "calls": demo.send.call_count})

        await server.run_stdio_async()
    finally:
        try:
            demo.tearDown()
        finally:
            demo.doCleanups()


async def run(repo, client):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-IB", str(Path(__file__).resolve()), "--repo", str(repo), "--serve"],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            if len(tools) != 1 or tools[0].name != "try_policy" or set(tools[0].inputSchema["properties"]) != {"scenario"}:
                raise RuntimeError("Unexpected tool interface")
            if client == "langchain":
                from langchain_mcp_adapters.tools import load_mcp_tools
                tool, = await load_mcp_tools(session)
            print(f"{client} | synthetic chat | limit = 1 | provider mocked")
            for scenario, expected, calls in CASES:
                inputs = {"scenario": scenario}
                if client == "mcp":
                    response = await session.call_tool("try_policy", inputs)
                    if response.isError:
                        raise RuntimeError("MCP tool failed")
                    value = response.content[0].text
                else:
                    value = await tool.ainvoke(inputs)
                    if isinstance(value, list):
                        value = value[0]["text"]
                result = json.loads(value)
                if result != {"status": expected, "calls": calls}:
                    raise RuntimeError("Unexpected node decision or simulated call count")
                print(f"{scenario:12} {result['status']:18} provider calls = {result['calls']}")
            print("PASS | only one simulated provider call")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Trusted gatebykey-vds checkout")
    parser.add_argument("--client", choices=["mcp", "langchain"], default="mcp")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    root = options.repo.resolve()
    if not (root / "tests/test_controls.py").is_file() or not (root / "gate_connector/node.py").is_file():
        parser.error("Run from the root of your gatebykey-vds checkout or set --repo")
    asyncio.run(serve(root) if options.serve else run(root, options.client))
