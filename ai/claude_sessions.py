# this is CLI-only
# for a web version, see claude-sessions/

import json, glob, os, datetime

rows = []
for f in glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl")):
    first = cwd = branch = None
    with open(f, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try: d = json.loads(line)
            except Exception: continue
            cwd = cwd or d.get("cwd"); branch = branch or d.get("gitBranch")
            if first is None and d.get("type") == "user":
                c = d.get("message", {}).get("content")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                if isinstance(c, str) and c.strip() and not c.lstrip().startswith("<"):
                    first = c.strip().replace("\n", " ")
            if first and cwd: break
    rows.append((os.path.getmtime(f), os.path.basename(f)[:-6], cwd or "?", branch or "", (first or "")[:60]))

for m, sid, cwd, br, msg in sorted(rows, reverse=True):
    print(f"{datetime.datetime.fromtimestamp(m):%Y-%m-%d %H:%M}  {sid}  {cwd}  [{br}]  {msg}")
