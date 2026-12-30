"""Minimal MCP-style stdio JSON-RPC skeleton (no third-party deps).
Tools: run_command / status / log / stop. Forwards to local core.
Transport/auth hardening is future work; do not expose to public network.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config import load
from core import executor, logger

TOOLS = [
 {"name": "run_command", "description": "Run one command through guardrails; dangerous commands return a pending_id for user approval (approval cannot be passed in)", "inputSchema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
 {"name": "approve_pending", "description": "Execute a pending item the user approved in the panel, by its id", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
 {"name": "reject_pending", "description": "Reject a pending item by its id", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
 {"name": "status", "description": "Device/core status", "inputSchema": {"type": "object", "properties": {}}},
 {"name": "log", "description": "Recent audit log entries", "inputSchema": {"type": "object", "properties": {"n": {"type": "integer"}}}},
 {"name": "stop", "description": "Emergency stop: kill running process and lock", "inputSchema": {"type": "object", "properties": {}}},
]

def call(name, args):
    cfg = load()
    if name == "run_command": return executor.run(args["command"], cfg)
    if name == "approve_pending": return executor.approve_pending(args["id"], cfg)
    if name == "reject_pending": return executor.reject_pending(args["id"])
    if name == "status": return {"workspace": cfg.workspace, "read_only": cfg.read_only, "paired": cfg.paired, "unlock_active": executor.unlock_active()}
    if name == "log": return {"entries": logger.read_all()[-int(args.get("n", 20)):]}
    if name == "stop": return executor.stop()
    raise ValueError(f"unknown tool {name}")

def main():
    for line in sys.stdin:
        if not line.strip(): continue
        req = json.loads(line); method = req.get("method"); rid = req.get("id")
        try:
            if method == "tools/list": result = {"tools": TOOLS}
            elif method == "tools/call":
                p = req.get("params", {}); result = {"content": [{"type": "text", "text": json.dumps(call(p["name"], p.get("arguments", {})), ensure_ascii=False)}]}
            elif method == "initialize": result = {"protocolVersion": "2024-11-05", "serverInfo": {"name": "xdbridge", "version": "0.1.0"}, "capabilities": {"tools": {}}}
            else: result = {}
            print(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}, ensure_ascii=False), flush=True)
        except Exception as e:
            print(json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": str(e)}}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
