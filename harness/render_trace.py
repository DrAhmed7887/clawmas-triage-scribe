#!/usr/bin/env python3
"""Print the tool calls OpenClaw made in one session from an exported trajectory bundle.

Usage: render_trace.py <trajectory-export-dir>
Reads events.jsonl, keeps the 'transcript' source (the model's own tool calls and
the tool results it received), and prints them in order.
"""
import json
import sys
from pathlib import Path

MAX_RESULT = 1800


def clip(s, n):
    s = s.strip()
    return s if len(s) <= n else s[:n] + " ...[clipped %d chars]" % (len(s) - n)


def main():
    events = [json.loads(l) for l in (Path(sys.argv[1]) / "events.jsonl").read_text().splitlines() if l.strip()]
    calls = {}
    step = 0
    for e in events:
        if e.get("source") != "transcript":
            continue
        d = e.get("data") or {}
        if e["type"] == "tool.call":
            step += 1
            args = d.get("arguments") or {}
            shown = args.get("command") or json.dumps(args)
            calls[d.get("toolCallId")] = step
            print("[tool call %d] %s" % (step, d.get("name")))
            print("  $ " + clip(str(shown), 700).replace("\n", "\n    "))
        elif e["type"] == "tool.result":
            m = d.get("message") or {}
            text = "".join(c.get("text", "") for c in m.get("content", []) if isinstance(c, dict))
            print("[tool result %s] %s%s" % (calls.get(m.get("toolCallId"), "?"), m.get("toolName"), " (error)" if m.get("isError") else ""))
            print("  " + clip(text, MAX_RESULT).replace("\n", "\n  "))
    print("(%d tool calls total)" % step)


if __name__ == "__main__":
    main()
