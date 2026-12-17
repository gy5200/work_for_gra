# -*- coding: utf-8 -*-
"""Fill chapter 2 (相关理论与关键技术) from markdown into the UCAS thesis template.

Reuses the template's own styles/numbering (mirrors the chapter-1 fill):
- H1 (para 277) kept, placeholder field replaced by the real chapter title.
- H2: pStyle 2 + direct numPr ilvl=1 numId=25 (chapter-2 instance, startOverride=2).
- H3: pStyle 3 (style-linked numbering).
- Body: Normal + firstLine=480, citations [n] as superscript.
- Math: inline + display equations rendered as native OMML (Cambria Math).
- Display equations centered with right-aligned number (tab stops), per template rule.
References are intentionally omitted for now.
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
MD = ROOT / "毕业论文" / "2-相关理论与关键技术" / "01_第二章_相关理论与关键技术.md"
OUT = ROOT / "毕业论文" / "硕士学位论文_第二章已填入.docx"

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
    rf = OxmlElement("w:rFonts"); rf.set(w("ascii"), "Cambria Math"); rf.set(w("hAnsi"), "Cambria Math")
    wrpr.append(rf); r.append(wrpr)
    t = me("t"); t.set(qn("xml:space"), "preserve"); t.text = text
    r.append(t)
    return r

# ---- LaTeX-subset -> OMML ----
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
                out.append(self.command())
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
        # a single group or atom, returned as list of elements
        while self.i < self.n and self.s[self.i].isspace():
            self.i += 1
        if self.peek() == "{":
            self.i += 1; inner = self.seq("}"); self.i += 1
            return inner
        if self.peek() == "\\":
            return [self.command()]
        c = self.s[self.i]; self.i += 1
        return [mr(c)]

    def command(self):
        self.i += 1  # backslash
        j = self.i
        while j < self.n and self.s[j].isalpha():
            j += 1
        name = self.s[self.i:j]; self.i = j
        if name == "frac":
            num = self.arg(); den = self.arg()
            f = me("f"); f.append(me("fPr"))
            ne = me("num"); ne.extend(num); f.append(ne)
            de = me("den"); de.extend(den); f.append(de)
            return f
        if name == "tilde":
            e = self.arg()
            acc = me("acc"); pr = me("accPr"); pr.append(me("chr", val="\u0303")); acc.append(pr)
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
        if name == "cdot":
            return mr("\u22c5")
        if name == "Omega":
            return mr("\u03a9")
        if name == "ln":
            return mr("ln", plain=True)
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

# ---- explicit inline math map (pseudo-notation -> LaTeX), longest first ----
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
    "\u03a9": r"\Omega",
}
INLINE_KEYS = sorted(INLINE, key=len, reverse=True)

DISPLAY = {
    "2-1": r"L^{(t)} = \sum{l(y_{i}, F_{t-1}(x_{i}) + f_{t}(x_{i}))} + \Omega(f_{t})",
    "2-2": r"\tilde{L}^{(t)} = \sum{[ g_{i}\cdot f_{t}(x_{i}) + \frac{1}{2}\cdot h_{i}\cdot f_{t}(x_{i})^{2} ]} + \Omega(f_{t})",
    "2-3": r"p_{i} = \frac{1}{1 + e^{-z_{i}}}",
    "2-4": r"l(y_{i}, p_{i}) = -[ y_{i}\cdot \ln p_{i} + (1 - y_{i})\cdot \ln(1 - p_{i}) ]",
}

CITE = re.compile(r"(\[\d+(?:\s*,\s*\d+)*\])")
EXPR_ALT = "|".join(re.escape(k) for k in INLINE_KEYS)
TOKEN = re.compile(
    r"(\[\d+(?:\s*,\s*\d+)*\])"          # group 1: citation
    r"|(" + EXPR_ALT + r")"               # group 2: inline expression
    r"|(?<![A-Za-z0-9_])([A-Za-z])(?![A-Za-z0-9_\-])"  # group 3: single variable (skip K-feasible etc.)
)

def make_run(text, superscript=False):
    r = OxmlElement("w:r")
    if superscript:
        rpr = OxmlElement("w:rPr")
        va = OxmlElement("w:vertAlign"); va.set(w("val"), "superscript"); rpr.append(va)
        r.append(rpr)
    t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = text
    r.append(t)
    return r

def add_body_content(p, text):
    pos = 0
    for m in TOKEN.finditer(text):
        if m.start() > pos:
            p.append(make_run(text[pos:m.start()]))
        if m.group(1):
            p.append(make_run(m.group(1), superscript=True))
        elif m.group(2):
            p.append(omml(INLINE[m.group(2)]))
        else:
            p.append(omml(m.group(3)))
        pos = m.end()
    if pos < len(text):
        p.append(make_run(text[pos:]))

# ---- document setup ----
doc = Document(str(TPL))
body = doc.element.body
pars = doc.paragraphs

donor_h2 = pars[278]._p
donor_h3 = pars[280]._p
donor_body = pars[327]._p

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
    add_body_content(p, text)
    return p

CENTER_TAB = 4156
RIGHT_TAB = 8312
def make_equation(num):
    p = OxmlElement("w:p")
    ppr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    t1 = OxmlElement("w:tab"); t1.set(w("val"), "center"); t1.set(w("pos"), str(CENTER_TAB)); tabs.append(t1)
    t2 = OxmlElement("w:tab"); t2.set(w("val"), "right"); t2.set(w("pos"), str(RIGHT_TAB)); tabs.append(t2)
    ppr.append(tabs)
    ind = OxmlElement("w:ind"); ind.set(w("firstLineChars"), "0"); ind.set(w("firstLine"), "0"); ppr.append(ind)
    rpr = OxmlElement("w:rPr"); rf = OxmlElement("w:rFonts"); rf.set(w("cs"), "Times New Roman"); rpr.append(rf); ppr.append(rpr)
    p.append(ppr)
    p.append(make_run("\t"))
    p.append(omml(DISPLAY[num]))
    p.append(make_run("\t"))
    p.append(make_run("(%s)" % num))
    return p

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
lines = MD.read_text(encoding="utf-8").splitlines()
blocks = []
eq_re = re.compile(r"^.+?\s*（(2-\d+)）\s*$")
for raw in lines:
    s = raw.strip()
    if not s:
        continue
    if s.startswith("# "):
        continue  # H1 kept from template
    if s.startswith("## "):
        blocks.append(("h2", re.sub(r"^##\s+\d+\.\d+\s+", "", s)))
        continue
    if s.startswith("### "):
        blocks.append(("h3", re.sub(r"^###\s+\d+\.\d+\.\d+\s+", "", s)))
        continue
    m = eq_re.match(s)
    if m and m.group(1) in DISPLAY:
        blocks.append(("eq", m.group(1)))
        continue
    blocks.append(("body", s))

from collections import Counter
print("parsed blocks:", len(blocks), Counter(k for k, _ in blocks))

# ---- build new elements ----
new_elems = []
headings = []
for kind, payload in blocks:
    if kind == "h2":
        new_elems.append(make_heading(2, payload)); headings.append((2, payload))
    elif kind == "h3":
        new_elems.append(make_heading(3, payload)); headings.append((3, payload))
    elif kind == "eq":
        new_elems.append(make_equation(payload))
    else:
        new_elems.append(make_body(payload))

# ---- splice: edit H1 277 title, remove 278..323, insert after 277 ----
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
print("chapter2 inserted elements:", len(new_elems))

doc.save(str(OUT))
print("saved:", OUT)
print("headings:")
for lv, t in headings:
    print(" ", lv, t)
