#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the resub-ML 技术交底书 from the company disclosure template.

python3 -I build_jiaodishu_docx.py
"""

from __future__ import annotations

import copy
import datetime
import io
import re
import struct
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jiaodishu_content as C  # noqa: E402

BASE = Path(__file__).resolve().parent
TEMPLATE = BASE / "技术交底书-一种多存储器测试架构推荐方法及系统.docx"
FIGDIR = BASE / "jiaodishu_figures"
OUT = BASE / f"技术交底书-{C.TITLE}.docx"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"

NS = {"w": W, "r": R, "m": M, "wp": WP, "a": A, "pic": PIC, "w14": W14}

GREEN = "70AD47"      # form guidance colour (kept from the template)
FILL_RED = "FF0000"   # writer-must-fill colour used by the template
DPI = 220             # figure render dpi -> physical size in the document
MAX_W_IN, MAX_H_IN = 6.2, 8.2

INLINE_RE = re.compile(r"\*\*(.+?)\*\*|\^\{(.+?)\}|_\{(.+?)\}", re.S)


# ---------------------------------------------------------------------------
# low level helpers
# ---------------------------------------------------------------------------


def q(tag: str) -> str:
    pfx, local = tag.split(":")
    return "{%s}%s" % (NS[pfx], local)


def register_all_namespaces(raw: str) -> None:
    for pfx, uri in set(re.findall(r'xmlns:([A-Za-z0-9]+)="([^"]+)"', raw)):
        try:
            ET.register_namespace(pfx, uri)
        except ValueError:
            pass


def sub(parent, tag, **attrs):
    el = ET.SubElement(parent, q(tag))
    for k, v in attrs.items():
        el.set(q(k), v)
    return el


def make_rpr(*, bold=False, vert=None, size=None, color=None, underline=False,
             hint=True, fonts=None):
    rpr = ET.Element(q("w:rPr"))
    if fonts or hint:
        f = sub(rpr, "w:rFonts")
        if fonts:
            for k, v in fonts.items():
                f.set(q("w:" + k), v)
        else:
            f.set(q("w:hint"), "eastAsia")
    if bold:
        sub(rpr, "w:b")
        sub(rpr, "w:bCs")
    if color:
        c = sub(rpr, "w:color")
        c.set(q("w:val"), color)
    if size:
        sub(rpr, "w:sz").set(q("w:val"), str(size))
        sub(rpr, "w:szCs").set(q("w:val"), str(size))
    if underline:
        sub(rpr, "w:u").set(q("w:val"), "single")
    if vert:
        sub(rpr, "w:vertAlign").set(q("w:val"), vert)
    return rpr


def make_run(text, **kw):
    r = ET.Element(q("w:r"))
    rpr = make_rpr(**kw)
    if len(rpr):
        r.append(rpr)
    t = sub(r, "w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return r


def parse_inline(text):
    """Yield (chunk, bold, vert) segments from the tiny inline markup."""
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            yield text[pos:m.start()], False, None
        if m.group(1) is not None:
            yield m.group(1), True, None
        elif m.group(2) is not None:
            yield m.group(2), False, "superscript"
        else:
            yield m.group(3), False, "subscript"
        pos = m.end()
    if pos < len(text):
        yield text[pos:], False, None


def add_text_runs(p, text, *, bold=False, size=None, color=None, underline=False):
    for chunk, b, vert in parse_inline(text):
        if not chunk:
            continue
        p.append(make_run(chunk, bold=bold or b, vert=vert, size=size,
                          color=color, underline=underline))


def make_ppr(*, pstyle=None, keep_next=False, num=None, spacing=None, ind=None,
             jc=None):
    ppr = ET.Element(q("w:pPr"))
    if pstyle:
        sub(ppr, "w:pStyle").set(q("w:val"), pstyle)
    if keep_next:
        sub(ppr, "w:keepNext")
    if num:
        numpr = sub(ppr, "w:numPr")
        sub(numpr, "w:ilvl").set(q("w:val"), str(num[1]))
        sub(numpr, "w:numId").set(q("w:val"), str(num[0]))
    if spacing:
        sp = sub(ppr, "w:spacing")
        sp.set(q("w:line"), str(spacing))
        sp.set(q("w:lineRule"), "auto")
    if ind:
        indel = sub(ppr, "w:ind")
        for k, v in ind.items():
            indel.set(q("w:" + k), str(v))
    if jc:
        sub(ppr, "w:jc").set(q("w:val"), jc)
    return ppr


def para(text="", *, pstyle=None, keep_next=False, num=None, spacing=360,
         ind=None, jc=None, bold=False, size=None, color=None, underline=False,
         fonts=None):
    p = ET.Element(q("w:p"))
    ppr = make_ppr(pstyle=pstyle, keep_next=keep_next, num=num, spacing=spacing,
                   ind=ind, jc=jc)
    if len(ppr):
        p.append(ppr)
    if text:
        for chunk, b, vert in parse_inline(text):
            if not chunk:
                continue
            r = ET.Element(q("w:r"))
            rpr = make_rpr(bold=bold or b, vert=vert, size=size, color=color,
                           underline=underline, fonts=fonts)
            if len(rpr):
                r.append(rpr)
            t = sub(r, "w:t")
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t.text = chunk
            p.append(r)
    return p


def strip_tags(el, *tags):
    parent_map = {c: p for p in el.iter() for c in p}
    for t in tags:
        for node in el.findall(".//" + q(t)):
            parent_map.get(node) is not None and parent_map[node].remove(node)


def parse_fragment(xml: str):
    wrapper = f'<w:__wrap xmlns:w="{W}" xmlns:m="{M}" xmlns:r="{R}">{xml}</w:__wrap>'
    return list(ET.fromstring(wrapper))


def png_size(path: Path):
    with open(path, "rb") as f:
        head = f.read(33)
    w, h = struct.unpack(">II", head[16:24])
    return w, h


# ---------------------------------------------------------------------------
# figures, captions, tables, formulas
# ---------------------------------------------------------------------------


def figure_blocks(stem: str, caption: str, fig_idx: int, doc_pr_id: int):
    """Centered image paragraph + caption paragraph with a SEQ field."""
    px_w, px_h = png_size(FIGDIR / f"{stem}.png")
    w_in, h_in = px_w / DPI, px_h / DPI
    scale = min(MAX_W_IN / w_in, MAX_H_IN / h_in, 1.0)
    w_in, h_in = w_in * scale, h_in * scale
    cx, cy = int(w_in * 914400), int(h_in * 914400)
    rid = f"rIdFig{fig_idx}"
    target = f"media/image{fig_idx}.png"

    p = ET.Element(q("w:p"))
    p.append(make_ppr(keep_next=True, spacing=360, jc="center"))
    run = ET.SubElement(p, q("w:r"))
    rpr = make_rpr()
    sub(rpr, "w:noProof")
    run.append(rpr)
    drawing_xml = (
        f'<w:drawing xmlns:w="{W}" xmlns:wp="{WP}" xmlns:a="{A}" xmlns:pic="{PIC}" '
        f'xmlns:r="{R}" xmlns:w14="{W14}">'
        f'<wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="{doc_pr_id}" name="图片 {doc_pr_id}"/>'
        f'<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{doc_pr_id}" name="{target}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        f'</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing>'
    )
    run.append(ET.fromstring(drawing_xml))

    cap = ET.Element(q("w:p"))
    cap.append(make_ppr(pstyle="a5", jc="center"))
    cap.append(make_run("图 "))
    # SEQ field runs
    rb = ET.SubElement(cap, q("w:r"))
    ET.SubElement(rb, q("w:fldChar")).set(q("w:fldCharType"), "begin")
    ri = ET.SubElement(cap, q("w:r"))
    it = ET.SubElement(ri, q("w:instrText"))
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = " SEQ 图 \\* ARABIC "
    rs = ET.SubElement(cap, q("w:r"))
    ET.SubElement(rs, q("w:fldChar")).set(q("w:fldCharType"), "separate")
    rt = ET.SubElement(cap, q("w:r"))
    rpr_t = make_rpr()
    sub(rpr_t, "w:noProof")
    rt.append(rpr_t)
    tt = sub(rt, "w:t")
    tt.text = str(fig_idx)
    re_ = ET.SubElement(cap, q("w:r"))
    ET.SubElement(re_, q("w:fldChar")).set(q("w:fldCharType"), "end")
    add_text_runs(cap, caption)
    return [p, cap]


def caption_para(kind: str, caption: str, idx: int):
    cap = ET.Element(q("w:p"))
    cap.append(make_ppr(pstyle="a5", keep_next=True, jc="center"))
    cap.append(make_run(kind + " "))
    rb = ET.SubElement(cap, q("w:r"))
    ET.SubElement(rb, q("w:fldChar")).set(q("w:fldCharType"), "begin")
    ri = ET.SubElement(cap, q("w:r"))
    it = ET.SubElement(ri, q("w:instrText"))
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = f" SEQ {kind} \\* ARABIC "
    rs = ET.SubElement(cap, q("w:r"))
    ET.SubElement(rs, q("w:fldChar")).set(q("w:fldCharType"), "separate")
    rt = ET.SubElement(cap, q("w:r"))
    rpr_t = make_rpr()
    sub(rpr_t, "w:noProof")
    rt.append(rpr_t)
    sub(rt, "w:t").text = str(idx)
    re_ = ET.SubElement(cap, q("w:r"))
    ET.SubElement(re_, q("w:fldChar")).set(q("w:fldCharType"), "end")
    add_text_runs(cap, caption)
    return cap


def build_table(header, rows, widths, *, font_size=18, top_level=False):
    tbl = ET.Element(q("w:tbl"))
    tblpr = ET.SubElement(tbl, q("w:tblPr"))
    tw = sub(tblpr, "w:tblW")
    tw.set(q("w:w"), str(sum(widths)))
    tw.set(q("w:type"), "dxa")
    sub(tblpr, "w:jc").set(q("w:val"), "center")
    borders = sub(tblpr, "w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = sub(borders, "w:" + edge)
        b.set(q("w:val"), "single")
        b.set(q("w:sz"), "4")
        b.set(q("w:space"), "0")
        b.set(q("w:color"), "auto")
    layout = sub(tblpr, "w:tblLayout")
    layout.set(q("w:type"), "fixed")
    look = sub(tblpr, "w:tblLook")
    look.set(q("w:val"), "04A0")
    look.set(q("w:firstRow"), "1")
    look.set(q("w:lastRow"), "0")
    look.set(q("w:firstColumn"), "1")
    look.set(q("w:lastColumn"), "0")
    look.set(q("w:noHBand"), "0")
    look.set(q("w:noVBand"), "1")
    grid = ET.SubElement(tbl, q("w:tblGrid"))
    for wd in widths:
        sub(grid, "w:gridCol").set(q("w:w"), str(wd))

    def row(cells, header_row=False):
        tr = ET.SubElement(tbl, q("w:tr"))
        trpr = ET.SubElement(tr, q("w:trPr"))
        sub(trpr, "w:cantSplit")
        if header_row:
            sub(trpr, "w:tblHeader")
        for ci, text in enumerate(cells):
            tc = ET.SubElement(tr, q("w:tc"))
            tcpr = ET.SubElement(tc, q("w:tcPr"))
            cw = sub(tcpr, "w:tcW")
            cw.set(q("w:w"), str(widths[ci]))
            cw.set(q("w:type"), "dxa")
            if header_row:
                shd = sub(tcpr, "w:shd")
                shd.set(q("w:val"), "clear")
                shd.set(q("w:color"), "auto")
                shd.set(q("w:fill"), "F2F2F2")
            sub(tcpr, "w:vAlign").set(q("w:val"), "center")
            p = ET.SubElement(tc, q("w:p"))
            p.append(make_ppr(spacing=240, jc="center" if header_row else "left"))
            add_text_runs(p, text, bold=header_row, size=font_size)
        return tr

    row(header, header_row=True)
    for r in rows:
        row(r)
    return tbl


# ---------------------------------------------------------------------------
# section content generation
# ---------------------------------------------------------------------------


class Renderer:
    def __init__(self):
        self.fig_idx = 0
        self.tbl_idx = 0
        self.doc_pr = 100
        self.new_nums = 0
        self.fig_files = []          # (rid, target, path)

    def next_num(self):
        self.new_nums += 1
        return 100 + self.new_nums

    def render(self, blocks):
        out = []
        prev_list = False
        for kind, *args in blocks:
            if kind == "p":
                out.append(para(args[0], ind={"firstLineChars": 200, "firstLine": 420}))
                prev_list = False
            elif kind == "ph":
                out.append(para(args[0], ind={"firstLineChars": 200, "firstLine": 420},
                                bold=True, keep_next=True))
                prev_list = False
            elif kind == "s":
                out.append(para(args[0], keep_next=True, bold=True,
                                fonts={"ascii": "宋体", "hAnsi": "宋体"}))
                prev_list = False
            elif kind == "ip":
                out.append(para(args[0], ind={"left": 420, "firstLineChars": 0,
                                              "firstLine": 0}))
                prev_list = False
            elif kind == "n2":
                out.append(para(args[0], ind={"left": 840, "hanging": 420}))
                prev_list = False
            elif kind == "li":
                num = self.next_num() if not prev_list else out_num_of(out)
                out.append(para(args[0], pstyle="af7", num=(num, 0), spacing=360,
                                ind={"firstLineChars": 0, "firstLine": 0}))
                prev_list = True
            elif kind == "fig":
                stem, caption = args[0]
                self.fig_idx += 1
                self.doc_pr += 1
                self.fig_files.append((f"rIdFig{self.fig_idx}",
                                       f"media/image{self.fig_idx}.png",
                                       FIGDIR / f"{stem}.png"))
                out.extend(figure_blocks(stem, caption, self.fig_idx, self.doc_pr))
                prev_list = False
            elif kind == "tbl":
                caption, header, rows, widths = args
                self.tbl_idx += 1
                out.append(caption_para("表", caption, self.tbl_idx))
                out.append(build_table(header, rows, widths))
                out.append(para("", spacing=120, ind={"firstLineChars": 0,
                                                      "firstLine": 0}))
                prev_list = False
            elif kind == "math":
                p = ET.Element(q("w:p"))
                p.append(make_ppr(spacing=360, jc="center"))
                p.extend(parse_fragment(args[0]))
                out.append(p)
                prev_list = False
            else:
                raise ValueError(f"unknown block kind {kind}")
        return out


def out_num_of(out):
    """numId of the most recent list paragraph."""
    for el in reversed(out):
        ppr = el.find(q("w:pPr"))
        if ppr is None:
            continue
        numpr = ppr.find(q("w:numPr"))
        if numpr is not None:
            return int(numpr.find(q("w:numId")).get(q("w:val")))
    raise RuntimeError("no list yet")


# ---------------------------------------------------------------------------
# template surgery
# ---------------------------------------------------------------------------


def set_cell_text(cell, text, color=None):
    """Replace the text of a form-table cell, keeping its paragraph formatting."""
    paras = cell.findall(q("w:p"))
    first = paras[0]
    for extra in paras[1:]:
        cell.remove(extra)
    for r in first.findall(q("w:r")):
        first.remove(r)
    for t in ("w:hyperlink", "w:sdt"):
        for node in first.findall(q(t)):
            first.remove(node)
    r = ET.Element(q("w:r"))
    rpr = make_rpr(color=color)
    if len(rpr):
        r.append(rpr)
    t = sub(r, "w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    ppr = first.find(q("w:pPr"))
    first.insert(list(first).index(ppr) + 1 if ppr is not None else 0, r)


def cell_of(table, ri, ci):
    return table.findall(q("w:tr"))[ri].findall(q("w:tc"))[ci]


def edit_form_table(tbl):
    # fixed-height rows would clip filled text: switch them to atLeast
    for tr in tbl.findall(q("w:tr")):
        trpr = tr.find(q("w:trPr"))
        if trpr is None:
            continue
        for h in trpr.findall(q("w:trHeight")):
            if h.get(q("w:hRule")) == "exact":
                h.set(q("w:hRule"), "atLeast")

    set_cell_text(cell_of(tbl, 0, 1), "待填写", color=FILL_RED)          # 申请人
    set_cell_text(cell_of(tbl, 2, 1), C.TITLE)                            # 交底书名称
    set_cell_text(cell_of(tbl, 3, 3), "发明专利")                         # 申请类型
    set_cell_text(cell_of(tbl, 5, 1), "待填写", color=FILL_RED)          # 所属部门及负责人
    set_cell_text(cell_of(tbl, 7, 1), "待填写", color=FILL_RED)          # 发明完成地点
    set_cell_text(cell_of(tbl, 8, 1), "待填写", color=FILL_RED)          # 交底书撰写人
    set_cell_text(cell_of(tbl, 8, 3), "待填写", color=FILL_RED)          # 电话
    set_cell_text(cell_of(tbl, 9, 3), "待填写", color=FILL_RED)          # 邮箱

    # 涉及合作开发 checkbox -> unchecked
    box_cell = cell_of(tbl, 7, 3)
    for t in box_cell.findall(".//" + q("w:t")):
        t.text = "☐"
    for checked in box_cell.findall(".//" + q("w14:checked")):
        checked.set(q("w14:val"), "0")


def keep_heading_and_guidance(cell):
    """Keep the section heading + green guidance paragraphs, drop the rest."""
    keep = []
    for child in list(cell):
        if child.tag in (q("w:tcPr"),):
            continue
        if child.tag != q("w:p"):
            continue
        xml = ET.tostring(child, encoding="unicode")
        if not keep or f'w:val="{GREEN}"' in xml:
            keep.append(child)
            continue
        break
    keep_n = len(keep)
    for child in list(cell):
        if child.tag == q("w:tcPr"):
            continue
        cell.remove(child)
    for i, node in enumerate(keep):
        strip_tags(node, "w:lastRenderedPageBreak", "w:bookmarkStart",
                   "w:bookmarkEnd", "w:proofErr")
        cell.insert(i + 1 if cell.find(q("w:tcPr")) is not None else i, node)
    return keep_n


# ---------------------------------------------------------------------------
# attachments
# ---------------------------------------------------------------------------


def attachment_heading(text):
    p = para(keep_next=True, spacing=360)
    add_text_runs(p, text, bold=True, underline=True, size=28)
    return p


def attachment_subheading(text):
    return para(text, keep_next=True, bold=True, size=24, spacing=360)


def claims_blocks(claims):
    out = []
    for head, subs in claims:
        out.append(para(head))
        for s in subs:
            out.append(para(s, ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    return out


def build_attachments(rnd: Renderer, page_break_p):
    out = []
    # ---- attachment 1: claims + abstract
    out.append(copy.deepcopy(page_break_p))
    out.append(attachment_heading("附件1　权利要求书及说明书摘要（建议稿，供专利代理人参考）"))
    out.append(para("以下内容为建议稿，用于向专利代理人说明拟保护范围的构思，最终以代理师撰写的申请文件为准。"
                    "发明名称备选："))
    for i, name in enumerate(C.ALT_NAMES, 1):
        out.append(para(f"{i}）{name}；", ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（一）权利要求书（建议稿）"))
    out.extend(claims_blocks(C.CLAIMS))
    out.append(attachment_subheading("（二）说明书摘要（建议稿）"))
    out.append(para(C.ABSTRACT))

    # ---- attachment 2: search + drafting tips
    out.append(copy.deepcopy(page_break_p))
    out.append(attachment_heading("附件2　现有技术检索情况及撰写提示"))
    out.append(attachment_subheading("（一）最接近的现有技术论文"))
    for item in C.SEARCH_PAPERS:
        out.append(para(item, ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（二）最接近的专利文献"))
    for item in C.SEARCH_PATENTS:
        out.append(para(item, ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（三）检索范围与结论"))
    for item in C.SEARCH_SCOPE:
        out.append(para(item, ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（四）撰写提示"))
    for i, item in enumerate(C.DRAFTING_TIPS, 1):
        out.append(para(f"{i}）{item}", ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))

    # ---- attachment 3: pending items + indexes
    out.append(copy.deepcopy(page_break_p))
    out.append(attachment_heading("附件3　待补充事项及数据与代码索引"))
    out.append(attachment_subheading("（一）待补充事项"))
    for i, item in enumerate(C.PENDING, 1):
        out.append(para(f"{i}）{item}", ind={"left": 420, "firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（二）实验数据来源（相对工程根目录）"))
    rnd.tbl_idx += 1
    out.append(caption_para("表", "实验数据来源", rnd.tbl_idx))
    out.append(build_table(["数据", "路径"], C.DATA_SOURCES, [3200, 5800]))
    out.append(para("", spacing=120, ind={"firstLineChars": 0, "firstLine": 0}))
    out.append(attachment_subheading("（三）相关代码位置（相对仓库根目录）"))
    rnd.tbl_idx += 1
    out.append(caption_para("表", "相关代码位置", rnd.tbl_idx))
    out.append(build_table(["模块", "文件"], C.CODE_LOCATIONS, [3000, 6000]))
    out.append(para("", spacing=120, ind={"firstLineChars": 0, "firstLine": 0}))
    return out


# ---------------------------------------------------------------------------
# package assembly
# ---------------------------------------------------------------------------


def main():
    raw_tpl = TEMPLATE.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw_tpl)) as z:
        parts = {n: z.read(n) for n in z.namelist()}

    raw_doc = parts["word/document.xml"].decode("utf-8")
    register_all_namespaces(raw_doc)
    root = ET.fromstring(raw_doc)
    body = root.find(q("w:body"))

    form_tbl = body.findall(q("w:tbl"))[0]
    body_tbl = body.findall(q("w:tbl"))[1]
    edit_form_table(form_tbl)

    rnd = Renderer()
    rows = body_tbl.findall(q("w:tr"))
    sec_keys = ["sec1", "sec2", "sec3", "sec4", "sec5"]
    for ri, key in enumerate(sec_keys):
        cell = rows[ri].find(q("w:tc"))
        keep_heading_and_guidance(cell)
        for el in rnd.render(C.SECTIONS[key]):
            cell.append(el)

    # section 6 (search sites) is kept verbatim from the template.
    # reuse the template's own page-break paragraph (the one between the form
    # table and the body table) for the attachments, and drop the leftover
    # "|-" artifact paragraph after the body table
    page_break_p = None
    for child in body.findall(q("w:p")):
        br = child.find(".//" + q("w:br"))
        if br is not None and br.get(q("w:type")) == "page":
            page_break_p = child
            break
    if page_break_p is None:
        raise RuntimeError("template page-break paragraph not found")
    for child in list(body.findall(q("w:p"))):
        if child is page_break_p:
            continue
        txt = "".join(t.text or "" for t in child.iter(q("w:t")))
        if txt.strip() == "|-":
            body.remove(child)

    # keep section-5/6 rows intact; insert attachments after the last table row's
    # table, i.e. before sectPr
    sectpr = body.find(q("w:sectPr"))
    for el in build_attachments(rnd, page_break_p):
        body.insert(list(body).index(sectpr), el)

    # ---- numbering: register new list ids on abstractNum 2
    numbering = parts["word/numbering.xml"].decode("utf-8")
    assert 'w:abstractNumId="2"' in numbering
    additions = []
    for k in range(1, rnd.new_nums + 1):
        additions.append(
            f'<w:num w:numId="{100 + k}"><w:abstractNumId w:val="2"/>'
            f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>'
            f'<w:lvlOverride w:ilvl="1"><w:startOverride w:val="1"/></w:lvlOverride>'
            f'</w:num>')
    numbering = numbering.replace("</w:numbering>", "".join(additions) + "</w:numbering>")
    parts["word/numbering.xml"] = numbering.encode("utf-8")

    # ---- relationships & media for the figures
    rels = parts["word/_rels/document.xml.rels"].decode("utf-8")
    rels = re.sub(r'<Relationship Id="rId(?:8|9|1[0-2])" [^>]*/>', "", rels)
    add_rel = "".join(
        f'<Relationship Id="{rid}" '
        f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        f'Target="{target}"/>'
        for rid, target, _ in rnd.fig_files
    )
    rels = rels.replace("</Relationships>", add_rel + "</Relationships>")
    parts["word/_rels/document.xml.rels"] = rels.encode("utf-8")

    for old in ("image1.png", "image2.png", "image3.png", "image4.png", "image5.png"):
        parts.pop(f"word/media/{old}", None)
    for rid, target, path in rnd.fig_files:
        parts["word/" + target] = path.read_bytes()

    # ---- serialize document.xml, restoring the original root tag & declaration.
    # ElementTree hoists every used namespace onto the root element; keep the
    # template's original declarations and merge in anything still missing.
    new_doc = ET.tostring(root, encoding="unicode")
    orig_decl = raw_doc[:raw_doc.index("?>") + 2]
    _i = raw_doc.index("<w:document")
    orig_root_tag = raw_doc[_i:raw_doc.index(">", _i) + 1]
    declared = set(re.findall(r'xmlns:([A-Za-z0-9]+)="', orig_root_tag))
    used = set(re.findall(r'</?([A-Za-z0-9]+):', new_doc))
    used |= set(re.findall(r'\s([A-Za-z0-9]+):[A-Za-z0-9]+="', new_doc))
    used -= {"xmlns"}
    extra = []
    for pfx in sorted(used - declared - {"xml"}):
        uri = NS.get(pfx)
        if uri is None:
            raise RuntimeError(f"undeclared prefix {pfx}")
        extra.append(f'xmlns:{pfx}="{uri}"')
    if extra:
        merged = orig_root_tag.replace(
            " mc:Ignorable=", " " + " ".join(extra) + " mc:Ignorable=", 1)
        if merged == orig_root_tag:
            merged = orig_root_tag[:-1] + " " + " ".join(extra) + ">"
        orig_root_tag = merged
    new_doc = re.sub(r"^<\?xml[^>]*\?>", lambda m: orig_decl, new_doc)
    new_doc = re.sub(r"<w:document[^>]*>", lambda m: orig_root_tag, new_doc, count=1)
    parts["word/document.xml"] = new_doc.encode("utf-8")

    # ---- core properties
    core = parts["docProps/core.xml"].decode("utf-8")
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = re.sub(r"<dc:title>.*?</dc:title>",
                  f"<dc:title>技术交底书：{C.TITLE}</dc:title>", core, flags=re.S)
    core = re.sub(r'(<dcterms:modified[^>]*>).*?(</dcterms:modified>)',
                  r"\g<1>" + now + r"\g<2>", core, flags=re.S)
    parts["docProps/core.xml"] = core.encode("utf-8")

    # ---- write
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    print(f"wrote {OUT}")
    print(f"figures: {rnd.fig_idx}, tables: {rnd.tbl_idx}, new lists: {rnd.new_nums}")


if __name__ == "__main__":
    main()
