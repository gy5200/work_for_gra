# -*- coding: utf-8 -*-
"""List candidate inline-math spans from chapter-2 markdown for an explicit map."""
import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

MD = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\01_第二章_相关理论与关键技术.md")
text = MD.read_text(encoding="utf-8")

# ASCII-ish runs (letters/digits/math punct/space), bounded by CJK or other chars
run_re = re.compile(r"[A-Za-z0-9_^=+\-·()/.,~ ]+")
seen = {}
for m in run_re.finditer(text):
    s = m.group().strip()
    if not s:
        continue
    has_trigger = any(c in s for c in "_^=·")
    single = len(s) == 1 and s.isalpha()
    if has_trigger or single:
        seen.setdefault(s, 0)
        seen[s] += 1

for s, c in sorted(seen.items(), key=lambda kv: (-len(kv[0]), kv[0])):
    print("%3d  | %s" % (c, s))
