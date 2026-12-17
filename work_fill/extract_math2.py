import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
MD = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\01_第二章_相关理论与关键技术.md")
lines = MD.read_text(encoding="utf-8").splitlines()
body = []
in_table = False
for ln in lines:
    s = ln.strip()
    if s.startswith("|"):
        in_table = True
        continue
    if in_table and not s.startswith("|"):
        in_table = False
    if s.startswith("!["):
        continue
    body.append(s)
text = "\n".join(body)
run_re = re.compile(r"[A-Za-z0-9_^=+\-·()/.,~∨∧≥≤²³* ]+")
seen = {}
for m in run_re.finditer(text):
    s = m.group().strip()
    if not s:
        continue
    has_trigger = any(c in s for c in "_^=·∨∧≥≤²")
    single = len(s) == 1 and s.isalpha()
    greek = len(s) == 1 and "\u0370" <= s <= "\u03ff"
    if has_trigger or single or greek:
        seen.setdefault(s, 0)
        seen[s] += 1
for s, c in sorted(seen.items(), key=lambda kv: (-len(kv[0]), kv[0])):
    print("%3d  | %s" % (c, s))
