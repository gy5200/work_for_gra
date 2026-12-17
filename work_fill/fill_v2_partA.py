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
