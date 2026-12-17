import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
p = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(p)
pars = doc.paragraphs

def show(i, limit=3000):
    print(f"===== para {i} =====")
    print(pars[i]._p.xml[:limit])
    print()

for i in [247, 248, 249, 250, 272, 276, 277]:
    show(i, 1800)

print("===== numbering numId 5 =====")
numbering = doc.part.numbering_part.element
for num in numbering.findall(qn("w:num")):
    if num.get(qn("w:numId")) == "5":
        print(num.xml)
        absid = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        for a in numbering.findall(qn("w:abstractNum")):
            if a.get(qn("w:abstractNumId")) == absid:
                for lvl in a.findall(qn("w:lvl"))[:4]:
                    print(lvl.xml[:1200])
print()

for i in [416, 417, 408, 409]:
    show(i, 2600)

print("===== tables overview =====")
body = doc.element.body
from docx.table import Table
for ti, tbl in enumerate(doc.tables):
    rows = len(tbl.rows)
    cols = len(tbl.columns)
    first = tbl.rows[0].cells[0].text[:30] if rows else ""
    print(ti, rows, "x", cols, "|", first)
print()
print("===== example table XML (find 5-col-ish) =====")
for ti, tbl in enumerate(doc.tables):
    if len(tbl.columns) >= 4:
        print("table", ti)
        print(tbl._tbl.xml[:4000])
        break
print()

for i in [529, 530, 534, 537, 571, 572, 573]:
    show(i, 1500)

print("===== TOC field check =====")
import re
xml = body.xml
idx = xml.find("TOC")
print("TOC instr found at", idx)
if idx > 0:
    print(xml[idx-400:idx+400])
print()
show(87, 1200)
show(88, 2000)

print("===== sectPr paragraph indices =====")
for i, par in enumerate(pars):
    pPr = par._p.pPr
    if pPr is not None and pPr.find(qn("w:sectPr")) is not None:
        print("sectPr at para", i, repr(par.text[:30]))
