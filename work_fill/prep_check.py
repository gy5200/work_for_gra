import sys, re, shutil
from pathlib import Path
from lxml import etree

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
p = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(p)
pars = doc.paragraphs

def xs(el, limit=1200):
    return re.sub(r' xmlns:\w+="[^"]*"', "", etree.tostring(el, encoding="unicode"))[:limit]

n = doc.part.numbering_part.element
for a in n.findall(qn("w:abstractNum")):
    if a.get(qn("w:abstractNumId")) == "7":
        print("abstract7 lvl0:", xs(a.findall(qn("w:lvl"))[0], 900))

print("\nbookmarks in paras 530..570:")
for i in range(530, 571):
    for bm in pars[i]._p.findall(qn("w:bookmarkStart")):
        print(i, bm.get(qn("w:name")))

print("\nbookmarks in paras 248..275:")
for i in range(248, 276):
    names = [bm.get(qn("w:name")) for bm in pars[i]._p.findall(qn("w:bookmarkStart"))]
    if names:
        print(i, names)

print("\nmax bookmark id:")
ids = [int(b.get(qn("w:id"))) for b in doc.element.body.iter(qn("w:bookmarkStart"))]
print(max(ids))

print("\nsoffice:", shutil.which("soffice"))
for cand in [r"C:\Program Files\LibreOffice\program\soffice.exe",
             r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]:
    print(cand, Path(cand).exists())
