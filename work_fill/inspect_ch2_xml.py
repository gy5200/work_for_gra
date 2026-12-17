# -*- coding: utf-8 -*-
"""Dump raw XML of key template paragraphs + numbering definitions."""
import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
from docx import Document
from lxml import etree

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
TPL = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
doc = Document(str(TPL))
pars = doc.paragraphs

def clean(el):
    s = etree.tostring(el, encoding="unicode")
    s = re.sub(r' xmlns:\w+="[^"]*"', "", s)
    s = re.sub(r' w14:\w+="[^"]*"', "", s)
    s = re.sub(r' w:rsid\w*="[^"]*"', "", s)
    return s

out = []
for i in [276, 277, 278, 279, 280, 284, 301, 302, 310, 324, 428, 429, 430]:
    out.append("===== para %d =====" % i)
    out.append(clean(pars[i]._p))

# numbering definitions
num_part = doc.part.numbering_part.element
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
out.append("===== numbering: num -> abstractNumId =====")
for num in num_part.findall(W + "num"):
    nid = num.get(W + "numId")
    a = num.find(W + "abstractNumId")
    out.append("numId=%s -> abstract=%s" % (nid, a.get(W + "val") if a is not None else "?"))
out.append("===== abstractNums (levels 0-2 only) =====")
for an in num_part.findall(W + "abstractNum"):
    aid = an.get(W + "abstractNumId")
    lvls = []
    for lvl in an.findall(W + "lvl"):
        ilvl = lvl.get(W + "ilvl")
        if ilvl not in ("0", "1", "2"):
            continue
        fmt = lvl.find(W + "numFmt")
        txt = lvl.find(W + "lvlText")
        st = lvl.find(W + "pStyle")
        lvls.append("  lvl%s fmt=%s text=%s pStyle=%s" % (
            ilvl,
            fmt.get(W + "val") if fmt is not None else "-",
            txt.get(W + "val") if txt is not None else "-",
            st.get(W + "val") if st is not None else "-"))
    out.append("abstract=%s" % aid)
    out.extend(lvls)

# heading styles numbering link
styles_el = doc.styles.element
out.append("===== styles 1/2/3/4 =====")
for st in styles_el.findall(W + "style"):
    sid = st.get(W + "styleId")
    if sid in ("1", "2", "3", "4"):
        out.append(clean(st))

dst = ROOT / "work_fill" / "ch2_xml_report.txt"
dst.write_text("\n".join(out), encoding="utf-8")
print("saved:", dst, "lines:", len(out))
