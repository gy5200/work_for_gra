# -*- coding: utf-8 -*-
# Fill chapter 2 (expanded version) from markdown into the UCAS thesis template.
# Based on fill_ch2.py; adds figures, three-line tables, captions with STYLEREF/SEQ
# fields and equations (2-1)..(2-10). Writes to a NEW docx; the original is untouched.
import sys, re, copy
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.shared import Cm
from lxml import etree

ROOT = Path(r"C:\Users\Administrator\Desktop\毕业论文-硕士")
TPL = ROOT / "毕业论文模板" / "附件2 中国科学院大学学位论文word模板.docx"
CH = ROOT / "毕业论文" / "2-相关理论与关键技术"
MD = CH / "01_第二章_相关理论与关键技术.md"
ORIG = CH / "硕士学位论文_第二章已填入.docx"
OUT = CH / "硕士学位论文_第二章已填入_扩充版.docx"
assert OUT != ORIG, "refusing to overwrite the original file"

FIG_WIDTH = {"fig2-1": 14.5, "fig2-2": 14.5, "fig2-3": 13.5, "fig2-4": 11.5, "fig2-5": 14.5}

def w(tag):
    return qn("w:" + tag)

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
def me(tag, **attrs):
    el = etree.Element("{%s}%s" % (M, tag))
    for k, v in attrs.items():
        el.set("{%s}%s" % (M, k), v)
    return el

def mr(text, plain=False):
    r = me("r")
    if plain:
        rpr = me("rPr"); rpr.append(me("sty", val="p")); r.append(rpr)
    wrpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    rf.set(w("ascii"), "Cambria Math"); rf.set(w("hAnsi"), "Cambria Math")
    rf.set(w("eastAsia"), "宋体")
    wrpr.append(rf); r.append(wrpr)
    t = me("t"); t.set(qn("xml:space"), "preserve"); t.text = text
    r.append(t)
    return r

GREEK = {"gamma": "\u03b3", "lambda": "\u03bb", "Omega": "\u03a9", "Sigma": "\u03a3",
         "alpha": "\u03b1", "beta": "\u03b2", "delta": "\u03b4", "theta": "\u03b8",
         "mu": "\u03bc", "pi": "\u03c0", "sigma": "\u03c3", "tau": "\u03c4", "phi": "\u03c6"}
SYM = {"cdot": "\u22c5", "cdots": "\u22ef", "vee": "\u2228", "wedge": "\u2227",
       "in": "\u2208", "geq": "\u2265", "leq": "\u2264", "neq": "\u2260",
       "times": "\u00d7", "pm": "\u00b1", "approx": "\u2248", "to": "\u2192",
       "infty": "\u221e", "quad": "\u2003", "qquad": "\u2003\u2003",
       "ln": "ln", "log": "log"}
NOOP = {"left", "right", "bigl", "bigr", "biggl", "biggr", "displaystyle", "textstyle"}
ESCAPE = {"&": "&", "%": "%", "#": "#", "_": "_", "{": "{", "}": "}",
          " ": " ", ",": " ", ";": " ", ":": " "}

class MathParser:
    def __init__(self, s):
        self.s = s; self.n = len(s); self.i = 0
    def peek(self):
        return self.s[self.i] if self.i < self.n else ""
    def parse(self):
        return self.seq(None)
    def seq(self, stop):
        out = []
        while self.i < self.n:
            c = self.s[self.i]
            if stop is not None and c == stop:
                break
            if c.isspace():
                self.i += 1; continue
            if c == "{":
                self.i += 1; inner = self.seq("}"); self.i += 1
                out.extend(inner)
            elif c == "\\":
                el = self.command()
                if el is not None:
                    out.append(el)
            elif c == "_":
                self.i += 1; sub = self.arg()
                base = out.pop() if out else mr("")
                out.append(self.script(base, sub, None))
            elif c == "^":
                self.i += 1; sup = self.arg()
                base = out.pop() if out else mr("")
                if base.tag == "{%s}sSub" % M:
                    e = base.find("{%s}e" % M); sb = base.find("{%s}sub" % M)
                    out.append(self.script(None, list(sb), sup, e=list(e)))
                else:
                    out.append(self.script(base, None, sup))
            else:
                out.append(mr(c)); self.i += 1
        return out
    def arg(self):
        while self.i < self.n and self.s[self.i].isspace():
            self.i += 1
        if self.peek() == "{":
            self.i += 1; inner = self.seq("}"); self.i += 1
            return inner
        if self.peek() == "\\":
            el = self.command()
            return [el] if el is not None else [mr("")]
        c = self.s[self.i]; self.i += 1
        return [mr(c)]
    def raw_group(self):
        if self.peek() != "{":
            c = self.peek(); self.i += 1
            return c
        depth = 0; start = self.i
        while self.i < self.n:
            if self.s[self.i] == "{":
                depth += 1
            elif self.s[self.i] == "}":
                depth -= 1
                if depth == 0:
                    break
            self.i += 1
        raw = self.s[start+1:self.i]
        self.i += 1
        return raw
    def command(self):
        self.i += 1
        if self.i < self.n and not self.s[self.i].isalpha():
            c = self.s[self.i]; self.i += 1
            return mr(ESCAPE.get(c, c))
        j = self.i
        while j < self.n and self.s[j].isalpha():
            j += 1
        name = self.s[self.i:j]; self.i = j
        if name in NOOP:
            return None
        if name in ("text", "mathrm", "textrm"):
            return mr(self.raw_group(), plain=True)
        if name == "frac":
            num = self.arg(); den = self.arg()
            f = me("f"); f.append(me("fPr"))
            ne = me("num"); ne.extend(num); f.append(ne)
            de = me("den"); de.extend(den); f.append(de)
            return f
        if name in ("tilde", "bar"):
            e = self.arg()
            acc = me("acc"); pr = me("accPr")
            pr.append(me("chr", val="\u0303" if name == "tilde" else "\u0304"))
            acc.append(pr)
            ee = me("e"); ee.extend(e); acc.append(ee)
            return acc
        if name == "sum":
            operand = self.arg()
            nary = me("nary"); pr = me("naryPr")
            pr.append(me("chr", val="\u2211")); pr.append(me("limLoc", val="undOvr"))
            pr.append(me("subHide", val="1")); pr.append(me("supHide", val="1"))
            nary.append(pr); nary.append(me("sub")); nary.append(me("sup"))
            ee = me("e"); ee.extend(operand); nary.append(ee)
            return nary
        if name in GREEK:
            return mr(GREEK[name])
        if name in SYM:
            return mr(SYM[name], plain=(name in ("ln", "log")))
        return mr(name)
    def script(self, base, sub, sup, e=None):
        if sub is not None and sup is not None:
            el = me("sSubSup"); el.append(me("sSubSupPr"))
            ee = me("e")
            if e is not None:
                ee.extend(e)
            else:
                ee.append(base)
            el.append(ee)
            sb = me("sub"); sb.extend(sub); el.append(sb)
            sp = me("sup"); sp.extend(sup); el.append(sp)
            return el
        if sub is not None:
            el = me("sSub"); el.append(me("sSubPr"))
            ee = me("e"); ee.append(base); el.append(ee)
            sb = me("sub"); sb.extend(sub); el.append(sb)
            return el
        el = me("sSup"); el.append(me("sSupPr"))
        ee = me("e"); ee.append(base); el.append(ee)
        sp = me("sup"); sp.extend(sup); el.append(sp)
        return el

def omml(latex):
    el = me("oMath")
    el.extend(MathParser(latex).parse())
    return el

# ---- inline math map (pseudo-notation -> LaTeX), longest key first ----
INLINE = {
    "z_i = F_(t-1)(x_i) + f_t(x_i)": r"z_{i} = F_{t-1}(x_{i}) + f_{t}(x_{i})",
    "F_(t-1)(x_i) + f_t(x_i)": r"F_{t-1}(x_{i}) + f_{t}(x_{i})",
    "R = a·(b + c) = a·x": r"R = a\cdot (b + c) = a\cdot x",
    "R = a·b + a·c": r"R = a\cdot b + a\cdot c",
    "a(bc) = (ab)c": r"a(bc) = (ab)c",
    "F_(t-1)(x_i)": r"F_{t-1}(x_{i})",
    "f_t(x_i)^2": r"f_{t}(x_{i})^{2}",
    "f_t(x_i)": r"f_{t}(x_{i})",
    "x = b + c": r"x = b + c",
    "F_(t-1)": r"F_{t-1}",
    "(f_t)": r"(f_{t})",
    "a·b": r"a\cdot b",
    "a·c": r"a\cdot c",
    "a·x": r"a\cdot x",
    "f_t": r"f_{t}",
    "g_i": r"g_{i}", "h_i": r"h_{i}", "p_i": r"p_{i}",
    "x_i": r"x_{i}", "y_i": r"y_{i}", "z_i": r"z_{i}",
    "Ω": r"\Omega",
    # ---- new in the expanded chapter ----
    "F = a(b + c + d + e)": r"F = a(b + c + d + e)",
    "n1 = a·b": r"n_{1} = a\cdot b",
    "n2 = ~n1·c": r"n_{2} = \bar{n}_{1}\cdot c",
    "R = n2·d": r"R = n_{2}\cdot d",
    "R = ~n1·c·d": r"R = \bar{n}_{1}\cdot c\cdot d",
    "R = a·x": r"R = a\cdot x",
    "n1 = 0": r"n_{1} = 0",
    "c = 1": r"c = 1",
    "d = 1": r"d = 1",
    "n1": r"n_{1}",
    "n2": r"n_{2}",
    "d & ~R": r"d\ \&\ \bar{R}",
    "~d & R": r"\bar{d}\ \&\ R",
    "F(x_i)": r"F(x_{i})",
    "f_k(x_i)": r"f_{k}(x_{i})",
    "f_k": r"f_{k}",
    "w_j*": r"w_{j}^{*}",
    "w_j": r"w_{j}",
    "G_j = Σ g_i": r"G_{j} = \sum g_{i}",
    "H_j = Σ h_i": r"H_{j} = \sum h_{i}",
    "i ∈ I_j": r"i \in I_{j}",
    "G = G_L + G_R": r"G = G_{L} + G_{R}",
    "H = H_L + H_R": r"H = H_{L} + H_{R}",
    "G_j": r"G_{j}", "H_j": r"H_{j}", "I_j": r"I_{j}",
    "G_L": r"G_{L}", "H_L": r"H_{L}", "G_R": r"G_{R}", "H_R": r"H_{R}",
    "I_L": r"I_{L}", "I_R": r"I_{R}",
    "L_split": r"L_{\text{split}}",
    "Ω(f) = γT + (λ/2)·Σ_j w_j²": r"\Omega(f) = \gamma T + \frac{\lambda}{2}\cdot \sum w_{j}^{2}",
    "Ω(f_k)": r"\Omega(f_{k})",
    "Ω(f_t)": r"\Omega(f_{t})",
    "Ω(f)": r"\Omega(f)",
    "l(y_i, p_i)": r"l(y_{i}, p_{i})",
    "γ": r"\gamma", "λ": r"\lambda", "Σ": r"\Sigma",
    # ---- table cells ----
    "d0 ∨ d1 ∨ d2": r"d_{0}\vee d_{1}\vee d_{2}",
    "d0 ∧ d1 ∧ d2": r"d_{0}\wedge d_{1}\wedge d_{2}",
    "d0 ∨ (d1 ∧ d2)": r"d_{0}\vee (d_{1}\wedge d_{2})",
    "d0 ∧ (d1 ∨ d2)": r"d_{0}\wedge (d_{1}\vee d_{2})",
    "(d0 op d1) ∨ (d2 op d3)": r"(d_{0}\ \text{op}\ d_{1})\vee (d_{2}\ \text{op}\ d_{3})",
    "d0 ∨ d1": r"d_{0}\vee d_{1}",
    "d0 ∧ d1": r"d_{0}\wedge d_{1}",
    "d0": r"d_{0}", "d1": r"d_{1}", "d2": r"d_{2}", "d3": r"d_{3}",
    "U³ · W": r"U^{3}\cdot W",
    "U² · W": r"U^{2}\cdot W",
    "B² · W": r"B^{2}\cdot W",
    "P² · W": r"P^{2}\cdot W",
    "U · P · W": r"U\cdot P\cdot W",
    "D · W": r"D\cdot W",
    # ---- command line flags ----
    "-K": r"\text{-K}", "-N": r"\text{-N}", "-M": r"\text{-M}", "-F": r"\text{-F}",
    "-l": r"\text{-l}", "-z": r"\text{-z}", "-v": r"\text{-v}",
}

DISPLAY = {
    "2-1": r"\text{gain} = m - \text{新增节点数}",
    "2-2": r"F(x_{i}) = f_{1}(x_{i}) + f_{2}(x_{i}) + \cdots + f_{K}(x_{i})",
    "2-3": r"L = \sum l(y_{i}, F(x_{i})) + \sum \Omega(f_{k})",
    "2-4": r"L^{(t)} = \sum l(y_{i}, F_{t-1}(x_{i}) + f_{t}(x_{i})) + \Omega(f_{t})",
    "2-5": r"\tilde{L}^{(t)} = \sum [ g_{i}\cdot f_{t}(x_{i}) + \frac{1}{2}\cdot h_{i}\cdot f_{t}(x_{i})^{2} ] + \Omega(f_{t})",
    "2-6": r"w_{j}^{*} = - \frac{G_{j}}{H_{j} + \lambda}",
    "2-7": r"L_{\text{split}} = \frac{1}{2}\cdot [ \frac{G_{L}^{2}}{H_{L}+\lambda} + \frac{G_{R}^{2}}{H_{R}+\lambda} - \frac{G^{2}}{H+\lambda} ] - \gamma",
    "2-8": r"p_{i} = \frac{1}{1 + e^{-z_{i}}}",
    "2-9": r"l(y_{i}, p_{i}) = -[ y_{i}\cdot \ln p_{i} + (1 - y_{i})\cdot \ln(1 - p_{i}) ]",
    "2-10": r"g_{i} = p_{i} - y_{i},\ h_{i} = p_{i}\cdot (1 - p_{i})",
}

INLINE_KEYS = sorted(INLINE, key=len, reverse=True)
EXPR_ALT = "|".join(re.escape(k) for k in INLINE_KEYS)
TOKEN = re.compile(
    r"(\[\d+(?:\s*,\s*\d+)*\])"
    r"|(" + EXPR_ALT + r")"
    r"|(?<![A-Za-z0-9_])([A-Za-z])(?![A-Za-z0-9_\-])"
)

def make_rpr(bold=False, sz=None, szcs=None):
    pr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    rf.set(w("cs"), "Times New Roman")
    pr.append(rf)
    if bold:
        pr.append(OxmlElement("w:b"))
    if sz is not None:
        e = OxmlElement("w:sz"); e.set(w("val"), str(sz)); pr.append(e)
    if szcs is not None:
        e = OxmlElement("w:szCs"); e.set(w("val"), str(szcs)); pr.append(e)
    return pr

def make_run(text, superscript=False, rpr=None):
    r = OxmlElement("w:r")
    pr = copy.deepcopy(rpr) if rpr is not None else OxmlElement("w:rPr")
    if superscript:
        va = OxmlElement("w:vertAlign"); va.set(w("val"), "superscript"); pr.append(va)
    if len(pr) > 0:
        r.append(pr)
    t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = text
    r.append(t)
    return r

def make_tab_run(rpr=None):
    r = OxmlElement("w:r")
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    r.append(OxmlElement("w:tab"))
    return r

def add_content(p, text, rpr=None):
    pos = 0
    for m in TOKEN.finditer(text):
        if m.start() > pos:
            p.append(make_run(text[pos:m.start()], rpr=rpr))
        if m.group(1):
            p.append(make_run(m.group(1), superscript=True, rpr=rpr))
        elif m.group(2):
            p.append(omml(INLINE[m.group(2)]))
        else:
            p.append(omml(m.group(3)))
        pos = m.end()
    if pos < len(text):
        p.append(make_run(text[pos:], rpr=rpr))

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

