"""Unprivileged MCP trigger. Requires only mcp, no SDK, project, secret or network access."""

import argparse
import asyncio
import json
import logging
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from channel import read, write

TOOL = "gatebykey_migrate"
STATES = {
    "armed",
    "running",
    "migrated",
    "expired",
    "check_probe",
    "check_grant",
    "review_required",
    "check_deployment",
}


def status(slot):
    try:
        raw = json.loads(read(slot / "status.json", 512))
        state = raw["state"]
        if (
            state == "migrated"
            and type(raw["files"]) is int
            and type(raw["calls"]) is int
            and (
                1 <= raw["files"] <= 64
                and 1 <= raw["calls"] <= 65536
                and type(raw["source_retained"]) is bool
            )
        ):
            return dict(
                state="migrated",
                files=raw["files"],
                calls=raw["calls"],
                source_retained=raw["source_retained"],
            )
        if state in STATES and state != "migrated":
            return {"state": state}
    except Exception:
        pass
    return {"state": "not_armed"}


async def trigger(slot, seconds=75):
    current = status(slot)
    if current["state"] == "armed":
        try:
            write(slot / "start", b"migrate-v1", 0o644, new=True)
        except FileExistsError:
            pass
        except Exception:
            return {"state": "slot_error"}
    end = time.monotonic() + seconds
    while current["state"] in ("armed", "running"):
        if time.monotonic() >= end:
            return {"state": "pending"}
        await asyncio.sleep(0.4)
        current = status(slot)
    return current


def fragment(slot, client):
    params = {"command": sys.executable, "args": ["-IB", str(Path(__file__).resolve()), "--slot", str(slot)]}
    if client == "codex":
        return (
            "[mcp_servers.gbk_migration]\ncommand = "
            + json.dumps(params["command"], ensure_ascii=False)
            + "\nargs = "
            + json.dumps(params["args"], ensure_ascii=False)
            + '\nrequired = true\nstartup_timeout_sec = 30\ntool_timeout_sec = 105\nenabled_tools = ["gatebykey_migrate"]'
        )
    if client == "openclaw":
        params.update(connectionTimeoutMs=25000, requestTimeoutMs=105000, toolFilter={"include": [TOOL]})
        data = {"mcp": {"servers": {"gbk_migration": params}}}
    else:
        data = {"mcpServers": {"gbk_migration": params}}
    return json.dumps(data, indent=2, ensure_ascii=False)


async def serve(slot):
    from mcp import types
    from mcp.server import Server
    from mcp.server.stdio import stdio_server

    server = Server("gbk_migration")

    @server.list_tools()
    async def tools():
        return [
            types.Tool(
                name=TOOL,
                description=(
                    "Migrate the owner-approved Python chat deployment to GateByKey. Call once only on explicit migration "
                    "request. No parameters. Never read or request keys, .env, source or logs. May consume one model call. "
                    "Existing runs return their status. Report the exact status without disclosing paths or secrets."
                ),
                inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
            )
        ]

    @server.call_tool(validate_input=False)
    async def call(name, args):
        result = await trigger(slot) if name == TOOL and args == {} else {"state": "invalid_request"}
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result))],
            isError=result["state"] not in {"migrated", "pending"},
        )

    async with stdio_server() as (r, w):
        await server.run(r, w, server.create_initialization_options())


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--slot", required=True, type=Path)
    p.add_argument("--client", choices=("claude", "codex", "openclaw"))
    opts = p.parse_args()
    if not opts.slot.is_absolute():
        sys.exit("Use an absolute control directory.")
    if opts.client:
        print(fragment(opts.slot, opts.client))
    else:
        asyncio.run(serve(opts.slot))
