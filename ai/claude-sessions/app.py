#!/usr/bin/env python3
"""Web UI for browsing Claude Code sessions. Usage: python3 app.py [port]"""
import json, os, sys, glob, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

ROOT = os.path.expanduser("~/.claude/projects")
HERE = os.path.dirname(os.path.abspath(__file__))
_cache = {}  # path -> (mtime, session)


def blocks_text(content, with_tools=True):
    if isinstance(content, str):
        return content
    out = []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        if t == "text":
            out.append(b.get("text", ""))
        elif with_tools and t == "tool_use":
            out.append("[tool %s] %s" % (b.get("name"), json.dumps(b.get("input"), ensure_ascii=False)[:2000]))
        elif with_tools and t == "tool_result":
            c = b.get("content")
            out.append(blocks_text(c, False) if not isinstance(c, str) else c)
    return "\n".join(out)


def load(path):
    st = os.stat(path)
    c = _cache.get(path)
    if c and c[0] == st.st_mtime:
        return c[1]
    s = dict(id=os.path.basename(path)[:-6], project=os.path.basename(os.path.dirname(path)),
             file=path, size=st.st_size, title="", first_prompt="", cwd="", branch="",
             start=None, end=None, user=0, assistant=0, tools=0, models=[], messages=[])
    models = set()
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            t = d.get("type")
            ts = d.get("timestamp")
            if t == "ai-title":
                s["title"] = d.get("aiTitle") or d.get("title") or s["title"]
            if t not in ("user", "assistant") or d.get("isMeta"):
                continue
            if ts:
                s["start"] = min(s["start"], ts) if s["start"] else ts
                s["end"] = max(s["end"], ts) if s["end"] else ts
            s["cwd"] = s["cwd"] or d.get("cwd", "")
            s["branch"] = s["branch"] or d.get("gitBranch", "")
            m = d.get("message") or {}
            content = m.get("content")
            text = blocks_text(content)
            is_human = False
            if t == "assistant":
                s["assistant"] += 1
                if m.get("model"):
                    models.add(m["model"])
                if isinstance(content, list):
                    s["tools"] += sum(1 for b in content if isinstance(b, dict) and b.get("type") == "tool_use")
            else:
                is_human = isinstance(content, str) or any(
                    isinstance(b, dict) and b.get("type") == "text" for b in content or [])
                if is_human:
                    s["user"] += 1
                    if not s["first_prompt"] and text.strip():
                        s["first_prompt"] = text.strip()[:300]
            if text.strip():
                s["messages"].append(dict(role=t, ts=ts, text=text, human=t == "user" and is_human))
    s["models"] = sorted(models)
    s["title"] = s["title"] or s["first_prompt"][:80] or s["id"]
    s["ublob"] = "\n".join(m["text"] for m in s["messages"] if m["human"]).lower() + "\n" + s["title"].lower()
    s["blob"] = "\n".join(m["text"] for m in s["messages"]).lower() + "\n" + s["title"].lower()
    _cache[path] = (st.st_mtime, s)
    return s


def all_sessions():
    return [load(p) for p in glob.glob(os.path.join(ROOT, "*", "*.jsonl"))]


def summary(s, q=None, uo=False):
    r = {k: s[k] for k in ("id", "project", "title", "first_prompt", "cwd", "branch", "start", "end",
                           "user", "assistant", "tools", "models", "size")}
    if q:
        blob = s["ublob"] if uo else s["blob"]
        i = blob.find(q)
        if i >= 0:
            full = "\n".join(m["text"] for m in s["messages"] if m["human"] or not uo)
            a = max(0, i - 80)
            r["snippet"] = full[a:i + len(q) + 160].replace("\n", " ")
            r["hits"] = blob.count(q)
    return r


def search(p):
    g = lambda k: (p.get(k) or [""])[0]
    q = g("q").strip().lower()
    res = []
    uo = g("user_only") == "1"
    for s in all_sessions():
        if g("project") and s["project"] != g("project"):
            continue
        if g("branch") and s["branch"] != g("branch"):
            continue
        if g("model") and g("model") not in s["models"]:
            continue
        if g("from") and (s["end"] or "")[:10] < g("from"):
            continue
        if g("to") and (s["start"] or "")[:10] > g("to"):
            continue
        if g("min_msgs") and s["user"] + s["assistant"] < int(g("min_msgs")):
            continue
        if uo and not s["user"]:
            continue
        if q and q not in (s["ublob"] if uo else s["blob"]):
            continue
        res.append(summary(s, q, uo))
    key = g("sort") or "end"
    if key == "relevance" and q:
        res.sort(key=lambda r: -r.get("hits", 0))
    else:
        k = {"end": "end", "start": "start", "title": "title", "project": "project",
             "messages": None, "size": "size", "tools": "tools"}.get(key, "end")
        f = (lambda r: r["user"] + r["assistant"]) if k is None else (lambda r: r[k] or "")
        if key == "title":
            f = lambda r: r["title"].lower()
        res.sort(key=f, reverse=g("order") != "asc")
    ss = all_sessions()
    facets = dict(projects=sorted({s["project"] for s in ss}),
                  branches=sorted({s["branch"] for s in ss if s["branch"]}),
                  models=sorted({m for s in ss for m in s["models"]}))
    return dict(total=len(res), sessions=res[:500], facets=facets)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json", code=200):
        if not isinstance(body, bytes):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        p = parse_qs(u.query)
        try:
            if u.path == "/":
                return self.send(open(os.path.join(HERE, "index.html")).read(), "text/html")
            if u.path == "/api/sessions":
                return self.send(json.dumps(search(p)))
            if u.path.startswith("/api/session/"):
                sid = u.path.rsplit("/", 1)[1]
                for s in all_sessions():
                    if s["id"] == sid:
                        d = {k: v for k, v in s.items() if k not in ("blob", "file")}
                        return self.send(json.dumps(d))
            return self.send("not found", "text/plain", 404)
        except Exception as e:
            return self.send(json.dumps(dict(error=str(e))), code=500)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print("http://127.0.0.1:%d" % port)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
