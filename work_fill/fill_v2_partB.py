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
