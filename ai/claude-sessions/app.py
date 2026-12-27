#!/usr/bin/env python3
"""Web UI for browsing Claude Code and Copilot CLI sessions.
Usage: python3 app.py [--claude DIR] [--copilot DIR] [--port PORT]
  e.g. python3 app.py --claude ~/.claude/projects --copilot ~/.copilot/session-state"""
import argparse, json, os, glob, signal
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

CLAUDE_DIR = COPILOT_DIR = None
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
    s = dict(source="claude", id=os.path.basename(path)[:-6], project=os.path.basename(os.path.dirname(path)),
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
    return finish(s, path, st, models)


def finish(s, path, st, models):
    s["models"] = sorted(models)
    s["title"] = s["title"] or s["first_prompt"][:80] or s["id"]
    s["ublob"] = "\n".join(m["text"] for m in s["messages"] if m["human"]).lower() + "\n" + s["title"].lower()
    s["blob"] = "\n".join(m["text"] for m in s["messages"]).lower() + "\n" + s["title"].lower()
    _cache[path] = (st.st_mtime, s)
    return s


def load_copilot(path):
    st = os.stat(path)
    c = _cache.get(path)
    if c and c[0] == st.st_mtime:
        return c[1]
    sdir = os.path.dirname(path)
    s = dict(source="copilot", id=os.path.basename(sdir), project="", file=path, size=st.st_size,
             title="", first_prompt="", cwd="", branch="", start=None, end=None,
             user=0, assistant=0, tools=0, models=[], messages=[])
    try:  # flat key: value file
        with open(os.path.join(sdir, "workspace.yaml"), errors="replace") as fh:
            ws = dict(l.rstrip("\n").split(": ", 1) for l in fh if ": " in l)
        s["title"] = ws.get("name", "")
        s["cwd"] = ws.get("cwd", "")
        s["branch"] = ws.get("branch", "")
        s["project"] = ws.get("repository", "")
    except OSError:
        pass
    models = set()
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            t = d.get("type")
            ts = d.get("timestamp")
            data = d.get("data") or {}
            if t == "session.start":
                ctx = data.get("context") or {}
                s["cwd"] = s["cwd"] or ctx.get("cwd", "")
                s["branch"] = s["branch"] or ctx.get("branch", "")
                s["project"] = s["project"] or ctx.get("repository", "")
            if t not in ("user.message", "assistant.message"):
                continue
            if ts:
                s["start"] = min(s["start"], ts) if s["start"] else ts
                s["end"] = max(s["end"], ts) if s["end"] else ts
            text = data.get("content") or ""
            if t == "assistant.message":
                s["assistant"] += 1
                if data.get("model"):
                    models.add(data["model"])
                if text.strip():
                    s["messages"].append(dict(role="assistant", ts=ts, text=text, human=False))
                for tr in data.get("toolRequests") or []:
                    s["tools"] += 1
                    s["messages"].append(dict(role="assistant", ts=ts, human=False, text="[tool %s] %s" % (
                        tr.get("name"), json.dumps(tr.get("arguments"), ensure_ascii=False)[:2000])))
            else:
                s["user"] += 1
                if not s["first_prompt"] and text.strip():
                    s["first_prompt"] = text.strip()[:300]
                if text.strip():
                    s["messages"].append(dict(role="user", ts=ts, text=text, human=True))
    if not s["project"]:
        s["project"] = os.path.basename(s["cwd"].rstrip("/"))
    return finish(s, path, st, models)


def all_sessions():
    out = []
    if CLAUDE_DIR:
        out += [load(p) for p in glob.glob(os.path.join(CLAUDE_DIR, "*", "*.jsonl"))]
    if COPILOT_DIR:
        out += [load_copilot(p) for p in glob.glob(os.path.join(COPILOT_DIR, "*", "events.jsonl"))]
    return out


def summary(s, q=None, uo=False):
    r = {k: s[k] for k in ("source", "id", "project", "title", "first_prompt", "cwd", "branch", "start", "end",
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
        if g("source") and s["source"] != g("source"):
            continue
        if g("project") and g("project").lower() not in s["project"].lower():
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
                  branches=sorted({s["branch"] for s in ss if s["branch"] and
                                   (not g("project") or g("project").lower() in s["project"].lower())}),
                  models=sorted({m for s in ss for m in s["models"]}))
    return dict(total=len(res), sessions=res[:500], facets=facets)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        p = parse_qs(u.query)
        path = self.path.split("?")[0]
        body, ctype, code = b"not found", "text/plain", 404
        try:
            if path in ("/", "/index.html"):
                body, ctype, code = open(os.path.join(HERE, "index.html"), "rb").read(), "text/html", 200
            elif path == "/api/sessions":
                body, ctype, code = json.dumps(search(p)).encode(), "application/json", 200
            elif path.startswith("/api/session/"):
                sid = path.rsplit("/", 1)[1]
                for s in all_sessions():
                    if s["id"] == sid:
                        d = {k: v for k, v in s.items() if k not in ("blob", "file")}
                        body, ctype, code = json.dumps(d).encode(), "application/json", 200
                        break
        except Exception as e:
            body, ctype, code = json.dumps(dict(error=str(e))).encode(), "application/json", 500
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Browse Claude Code and Copilot CLI sessions")
    ap.add_argument("--claude", metavar="DIR", help="Claude projects folder (e.g. ~/.claude/projects)")
    ap.add_argument("--copilot", metavar="DIR", help="Copilot session-state folder (e.g. ~/.copilot/session-state)")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if not (a.claude or a.copilot):
        ap.error("specify at least one of --claude / --copilot")
    CLAUDE_DIR = os.path.expanduser(a.claude) if a.claude else None
    COPILOT_DIR = os.path.expanduser(a.copilot) if a.copilot else None
    for flag, d in (("--claude", CLAUDE_DIR), ("--copilot", COPILOT_DIR)):
        if not d:
            continue
        if not os.path.isdir(d):
            ap.error("%s: '%s' does not exist or is not a directory" % (flag, d))
        if not os.access(d, os.R_OK | os.X_OK):
            ap.error("%s: '%s' is not readable by this user (check permissions)" % (flag, d))
    print("http://127.0.0.1:%d" % a.port)
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    srv.daemon_threads = True
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        srv.server_close()
