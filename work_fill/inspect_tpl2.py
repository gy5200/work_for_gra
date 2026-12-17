import sys
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn
from lxml import etree
TPL = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文模板\附件2 中国科学院大学学位论文word模板.docx"
doc = Document(TPL)
ps = doc.paragraphs

def dump_p(i):
    p = ps[i]
    print("=== paragraph", i, "style:", p.style.name, "text:", repr(p.text[:70]))
    x = etree.tostring(p._p, pretty_print=True, encoding="unicode")
    print(x[:1800])

for i in (333, 334, 335):
    dump_p(i)

print("=== Caption style ===")
st = doc.styles["Caption"]
print(etree.tostring(st.element, pretty_print=True, encoding="unicode")[:1500])

print("=== tables 4..11 ===")
for i, tb in enumerate(doc.tables):
    if i < 4: continue
    print("--- table", i, "rows", len(tb.rows), "cols", len(tb.columns), "style", tb.style.name if tb.style else None)
    print("   row0:", [c.text.strip()[:24] for c in tb.rows[0].cells])
    if len(tb.rows) > 1:
        print("   row1:", [c.text.strip()[:24] for c in tb.rows[1].cells])
    x = etree.tostring(tb._tbl, pretty_print=True, encoding="unicode")
    import re
    m = re.search(r"<w:tblBorders>.*?</w:tblBorders>", x, re.S)
    print("   tblBorders:", (m.group(0)[:600] if m else "none"))
    m2 = re.search(r"<w:tblPr>.*?</w:tblPr>", x, re.S)
    print("   tblPr:", (m2.group(0)[:400] if m2 else "none"))

print("=== paragraphs around table examples (search 表题) ===")
for i, p in enumerate(ps):
    t = p.text.strip()
    if t.startswith("表") and len(t) < 40:
        print(i, "|", p.style.name, "|", t)
