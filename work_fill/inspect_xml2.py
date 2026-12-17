import sys
from pathlib import Path
from lxml import etree

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
p = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(p)
pars = doc.paragraphs

def xs(el, limit=2500):
    s = etree.tostring(el, encoding="unicode")
    # strip namespace noise for readability
    import re
    s = re.sub(r' xmlns:\w+="[^"]*"', "", s)
    return s[:limit]

def show(i, limit=2500):
    print(f"===== para {i} =====")
    print(xs(pars[i]._p, limit))
    print()

print("===== numbering =====")
numbering = doc.part.numbering_part.element
for num in numbering.findall(qn("w:num")):
    nid = num.get(qn("w:numId"))
    if nid in ("5", "24"):
        print(xs(num, 600))
for a in numbering.findall(qn("w:abstractNum")):
    aid = a.get(qn("w:abstractNumId"))
    if aid == "6":
        for lvl in a.findall(qn("w:lvl"))[:4]:
            print(xs(lvl, 1100))
print()

for i in [416, 417, 408, 409]:
    show(i, 2600)

print("===== tables overview =====")
for ti, tbl in enumerate(doc.tables):
    rows = len(tbl.rows)
    cols = len(tbl.columns)
    first = tbl.rows[0].cells[0].text[:30] if rows else ""
    print(ti, rows, "x", cols, "|", first)
print()

print("===== reference paras =====")
for i in [529, 530, 534, 537, 570, 571, 572, 573]:
    show(i, 1400)

print("===== TOC field check =====")
xml = etree.tostring(doc.element.body, encoding="unicode")
idx = xml.find("TOC")
print("TOC instr found at", idx)
if idx > 0:
    print(xml[idx-300:idx+300])
print()
show(87, 900)
show(88, 1800)

print("===== sectPr paragraph indices =====")
for i, par in enumerate(pars):
    pPr = par._p.pPr
    if pPr is not None and pPr.find(qn("w:sectPr")) is not None:
        print("sectPr at para", i, repr(par.text[:30]))

print("===== H2 numPr overrides across doc =====")
for i, par in enumerate(pars):
    if par.style is not None and par.style.name == "Heading 2":
        pPr = par._p.pPr
        npr = pPr.find(qn("w:numPr")) if pPr is not None else None
        if npr is not None:
            nid = npr.find(qn("w:numId"))
            ilvl = npr.find(qn("w:ilvl"))
            print(i, "numId", nid.get(qn("w:val")) if nid is not None else None,
                  "ilvl", ilvl.get(qn("w:val")) if ilvl is not None else None,
                  repr(par.text[:20]))
