# -*- coding: utf-8 -*-
"""Dump template paragraph map (style/numbering/math) to locate chapter 2."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
TPL = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(str(TPL))
pars = doc.paragraphs

lines = []
for i, p in enumerate(pars):
    pPr = p._p.find(qn("w:pPr"))
    num = ""
    if pPr is not None:
        npr = pPr.find(qn("w:numPr"))
        if npr is not None:
            ilvl = npr.find(qn("w:ilvl"))
            nid = npr.find(qn("w:numId"))
            num = "num(%s,%s)" % (
                ilvl.get(qn("w:val")) if ilvl is not None else "-",
                nid.get(qn("w:val")) if nid is not None else "-")
    style = p.style.name if p.style else "?"
    txt = p.text[:60].replace("\n", " ")
    math = "MATH" if p._p.findall(".//" + qn("m:oMath")) else ""
    lines.append("%4d %-16s %-13s %-4s | %s" % (i, style, num, math, txt))

out = ROOT / "work_fill" / "tpl_dump.txt"
out.write_text("\n".join(lines), encoding="utf-8")
print("total paragraphs:", len(pars), "-> saved", out)

# H1/H2 skeleton
for i, p in enumerate(pars):
    if p.style is not None and p.style.name in ("Heading 1", "Heading 2"):
        pPr = p._p.find(qn("w:pPr"))
        num = ""
        if pPr is not None:
            npr = pPr.find(qn("w:numPr"))
            if npr is not None:
                nid = npr.find(qn("w:numId"))
                num = "numId=" + (nid.get(qn("w:val")) if nid is not None else "-")
        print("%4d %-10s %-10s | %s" % (i, p.style.name, num, p.text.strip()[:50]))

# math paragraphs
print("---- paragraphs containing oMath ----")
for i, p in enumerate(pars):
    if p._p.findall(".//" + qn("m:oMath")):
        print(i, p.style.name if p.style else "?", "|", p.text[:70])
