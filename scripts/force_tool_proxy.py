#!/usr/bin/env python3
"""Force the agent's first model call of each question to be a skill-tool call.

opencode cannot name a tool to force: with EvoSkill's JSON answer format it always
sends tool_choice "required" (some tool, any tool), and plugins cannot override it.
This proxy sits between opencode and an OpenAI-compatible server (vLLM) and rewrites
one thing: on a chat-completions request that has no assistant message yet (the
question's first model turn) and whose tool list holds one of FORCE_TOOLS, it sets

    tool_choice = {"type": "function", "function": {"name": <that tool>}}

The model still writes the call's arguments (the skilltree query, or which skill to
load), and the tools themselves still let it continue without a skill. Every other
request passes through unchanged. On a forced response, vLLM's finish_reason "stop"
after the tool call is reported as "tool_calls" (opencode would otherwise end the
turn there); every other response passes through unchanged, streaming included.

With --max-calls N > 1, skilltree is also forced on the turn after a skilltree call that
returned a listing (entries to pick from, not a loaded skill), until the question has made
N skilltree calls, a skill is loaded, or a search finds nothing.

Usage: force_tool_proxy.py --upstream http://localhost:8000 --port 8001 [--log FILE]
       [--tools skilltree,skill]   (first one present in a request wins)
       [--max-calls 1]
Ready when GET /health on --port answers (forwarded to the upstream).
"""

from __future__ import annotations

import argparse
import http.client
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade",
       "proxy-authorization", "proxy-authenticate", "content-length", "host"}


FOLLOW_TOOL = "skilltree"  # the only tool whose results can need another call


def _text(content) -> str:
    """A message's content as text (string, or a list of {type: text} parts)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def _is_listing(result: str) -> bool:
    """A skilltree result that lists entries (so a further call is needed to load one)."""
    r = result.lstrip()
    return r.startswith("## Available Skills") or r.startswith("Closest match")


def decide(body: dict, force_tools: list[str], max_calls: int = 1) -> tuple[str | None, str | None]:
    """(tool to force, why) for this request, or (None, None) to leave it alone.

    first     no assistant message yet: force the first offered tool of force_tools.
    follow-up (max_calls > 1) the latest assistant turn called only skilltree, its last
              result was a listing (not a loaded skill, a no-match or an error), and the
              question has made fewer than max_calls skilltree calls: force skilltree
              again, so the model goes deeper or loads a listed skill.
    """
    msgs = body.get("messages")
    if not isinstance(msgs, list):
        return None, None
    offered = {t.get("function", {}).get("name") for t in body.get("tools") or [] if isinstance(t, dict)}
    assistants = [m for m in msgs if isinstance(m, dict) and m.get("role") == "assistant"]
    if not assistants:
        return next((name for name in force_tools if name in offered), None), ("first" if offered & set(force_tools) else None)
    if max_calls <= 1 or FOLLOW_TOOL not in offered:
        return None, None
    calls = [tc for m in assistants for tc in (m.get("tool_calls") or [])]
    n_tree = sum((tc.get("function") or {}).get("name") == FOLLOW_TOOL for tc in calls)
    if n_tree >= max_calls:
        return None, None
    last = assistants[-1]
    last_calls = last.get("tool_calls") or []
    if not last_calls or any((tc.get("function") or {}).get("name") != FOLLOW_TOOL for tc in last_calls):
        return None, None
    ids = {tc.get("id") for tc in last_calls}
    results = [_text(m.get("content")) for m in msgs
               if isinstance(m, dict) and m.get("role") == "tool" and m.get("tool_call_id") in ids]
    if results and _is_listing(results[-1]):
        return FOLLOW_TOOL, "follow-up"
    return None, None


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    upstream = urlsplit("http://localhost:8000")
    force_tools: list[str] = ["skilltree", "skill"]
    max_calls: int = 1
    log_path: str | None = None
    lock = threading.Lock()
    counts = {"forced": 0, "passed": 0}

    def log_message(self, fmt, *args):  # quiet: vLLM already logs every request
        pass

    def _record(self, entry: dict) -> None:
        with self.lock:
            self.counts["forced" if entry.get("forced") else "passed"] += 1
            if self.log_path:
                with open(self.log_path, "a") as f:
                    f.write(json.dumps(entry) + "\n")

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        entry: dict = {}
        if self.command == "POST" and self.path.rstrip("/").endswith("/chat/completions") and raw:
            try:
                body = json.loads(raw)
            except ValueError:
                body = None
            if isinstance(body, dict):
                name, why = decide(body, self.force_tools, self.max_calls)
                entry = {"t": round(time.time(), 3), "forced": name, "why": why,
                         "was": body.get("tool_choice"), "n_messages": len(body.get("messages") or [])}
                if name:
                    body["tool_choice"] = {"type": "function", "function": {"name": name}}
                    raw = json.dumps(body).encode()
                self._record(entry)

        conn_cls = http.client.HTTPSConnection if self.upstream.scheme == "https" else http.client.HTTPConnection
        conn = conn_cls(self.upstream.hostname, self.upstream.port, timeout=3600)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        if raw or self.command in ("POST", "PUT", "PATCH"):
            headers["Content-Length"] = str(len(raw))
        try:
            conn.request(self.command, self.path, body=raw or None, headers=headers)
            resp = conn.getresponse()
        except OSError as e:
            msg = json.dumps({"error": f"force_tool_proxy: upstream unreachable: {e}"}).encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        self.send_response(resp.status, resp.reason)
        for k, v in resp.getheaders():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        forced = bool(entry.get("forced"))
        try:
            if forced and resp.status == 200:
                self._relay_forced(resp)
            else:
                while True:
                    chunk = resp.read1(65536)
                    if not chunk:
                        break
                    self._send_chunk(chunk)
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True  # client went away (timeout/abort)
        finally:
            conn.close()

    def _send_chunk(self, data: bytes) -> None:
        if data:
            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
            self.wfile.flush()

    # vLLM ends a call made under a *named* tool_choice with finish_reason "stop", not
    # "tool_calls". opencode then treats the turn as the model's final reply (no tool
    # result, no structured answer -> StructuredOutputError). On forced responses only,
    # a "stop" that follows a tool call is reported as "tool_calls".
    @staticmethod
    def _fix_choice(choice: dict, saw_call: bool) -> bool:
        if choice.get("finish_reason") == "stop" and saw_call:
            choice["finish_reason"] = "tool_calls"
            return True
        return False

    def _relay_forced(self, resp) -> None:
        ctype = (resp.getheader("Content-Type") or "").lower()
        if "text/event-stream" not in ctype:  # non-streaming: one JSON body
            raw = resp.read()
            try:
                body = json.loads(raw)
                changed = False
                for ch in body.get("choices") or []:
                    msg = ch.get("message") or {}
                    changed |= self._fix_choice(ch, bool(msg.get("tool_calls")))
                if changed:
                    raw = json.dumps(body).encode()
            except ValueError:
                pass
            self._send_chunk(raw)
            return
        saw_call = False
        buf = b""
        while True:
            chunk = resp.read1(65536)
            if not chunk:
                break
            buf += chunk
            *lines, buf = buf.split(b"\n")
            out = []
            for line in lines:
                if line.startswith(b"data: ") and line[6:].strip() != b"[DONE]":
                    try:
                        ev = json.loads(line[6:])
                        changed = False
                        for ch in ev.get("choices") or []:
                            if (ch.get("delta") or {}).get("tool_calls"):
                                saw_call = True
                            changed |= self._fix_choice(ch, saw_call)
                        if changed:
                            line = b"data: " + json.dumps(ev).encode()
                    except ValueError:
                        pass
                out.append(line + b"\n")
            self._send_chunk(b"".join(out))
        self._send_chunk(buf)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", required=True, help="server root, e.g. http://localhost:8000 (a /v1 suffix is fine)")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--tools", default="skilltree,skill")
    ap.add_argument("--log", default=None, help="append one JSON line per chat request")
    ap.add_argument("--max-calls", type=int, default=1,
                    help="skilltree only: keep forcing it while its last result was a listing, "
                         "until a question has made this many skilltree calls (1 = first turn only)")
    a = ap.parse_args()
    up = a.upstream.rstrip("/")
    if up.endswith("/v1"):
        up = up[: -len("/v1")]
    Proxy.upstream = urlsplit(up)
    Proxy.force_tools = [t.strip() for t in a.tools.split(",") if t.strip()]
    Proxy.log_path = a.log
    Proxy.max_calls = max(1, a.max_calls)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Proxy)
    server.daemon_threads = True
    print(f"force_tool_proxy: 127.0.0.1:{a.port} -> {up}, forcing first call to one of {Proxy.force_tools}, skilltree up to {Proxy.max_calls} call(s)",
          file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    finally:
        print(f"force_tool_proxy: {Proxy.counts}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
