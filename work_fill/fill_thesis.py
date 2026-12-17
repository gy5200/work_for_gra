# -*- coding: utf-8 -*-
"""Fill chapter 1 (绪论) + references from markdown into the UCAS thesis template.

Preserves the template's own styles/numbering:
- H1 kept as-is (第1章 绪论, auto-numbered, two leading spaces in text).
- H2: pStyle 2 + direct numPr ilvl=1 numId=24 (chapter-1 instance).
- H3: pStyle 3 (style-linked numbering).
- Body: Normal + firstLine=480, citations [n] as superscript.
- Table: three-line table mirroring template example, 10.5pt cells.
- Captions: STYLEREF 1 \s + SEQ 表 fields (cached 1-1) + English caption.
- References: numId 1 ([%1] auto number) + hanging indent, replacing examples.
"""
import sys, re, copy
from pathlib import Path
from lxml import etree

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
TPL = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
MD = ROOT / "毕业论文" / "1-绪论" / "01_第一章_绪论.md"
OUT = ROOT / "毕业论文" / "硕士学位论文_绪论已填入.docx"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
def w(tag):
    return qn("w:" + tag)

doc = Document(str(TPL))
body = doc.element.body
pars = doc.paragraphs

# ---- donors (deep-copied for formatting fidelity) ----
donor_h2 = pars[248]._p          # Heading 2 with numId 24
donor_h3 = pars[250]._p          # Heading 3 style-only
donor_body = pars[327]._p        # real Normal body paragraph
donor_cap_cn = pars[416]._p      # 表3-4 caption with fields
donor_cap_en = pars[417]._p      # Table 3-4 english caption
donor_ref = pars[537]._p         # reference entry with numId 1

BM_ID = [200]
def next_bm():
    BM_ID[0] += 1
    return BM_ID[0]

def strip_runs(p):
    for r in list(p):
        if r.tag in (w("r"), w("hyperlink"), w("fldSimple")):
            p.remove(r)
    # remove existing bookmarks too
    for bm in list(p):
        if bm.tag in (w("bookmarkStart"), w("bookmarkEnd")):
            p.remove(bm)

def add_bookmark(p, name):
    bid = next_bm()
    bs = OxmlElement("w:bookmarkStart"); bs.set(w("id"), str(bid)); bs.set(w("name"), name)
    be = OxmlElement("w:bookmarkEnd"); be.set(w("id"), str(bid))
    pPr = p.find(w("pPr"))
    idx = list(p).index(pPr) + 1 if pPr is not None else 0
    p.insert(idx, bs)
    p.append(be)
    return name

def make_run(text, superscript=False, bold=False, sz=None):
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    if bold:
        rPr.append(OxmlElement("w:b"))
    if sz:
        s = OxmlElement("w:sz"); s.set(w("val"), str(sz)); rPr.append(s)
        sc = OxmlElement("w:szCs"); sc.set(w("val"), str(sz)); rPr.append(sc)
    if superscript:
        va = OxmlElement("w:vertAlign"); va.set(w("val"), "superscript"); rPr.append(va)
    if len(rPr):
        r.append(rPr)
    t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = text
    r.append(t)
    return r

CITE = re.compile(r"(\[\d+(?:\s*,\s*\d+)*\])")
def add_text_with_citations(p, text, bold=False, sz=None):
    for part in CITE.split(text):
        if not part:
            continue
        sup = bool(CITE.fullmatch(part))
        p.append(make_run(part, superscript=sup, bold=bold, sz=sz))

def make_heading(level, title):
    donor = donor_h2 if level == 2 else donor_h3
    p = copy.deepcopy(donor)
    strip_runs(p)
    name = "_Toc9000%04d" % next_bm()
    add_bookmark(p, name)
    p.append(make_run("  " + title))
    return p, name

def make_body(text):
    p = copy.deepcopy(donor_body)
    strip_runs(p)
    add_text_with_citations(p, text)
    return p

# ---- caption builders ----
def set_field_cached(p, which, value):
    """Replace cached result text of the which-th field (0=STYLEREF,1=SEQ)."""
    runs = p.findall(w("r"))
    field_idx = -1
    in_result = False
    for r in runs:
        fc = r.find(w("fldChar"))
        if fc is not None:
            typ = fc.get(w("fldCharType"))
            if typ == "begin":
                field_idx += 1
                in_result = False
            elif typ == "separate":
                in_result = True
            elif typ == "end":
                in_result = False
            continue
        if in_result and field_idx == which:
            t = r.find(w("t"))
            if t is not None:
                t.text = value

def make_caption_cn(title):
    p = copy.deepcopy(donor_cap_cn)
    # remove old bookmark
    for bm in list(p):
        if bm.tag in (w("bookmarkStart"), w("bookmarkEnd")):
            p.remove(bm)
    set_field_cached(p, 0, "1")   # STYLEREF chapter -> 1
    set_field_cached(p, 1, "1")   # SEQ table -> 1
    # replace trailing title runs: keep everything up to the "  " spacer run, then title
    runs = p.findall(w("r"))
    # find last run that is the spacer "  " (after SEQ end) -> remove runs after it, add title
    # simpler: remove all plain-text runs after the last fldChar end, then add spacer+title
    last_end = None
    for i, r in enumerate(runs):
        fc = r.find(w("fldChar"))
        if fc is not None and fc.get(w("fldCharType")) == "end":
            last_end = i
    for r in runs[last_end + 1:]:
        p.remove(r)
    name = "_Toc9000%04d" % next_bm()
    # bookmark around caption
    bid = next_bm()
    bs = OxmlElement("w:bookmarkStart"); bs.set(w("id"), str(bid)); bs.set(w("name"), name)
    be = OxmlElement("w:bookmarkEnd"); be.set(w("id"), str(bid))
    pPr = p.find(w("pPr"))
    p.insert(list(p).index(pPr) + 1, bs)
    p.append(make_run("  " + title))
    p.append(be)
    return p, name

def make_caption_en(text):
    p = copy.deepcopy(donor_cap_en)
    strip_runs(p)
    p.append(make_run("Table 1-1  " + text, bold=True, sz=21))
    return p

# ---- table builder ----
def make_table(headers, rows, widths):
    tbl = OxmlElement("w:tbl")
    tblPr = OxmlElement("w:tblPr")
    tw = OxmlElement("w:tblW"); tw.set(w("w"), str(sum(widths))); tw.set(w("type"), "dxa"); tblPr.append(tw)
    jc = OxmlElement("w:jc"); jc.set(w("val"), "center"); tblPr.append(jc)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "bottom"):
        e = OxmlElement("w:" + edge)
        e.set(w("val"), "single"); e.set(w("sz"), "4"); e.set(w("space"), "0"); e.set(w("color"), "auto")
        borders.append(e)
    for edge in ("left", "right", "insideH", "insideV"):
        e = OxmlElement("w:" + edge); e.set(w("val"), "none"); e.set(w("sz"), "0"); e.set(w("space"), "0"); e.set(w("color"), "auto")
        borders.append(e)
    tblPr.append(borders)
    layout = OxmlElement("w:tblLayout"); layout.set(w("type"), "fixed"); tblPr.append(layout)
    look = OxmlElement("w:tblLook"); look.set(w("val"), "0000"); tblPr.append(look)
    tbl.append(tblPr)
    grid = OxmlElement("w:tblGrid")
    for cw in widths:
        gc = OxmlElement("w:gridCol"); gc.set(w("w"), str(cw)); grid.append(gc)
    tbl.append(grid)

    def cell(text, cw, header=False):
        tc = OxmlElement("w:tc")
        tcPr = OxmlElement("w:tcPr")
        tcw = OxmlElement("w:tcW"); tcw.set(w("w"), str(cw)); tcw.set(w("type"), "dxa"); tcPr.append(tcw)
        if header:
            tb = OxmlElement("w:tcBorders")
            bot = OxmlElement("w:bottom")
            bot.set(w("val"), "single"); bot.set(w("sz"), "4"); bot.set(w("space"), "0"); bot.set(w("color"), "auto")
            tb.append(bot); tcPr.append(tb)
        va = OxmlElement("w:vAlign"); va.set(w("val"), "center"); tcPr.append(va)
        tc.append(tcPr)
        p = OxmlElement("w:p")
        pPr = OxmlElement("w:pPr")
        sp = OxmlElement("w:spacing"); sp.set(w("line"), "300"); sp.set(w("lineRule"), "auto"); pPr.append(sp)
        ind = OxmlElement("w:ind"); ind.set(w("firstLineChars"), "0"); ind.set(w("firstLine"), "0"); pPr.append(ind)
        j = OxmlElement("w:jc"); j.set(w("val"), "center"); pPr.append(j)
        rPr = OxmlElement("w:rPr"); rf = OxmlElement("w:rFonts"); rf.set(w("cs"), "Times New Roman"); rPr.append(rf)
        pPr.append(rPr)
        p.append(pPr)
        add_text_with_citations(p, text, bold=header, sz=21)
        tc.append(p)
        return tc

    # header row
    tr = OxmlElement("w:tr")
    trPr = OxmlElement("w:trPr")
    th = OxmlElement("w:tblHeader"); trPr.append(th)
    jcr = OxmlElement("w:jc"); jcr.set(w("val"), "center"); trPr.append(jcr)
    tr.append(trPr)
    for h, cw in zip(headers, widths):
        tr.append(cell(h, cw, header=True))
    tbl.append(tr)
    # data rows
    for row in rows:
        tr = OxmlElement("w:tr")
        trPr = OxmlElement("w:trPr")
        jcr = OxmlElement("w:jc"); jcr.set(w("val"), "center"); trPr.append(jcr)
        tr.append(trPr)
        for val, cw in zip(row, widths):
            tr.append(cell(val, cw, header=False))
        tbl.append(tr)
    return tbl

def make_ref(text):
    p = copy.deepcopy(donor_ref)
    strip_runs(p)
    p.append(make_run(text))
    return p

# ---- parse markdown ----
lines = MD.read_text(encoding="utf-8").splitlines()
blocks = []   # (kind, payload)
i = 0
ref_mode = False
table_headers = None
table_rows = None
pending_caption = None

def flush_table():
    global table_headers, table_rows
    if table_headers is not None:
        blocks.append(("table", (table_headers, table_rows)))
        table_headers = None
        table_rows = None

while i < len(lines):
    line = lines[i].rstrip()
    s = line.strip()
    if not s:
        i += 1
        continue
    if s.startswith("# "):
        i += 1
        continue  # H1 kept from template
    if s.startswith("## 参考文献"):
        flush_table()
        ref_mode = True
        i += 1
        continue
    if ref_mode:
        m = re.match(r"^\[\d+\]\s*(.*)$", s)
        if m:
            blocks.append(("ref", m.group(1)))
        i += 1
        continue
    if s.startswith("## "):
        flush_table()
        title = re.sub(r"^##\s+\d+\.\d+\s+", "", s)
        blocks.append(("h2", title))
        i += 1
        continue
    if s.startswith("### "):
        flush_table()
        title = re.sub(r"^###\s+\d+\.\d+\.\d+\s+", "", s)
        blocks.append(("h3", title))
        i += 1
        continue
    if s.startswith("|"):
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            i += 1
            continue  # separator row
        if table_headers is None:
            table_headers = cells
            table_rows = []
        else:
            table_rows.append(cells)
        i += 1
        continue
    # caption line preceding a table?
    mcap = re.match(r"^表\s*\d+-\d+\s+(.+)$", s)
    if mcap:
        # look ahead for table
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and lines[j].strip().startswith("|"):
            flush_table()
            blocks.append(("caption", mcap.group(1)))
            i += 1
            continue
    flush_table()
    blocks.append(("body", s))
    i += 1
flush_table()

print("parsed blocks:", len(blocks))
from collections import Counter
print(Counter(k for k, _ in blocks))

# ---- build chapter-1 replacement elements ----
WIDTHS = [1500, 1230, 2100, 2160, 1300]
new_elems = []
heading_names = []   # (level, title, bmname)
caption_bm = None
for kind, payload in blocks:
    if kind == "ref":
        continue
    if kind == "h2":
        p, name = make_heading(2, payload)
        new_elems.append(p); heading_names.append((2, payload, name))
    elif kind == "h3":
        p, name = make_heading(3, payload)
        new_elems.append(p); heading_names.append((3, payload, name))
    elif kind == "body":
        new_elems.append(make_body(payload))
    elif kind == "caption":
        p, name = make_caption_cn(payload)
        new_elems.append(p); caption_bm = name
        new_elems.append(make_caption_en("Comparison of several operator-level pruning methods"))
    elif kind == "table":
        headers, rows = payload
        new_elems.append(make_table(headers, rows, WIDTHS))

# ---- splice chapter 1: remove paras 248..275, insert after 247 ----
anchor = pars[247]._p
to_remove = [pars[k]._p for k in range(248, 276)]
for el in to_remove:
    body.remove(el)
prev = anchor
for el in new_elems:
    prev.addnext(el)
    prev = el
print("chapter1 inserted elements:", len(new_elems))

# ---- references: remove paras 530..570, insert after 529 ----
# recompute paragraph list after chapter-1 splice
pars2 = doc.paragraphs
# find 参考文献 H1 and the sectPr paragraph that ends the section
ref_h1 = None
for p in pars2:
    if p.style is not None and p.style.name == "Heading 1" and p.text.strip() == "参考文献":
        ref_h1 = p
        break
assert ref_h1 is not None
# collect example paragraphs: from ref_h1 next sibling until the empty spacer para (has bookmark _Toc93734168)
ref_anchor = ref_h1._p
examples = []
sib = ref_anchor.getnext()
while sib is not None:
    if sib.tag == w("p"):
        bms = [b.get(qn("w:name")) for b in sib.findall(w("bookmarkStart"))]
        if "_Toc93734168" in bms:
            break
        # stop at sectPr paragraph
        pPr = sib.find(w("pPr"))
        if pPr is not None and pPr.find(w("sectPr")) is not None:
            break
        examples.append(sib)
    sib = sib.getnext()
print("reference example paragraphs to remove:", len(examples))
for el in examples:
    body.remove(el)
ref_entries = [payload for kind, payload in blocks if kind == "ref"]
prev = ref_anchor
for txt in ref_entries:
    el = make_ref(txt)
    prev.addnext(el)
    prev = el
print("reference entries inserted:", len(ref_entries))

doc.save(str(OUT))
print("saved:", OUT)
print("headings:")
for lv, t, n in heading_names:
    print(" ", lv, t, n)
print("caption bookmark:", caption_bm)
