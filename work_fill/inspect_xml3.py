import sys, re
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
    return re.sub(r' xmlns:\w+="[^"]*"', "", s)[:limit]

print("===== numId 1 and 25 =====")
numbering = doc.part.numbering_part.element
for num in numbering.findall(qn("w:num")):
    if num.get(qn("w:numId")) in ("1", "25"):
        print(xs(num, 900))
for a in numbering.findall(qn("w:abstractNum")):
    aid = a.get(qn("w:abstractNumId"))
    # find abstract for numId 1
    if aid in ("0", "1", "2", "3"):
        lvls = a.findall(qn("w:lvl"))
        if lvls:
            print("abstract", aid, xs(lvls[0], 700))
print()

print("===== H3 numPr across doc =====")
for i, par in enumerate(pars):
    if par.style is not None and par.style.name == "Heading 3":
        pPr = par._p.pPr
        npr = pPr.find(qn("w:numPr")) if pPr is not None else None
        if npr is not None:
            nid = npr.find(qn("w:numId"))
            ilvl = npr.find(qn("w:ilvl"))
            print(i, "numId", nid.get(qn("w:val")) if nid is not None else None,
                  "ilvl", ilvl.get(qn("w:val")) if ilvl is not None else None,
                  repr(par.text[:25]))
        else:
            print(i, "style-only", repr(par.text[:25]))
print()

print("===== para 327 (real body) pPr =====")
print(xs(pars[327]._p.pPr, 800))
print("===== para 53 pPr =====")
print(xs(pars[53]._p.pPr, 800))
print()

print("===== numId 1 usage =====")
for i, par in enumerate(pars):
    pPr = par._p.pPr
    if pPr is None:
        continue
    npr = pPr.find(qn("w:numPr"))
    if npr is not None:
        nid = npr.find(qn("w:numId"))
        if nid is not None and nid.get(qn("w:val")) == "1":
            print(i, repr(par.text[:40]))
print()

print("===== figure/table TOC fields =====")
xml = etree.tostring(doc.element.body, encoding="unicode")
for m in re.finditer(r"instrText[^>]*>([^<]*TOC[^<]*)<", xml):
    print(repr(m.group(1)))
print()
print("===== para 228 (table of figures entry) =====")
print(xs(pars[228]._p, 1600))
print()
print("===== example table 4 XML =====")
print(xs(doc.tables[4]._tbl, 3500))
