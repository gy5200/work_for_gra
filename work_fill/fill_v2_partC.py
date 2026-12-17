# ---- document setup and donors ----
doc = Document(str(TPL))
body = doc.element.body
pars = doc.paragraphs

donor_h2 = pars[278]._p
donor_h3 = pars[280]._p
donor_body = pars[327]._p
donor_figcap = pars[333]._p
donor_figcap_en = pars[334]._p
donor_note = pars[335]._p
donor_tabcap = pars[386]._p

BM_ID = [900]
def next_bm():
    BM_ID[0] += 1
    return BM_ID[0]

def strip_runs(p):
    for r in list(p):
        if r.tag in (w("r"), w("hyperlink"), w("fldSimple")):
            p.remove(r)
    for bm in list(p):
        if bm.tag in (w("bookmarkStart"), w("bookmarkEnd")):
            p.remove(bm)

def strip_bookmarks(p):
    for bm in list(p):
        if bm.tag in (w("bookmarkStart"), w("bookmarkEnd")):
            p.remove(bm)

def add_bookmark(p, name):
    bid = next_bm()
    bs = OxmlElement("w:bookmarkStart"); bs.set(w("id"), str(bid)); bs.set(w("name"), name)
    be = OxmlElement("w:bookmarkEnd"); be.set(w("id"), str(bid))
    ppr = p.find(w("pPr"))
    idx = list(p).index(ppr) + 1 if ppr is not None else 0
    p.insert(idx, bs)
    p.append(be)

def make_heading(level, title):
    donor = donor_h2 if level == 2 else donor_h3
    p = copy.deepcopy(donor)
    strip_runs(p)
    name = "_Toc9200%04d" % next_bm()
    add_bookmark(p, name)
    p.append(make_run("  " + title))
    return p

def make_body(text):
    p = copy.deepcopy(donor_body)
    strip_runs(p)
    add_content(p, text)
    return p

CENTER_TAB = 4156
RIGHT_TAB = 8312
def make_equation(num, latex):
    p = OxmlElement("w:p")
    ppr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    t1 = OxmlElement("w:tab"); t1.set(w("val"), "center"); t1.set(w("pos"), str(CENTER_TAB)); tabs.append(t1)
    t2 = OxmlElement("w:tab"); t2.set(w("val"), "right"); t2.set(w("pos"), str(RIGHT_TAB)); tabs.append(t2)
    ppr.append(tabs)
    ind = OxmlElement("w:ind"); ind.set(w("firstLineChars"), "0"); ind.set(w("firstLine"), "0"); ppr.append(ind)
    rpr = make_rpr(sz=21, szcs=21)
    ppr.append(rpr)
    p.append(ppr)
    p.append(make_tab_run(rpr))
    p.append(omml(latex))
    p.append(make_tab_run(rpr))
    p.append(make_run("(%s)" % num, rpr=rpr))
    return p

def make_picture_para(img_path, width_cm):
    p = OxmlElement("w:p")
    ppr = OxmlElement("w:pPr")
    sp = OxmlElement("w:spacing"); sp.set(w("before"), "60"); sp.set(w("after"), "60"); ppr.append(sp)
    ind = OxmlElement("w:ind"); ind.set(w("firstLineChars"), "0"); ind.set(w("firstLine"), "0"); ppr.append(ind)
    jc = OxmlElement("w:jc"); jc.set(w("val"), "center"); ppr.append(jc)
    p.append(ppr)
    para = Paragraph(p, doc)
    run = para.add_run()
    run.add_picture(str(img_path), width=Cm(width_cm))
    return p

def make_caption(donor, chapter, num, title):
    p = copy.deepcopy(donor)
    strip_bookmarks(p)
    ends = 0
    cut_index = None
    children = list(p)
    for idx, el in enumerate(children):
        if el.tag == w("r"):
            fc = el.find(w("fldChar"))
            if fc is not None and fc.get(w("fldCharType")) == "end":
                ends += 1
                if ends == 2:
                    cut_index = idx
                    break
    if cut_index is not None:
        for el in children[cut_index+1:]:
            if el.tag in (w("r"), w("hyperlink"), w("fldSimple")):
                p.remove(el)
    seen = 0
    for el in p.iter(w("r")):
        pr = el.find(w("rPr"))
        if pr is not None and pr.find(w("noProof")) is not None:
            t = el.find(w("t"))
            if t is not None:
                seen += 1
                t.text = str(chapter) if seen == 1 else str(num)
    rpr = make_rpr()
    p.append(make_run("  ", rpr=rpr))
    p.append(make_run(title, rpr=rpr))
    return p

def make_caption_en(chapter, num, title):
    p = copy.deepcopy(donor_figcap_en)
    strip_runs(p)
    rpr = make_rpr(bold=True, sz=21, szcs=18)
    p.append(make_run("Figure ", rpr=rpr))
    p.append(make_run("%s-%s  " % (chapter, num), rpr=rpr))
    p.append(make_run(title, rpr=rpr))
    return p

def make_note(text):
    p = copy.deepcopy(donor_note)
    strip_runs(p)
    bold_rpr = make_rpr(bold=True, sz=21, szcs=18)
    reg_rpr = make_rpr(sz=21, szcs=18)
    p.append(make_run("注：", rpr=bold_rpr))
    add_content(p, text[2:] if text.startswith("注：") else text, rpr=reg_rpr)
    return p

def calc_widths(rows, total=8290, min_w=600):
    ncol = max(len(r) for r in rows)
    weights = []
    for ci in range(ncol):
        m = 1
        for row in rows:
            if ci < len(row):
                L = sum(2 if ord(ch) > 255 else 1 for ch in row[ci])
                m = max(m, min(L, 26))
        weights.append(m)
    s = sum(weights)
    widths = [max(min_w, int(total * wt / s)) for wt in weights]
    diff = total - sum(widths)
    if diff != 0:
        k = widths.index(max(widths))
        widths[k] += diff
    return widths

def make_table(rows, col_widths):
    tbl = OxmlElement("w:tbl")
    tblPr = OxmlElement("w:tblPr")
    tblW = OxmlElement("w:tblW"); tblW.set(w("w"), str(sum(col_widths))); tblW.set(w("type"), "dxa"); tblPr.append(tblW)
    jc = OxmlElement("w:jc"); jc.set(w("val"), "center"); tblPr.append(jc)
    borders = OxmlElement("w:tblBorders")
    for tag, sz in (("top", "12"), ("bottom", "12")):
        b = OxmlElement("w:" + tag); b.set(w("val"), "single"); b.set(w("sz"), sz)
        b.set(w("space"), "0"); b.set(w("color"), "auto"); borders.append(b)
    for tag in ("left", "right", "insideH", "insideV"):
        b = OxmlElement("w:" + tag); b.set(w("val"), "none"); b.set(w("sz"), "0")
        b.set(w("space"), "0"); b.set(w("color"), "auto"); borders.append(b)
    tblPr.append(borders)
    layout = OxmlElement("w:tblLayout"); layout.set(w("type"), "fixed"); tblPr.append(layout)
    look = OxmlElement("w:tblLook")
    for k, v in (("val", "0000"), ("firstRow", "0"), ("lastRow", "0"), ("firstColumn", "0"),
                 ("lastColumn", "0"), ("noHBand", "0"), ("noVBand", "0")):
        look.set(w(k), v)
    tblPr.append(look)
    tbl.append(tblPr)
    grid = OxmlElement("w:tblGrid")
    for cwid in col_widths:
        gc = OxmlElement("w:gridCol"); gc.set(w("w"), str(cwid)); grid.append(gc)
    tbl.append(grid)
    cell_rpr = make_rpr(sz=21, szcs=21)
    for ri, row in enumerate(rows):
        tr = OxmlElement("w:tr")
        trPr = OxmlElement("w:trPr")
        tjc = OxmlElement("w:jc"); tjc.set(w("val"), "center"); trPr.append(tjc)
        tr.append(trPr)
        for ci, cell in enumerate(row):
            cwid = col_widths[ci] if ci < len(col_widths) else col_widths[-1]
            tc = OxmlElement("w:tc")
            tcPr = OxmlElement("w:tcPr")
            tcW = OxmlElement("w:tcW"); tcW.set(w("w"), str(cwid)); tcW.set(w("type"), "dxa"); tcPr.append(tcW)
            if ri == 0:
                tcb = OxmlElement("w:tcBorders")
                b = OxmlElement("w:bottom"); b.set(w("val"), "single"); b.set(w("sz"), "6")
                b.set(w("space"), "0"); b.set(w("color"), "auto"); tcb.append(b)
                tcPr.append(tcb)
            va = OxmlElement("w:vAlign"); va.set(w("val"), "center"); tcPr.append(va)
            tc.append(tcPr)
            p = OxmlElement("w:p")
            ppr = OxmlElement("w:pPr")
            sp = OxmlElement("w:spacing"); sp.set(w("line"), "300"); sp.set(w("lineRule"), "auto"); ppr.append(sp)
            ind = OxmlElement("w:ind"); ind.set(w("firstLineChars"), "0"); ind.set(w("firstLine"), "0"); ppr.append(ind)
            pjc = OxmlElement("w:jc"); pjc.set(w("val"), "center"); ppr.append(pjc)
            ppr.append(copy.deepcopy(cell_rpr))
            p.append(ppr)
            add_content(p, cell, rpr=cell_rpr)
            tc.append(p)
            tr.append(tc)
        tbl.append(tr)
    return tbl

def set_h1_title(p, title):
    for r in list(p):
        if r.tag == w("r"):
            p.remove(r)
    be = p.find(w("bookmarkEnd"))
    run = make_run("  " + title)
    if be is not None:
        be.addprevious(run)
    else:
        p.append(run)

# ---- parse markdown ----
def parse_table(lines, i):
    rows = []
    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
    j = i + 1
    if j < len(lines) and re.match(r"^\|[\s\-:|]+\|$", lines[j].strip()):
        j += 1
    while j < len(lines) and lines[j].strip().startswith("|"):
        rows.append([c.strip() for c in lines[j].strip().strip("|").split("|")])
        j += 1
    return rows, j

lines = MD.read_text(encoding="utf-8").splitlines()
blocks = []
eq_re = re.compile(r"^(.*?)\s*（(2-\d+)）\s*$")
img_re = re.compile(r"^!\[.*?\]\((.+?)\)\s*$")
figcap_re = re.compile(r"^图\s*(\d+)-(\d+)\s+(.*)$")
figcap_en_re = re.compile(r"^Figure\s*(\d+)-(\d+)\s+(.*)$")
tabcap_re = re.compile(r"^表\s*(\d+)-(\d+)\s+(.*)$")

i = 0
prev_kind = None
while i < len(lines):
    s = lines[i].strip()
    if not s:
        i += 1; continue
    if s.startswith("# "):
        i += 1; continue
    if s.startswith("## "):
        blocks.append(("h2", re.sub(r"^##\s+\d+\.\d+\s+", "", s))); prev_kind = "h2"; i += 1; continue
    if s.startswith("### "):
        blocks.append(("h3", re.sub(r"^###\s+\d+\.\d+\.\d+\s+", "", s))); prev_kind = "h3"; i += 1; continue
    m = img_re.match(s)
    if m:
        blocks.append(("image", m.group(1))); prev_kind = "image"; i += 1; continue
    m = figcap_re.match(s)
    if m and prev_kind == "image":
        blocks.append(("figcap", (m.group(1), m.group(2), m.group(3)))); prev_kind = "figcap"; i += 1; continue
    m = figcap_en_re.match(s)
    if m and prev_kind == "figcap":
        blocks.append(("figcap_en", (m.group(1), m.group(2), m.group(3)))); prev_kind = "figcap_en"; i += 1; continue
    m = tabcap_re.match(s)
    if m:
        j = i + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and lines[j].strip().startswith("|"):
            blocks.append(("tabcap", (m.group(1), m.group(2), m.group(3)))); prev_kind = "tabcap"; i += 1; continue
    if s.startswith("注："):
        blocks.append(("note", s)); prev_kind = "note"; i += 1; continue
    if s.startswith("|"):
        rows, j = parse_table(lines, i)
        blocks.append(("table", rows)); prev_kind = "table"; i = j; continue
    m = eq_re.match(s)
    if m and m.group(2) in DISPLAY and ("=" in m.group(1) or "Σ" in m.group(1)):
        content = m.group(1).strip()
        if "，其中" in content:
            a, b = content.split("，其中", 1)
            blocks.append(("eq", (m.group(2), a.strip())))
            blocks.append(("body", "其中" + b.strip()))
        else:
            blocks.append(("eq", (m.group(2), content)))
        prev_kind = "eq"; i += 1; continue
    blocks.append(("body", s)); prev_kind = "body"; i += 1

from collections import Counter
print("parsed blocks:", len(blocks), dict(Counter(k for k, _ in blocks)))

# ---- build elements ----
new_elems = []
headings = []
for kind, payload in blocks:
    if kind == "h2":
        new_elems.append(make_heading(2, payload)); headings.append((2, payload))
    elif kind == "h3":
        new_elems.append(make_heading(3, payload)); headings.append((3, payload))
    elif kind == "eq":
        num, _ = payload
        new_elems.append(make_equation(num, DISPLAY[num]))
    elif kind == "body":
        new_elems.append(make_body(payload))
    elif kind == "image":
        path = (CH / payload).resolve()
        key = Path(payload).stem
        new_elems.append(make_picture_para(path, FIG_WIDTH.get(key, 14.0)))
    elif kind == "figcap":
        ch, num, title = payload
        new_elems.append(make_caption(donor_figcap, ch, num, title))
    elif kind == "figcap_en":
        ch, num, title = payload
        new_elems.append(make_caption_en(ch, num, title))
    elif kind == "tabcap":
        ch, num, title = payload
        new_elems.append(make_caption(donor_tabcap, ch, num, title))
    elif kind == "note":
        new_elems.append(make_note(payload))
    elif kind == "table":
        new_elems.append(make_table(payload, calc_widths(payload)))

# ---- splice into the template ----
h1 = pars[277]._p
set_h1_title(h1, "相关理论与关键技术")

to_remove = [pars[k]._p for k in range(278, 324)]
for el in to_remove:
    assert el.find(".//" + w("sectPr")) is None, "section break inside removed range!"
    body.remove(el)

prev = h1
for el in new_elems:
    prev.addnext(el)
    prev = el

doc.save(str(OUT))
print("chapter2 inserted elements:", len(new_elems))
print("saved:", OUT)
for lv, t in headings:
    print("  ", lv, t)
