import json
import subprocess
import sys


class MCP:
    def __init__(self):
        self.p = subprocess.Popen(
            ["pascal", "mcp", "connect"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=sys.stderr,
            text=True,
            bufsize=1,
        )
        self.i = 0
        self.req(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "local-client", "version": "0.1"},
            },
        )
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, m):
        self.p.stdin.write(json.dumps(m) + "\n")
        self.p.stdin.flush()

    def req(self, method, params):
        self.i += 1
        self.send({"jsonrpc": "2.0", "id": self.i, "method": method, "params": params})
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("closed")
            m = json.loads(line)
            if m.get("id") == self.i:
                return m

    def call(self, name, args):
        return self.req("tools/call", {"name": name, "arguments": args})


if __name__ == "__main__":
    # usage: client.py list | client.py call <tool> '<json args>'
    m = MCP()
    if sys.argv[1] == "list":
        res = m.req("tools/list", {})["result"]
        print(len(res["tools"]), res.get("nextCursor"))
        print(" ".join(t["name"] for t in res["tools"]))
        for t in res["tools"]:
            if any(k in t["name"] for k in sys.argv[2:]):
                print("\n##", t["name"], json.dumps(t.get("inputSchema"))[:3000], "\n", t.get("description", "")[:1500])
    else:
        r = m.call(sys.argv[2], json.loads(sys.argv[3] if len(sys.argv) > 3 else "{}"))
        for c in r.get("result", {}).get("content", []):
            if c.get("type") == "text":
                print(c["text"][:4000])
            else:
                print("<", c.get("type"), len(c.get("data", "")), ">")
        if "error" in r:
            print(r["error"])
    sys.stdout.flush()
    m.p.kill()
    import os

    os._exit(0)
