import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
P = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\硕士学位论文_第二章已填入_扩充版.docx"
doc = Document(P)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
body = doc.element.body
tbls = body.findall(W + "tbl")
drawings = body.findall(".//" + W + "drawing")
maths = body.findall(".//" + M + "oMath")
print("tables:", len(tbls), "| inline drawings:", len(drawings), "| oMath:", len(maths))

caps = []
for p in body.findall(W + "p"):
    ppr = p.find(W + "pPr")
    st = ppr.find(W + "pStyle") if ppr is not None else None
    if st is not None and st.get(W + "val") == "aa":
        caps.append("".join(p.itertext()))
print("caption-styled paragraphs:", len(caps))
for c in caps:
    print("   CAP:", repr(c[:70]))

# chapter 2 region
children = list(body)
start = None
for i, el in enumerate(children):
    if el.tag == W + "p" and "相关理论与关键技术" in "".join(el.itertext()):
        start = i
        break
print("chapter2 starts at body child", start, "of", len(children))
txt = []
for el in children[start:start + 12]:
    if el.tag == W + "p":
        txt.append("".join(el.itertext())[:60])
    elif el.tag == W + "tbl":
        txt.append("[TABLE]")
print("first elements:", txt)

# suspicious unconverted math in plain text runs
bad = []
for t in body.iter(W + "t"):
    s = t.text or ""
    if re.search(r"_[a-zA-Z]|\^|Σ|²|~n\d", s):
        bad.append(s[:50])
print("suspicious plain-text math runs:", len(bad))
for b in bad[:15]:
    print("   ?", repr(b))
