import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
p = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(p)

print("=== paragraphs 234..330 (all, incl empty) ===")
for i in range(234, 331):
    par = doc.paragraphs[i]
    st = par.style.name if par.style else "None"
    pPr = par._p.pPr
    sect = pPr is not None and pPr.find(qn("w:sectPr")) is not None
    brk = "PAGEBREAK" if par._p.findall(".//" + qn("w:br") + "[@" + qn("w:type") + "='page']") else ""
    numpr = pPr is not None and pPr.find(qn("w:numPr")) is not None
    print(i, "|", st, "| sect" if sect else "|", brk, "num" if numpr else "", "|", repr(par.text[:70]))

print()
print("=== heading styles ===")
for name in ["Heading 1", "Heading 2", "Heading 3", "Normal", "Caption"]:
    s = doc.styles[name]
    el = s.element
    print("---", name, "styleId=", s.style_id)
    import re
    xml = el.xml
    print(xml[:2200])
    print()
