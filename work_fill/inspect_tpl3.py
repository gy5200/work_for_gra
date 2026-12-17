import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from lxml import etree
TPL = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文模板\附件2 中国科学院大学学位论文word模板.docx"
doc = Document(TPL)
ps = doc.paragraphs

def clean(x):
    x = re.sub(r'xmlns:[a-z0-9]+="[^"]*"\s*', '', x)
    x = re.sub(r'\sw:rsid[A-Za-z]*="[^"]*"', '', x)
    x = re.sub(r'\sw14:[a-zA-Z]+="[^"]*"', '', x)
    return x

print("=== 333 图题 (Caption) full ===")
print(clean(etree.tostring(ps[333]._p, pretty_print=True, encoding="unicode")))
print("=== 386 表题 (Caption) full ===")
print(clean(etree.tostring(ps[386]._p, pretty_print=True, encoding="unicode"))[:2500])
print("=== 334 英文图题 full ===")
print(clean(etree.tostring(ps[334]._p, pretty_print=True, encoding="unicode")))
print("=== table 7 full ===")
print(clean(etree.tostring(doc.tables[7]._tbl, pretty_print=True, encoding="unicode"))[:4000])
