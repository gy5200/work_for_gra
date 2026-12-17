import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
P = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\硕士学位论文_第二章已填入_扩充版.docx"
doc = Document(P)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
body = doc.element.body
children = list(body)

def ptext(el):
    return "".join(t.text or "" for t in el.iter(W + "t"))

def pstyle(el):
    ppr = el.find(W + "pPr")
    st = ppr.find(W + "pStyle") if ppr is not None else None
    return st.get(W + "val") if st is not None else None

start = None
for i, el in enumerate(children):
    if el.tag == W + "p" and pstyle(el) == "1" and "相关理论与关键技术" in ptext(el):
        start = i
        break
print("chapter2 H1 at child", start, "| text:", repr(ptext(children[start])))

caps, heads, pics, tbls, eqs = [], [], 0, 0, 0
for el in children[start:]:
    if el.tag == W + "p":
        st = pstyle(el)
        if st == "aa":
            caps.append(ptext(el))
        elif st in ("1", "2", "3"):
            heads.append((st, ptext(el)))
        if el.find(".//" + W + "drawing") is not None:
            pics += 1
        if el.find(".//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath") is not None:
            eqs += 1
    elif el.tag == W + "tbl":
        tbls += 1
        rows = el.findall(W + "tr")
        first = [ptext(tc) for tc in rows[0].findall(W + "tc")]
        print("TABLE", tbls, "rows:", len(rows), "cols:", len(first), "header:", first)

print("headings:", len(heads))
for st, t in heads:
    print("   H" + st, repr(t))
print("caption paragraphs:", len(caps))
for c in caps:
    print("   CAP", repr(c))
print("paragraphs with picture:", pics, "| paragraphs with math:", eqs)
