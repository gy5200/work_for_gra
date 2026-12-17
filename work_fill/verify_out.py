# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from docx import Document
from docx.oxml.ns import qn

OUT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\硕士学位论文_绪论已填入.docx")
doc = Document(str(OUT))
pars = doc.paragraphs

# locate chapter1 H1 and chapter2 H1
idx = [i for i, p in enumerate(pars) if p.style and p.style.name == "Heading 1"]
print("H1 indices/text:")
for i in idx:
    print(" ", i, repr(pars[i].text))

start = next(i for i in idx if pars[i].text.strip() == "绪论")
end = next(i for i in idx if i > start)
print("chapter1 range:", start, end)
for i in range(start, min(end + 1, start + 70)):
    p = pars[i]
    pPr = p._p.find(qn("w:pPr"))
    num = ""
    if pPr is not None:
        npr = pPr.find(qn("w:numPr"))
        if npr is not None:
            ilvl = npr.find(qn("w:ilvl"))
            nid = npr.find(qn("w:numId"))
            num = "num(ilvl=%s,id=%s)" % (
                ilvl.get(qn("w:val")) if ilvl is not None else "-",
                nid.get(qn("w:val")) if nid is not None else "-")
    sup = sum(1 for r in p.runs if r.font.superscript)
    txt = p.text[:60].replace("\n", " ")
    print("%4d %-12s %-22s sup=%d | %s" % (i, p.style.name if p.style else "?", num, sup, txt))

print("tables:", len(doc.tables))
t = doc.tables[4] if len(doc.tables) > 4 else doc.tables[-1]
# find our table by header text
for ti, tb in enumerate(doc.tables):
    if tb.rows and "方法" in tb.rows[0].cells[0].text:
        print("our table index:", ti, "rows:", len(tb.rows), "cols:", len(tb.columns))
        for r in tb.rows:
            print("  |", " | ".join(c.text for c in r.cells))

# references section
ref_i = next(i for i in idx if pars[i].text.strip() == "参考文献")
print("references H1 at", ref_i)
for i in range(ref_i + 1, ref_i + 18):
    p = pars[i]
    pPr = p._p.find(qn("w:pPr"))
    num = ""
    if pPr is not None:
        npr = pPr.find(qn("w:numPr"))
        if npr is not None:
            nid = npr.find(qn("w:numId"))
            num = "numId=" + (nid.get(qn("w:val")) if nid is not None else "-")
    print("%4d %-10s %-10s | %s" % (i, p.style.name if p.style else "?", num, p.text[:70]))
