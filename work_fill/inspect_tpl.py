import sys
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn
TPL = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文模板\附件2 中国科学院大学学位论文word模板.docx"
doc = Document(TPL)
ps = doc.paragraphs
print("total paragraphs:", len(ps))
print("--- paragraphs 270..340 ---")
for i in range(270, min(341, len(ps))):
    p = ps[i]
    t = p.text.strip().replace("\n", " ")
    st = p.style.name if p.style is not None else "?"
    num = p._p.find(qn("w:pPr"))
    has_num = ""
    if num is not None and num.find(qn("w:numPr")) is not None:
        has_num = "[numPr]"
    print(i, "|", st, has_num, "|", t[:60])
print("--- tables in template:", len(doc.tables))
for i, tb in enumerate(doc.tables[:6]):
    print("table", i, "rows", len(tb.rows), "cols", len(tb.columns), "style", tb.style.name if tb.style else None)
    print("   first row:", [c.text.strip()[:20] for c in tb.rows[0].cells])
print("--- styles containing caption/table/figure ---")
for s in doc.styles:
    n = s.name
    if any(k in n.lower() for k in ("caption", "table", "figure", "图", "表")):
        print("style:", n, "|", s.type)
