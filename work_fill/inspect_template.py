import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
p = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(p)
print("=== paragraphs:", len(doc.paragraphs))
for i, par in enumerate(doc.paragraphs):
    t = par.text.strip()
    st = par.style.name if par.style else "None"
    if t:
        print(i, "|", st, "|", t[:90])
print("=== tables:", len(doc.tables))
print("=== sections:", len(doc.sections))
for i, s in enumerate(doc.sections):
    print("section", i, "start_type", s.start_type, "page", s.page_width, s.page_height,
          "margins", s.top_margin, s.bottom_margin, s.left_margin, s.right_margin)
