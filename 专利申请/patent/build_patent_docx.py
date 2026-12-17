#!/usr/bin/env python3
"""Build a formatted Chinese patent disclosure DOCX from the Markdown source."""

from __future__ import annotations

import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


BASE = Path(__file__).resolve().parent
SOURCE = BASE / "resub_ml_patent_disclosure_2026_11_24.md"
COVER = BASE / "cover.md"
RAW_DOCX = BASE / "_raw_patent_disclosure.docx"
OUTPUT_DOCX = BASE / "resub_ml_patent_disclosure_2026_11_24.docx"

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"w": W, "r": R}

ET.register_namespace("w", W)
ET.register_namespace("r", R)


def qn(tag: str) -> str:
    prefix, local = tag.split(":")
    return f"{{{NS[prefix]}}}{local}"


def read_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    title: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if title is not None:
                sections.append((title, "\n".join(lines).strip()))
            title = line[3:].strip()
            lines = []
        elif title is not None:
            lines.append(line)
    if title is not None:
        sections.append((title, "\n".join(lines).strip()))
    return sections


def demote_markdown_headings(body: str) -> str:
    out: list[str] = []
    in_code = False
    for line in body.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^#{3,5} ", line):
            line = "#" + line
        out.append(line)
    return "\n".join(out)


def renumber_heading(body: str, old: str, new: str) -> str:
    return body.replace(f"### {old}", f"### {new}").replace(
        f"#### {old}", f"#### {new}"
    ).replace(f"##### {old}", f"##### {new}")


ABSTRACT = """本发明公开一种基于重替换搜索中间状态的低开销在线剪枝方法、电子设计自动化工具及计算机可读存储介质。该方法在 AIG 重替换的 DivsS 和 Divs1 之后、Divs12/DivsD/Divs2 之前设置 Late gate，采集前序搜索已经计算出的 unate/binate 桶大小、MFFC 大小、divisor 数量、目标节点层级、required level、level slack、真值表 popcount 等中间状态特征；利用当前 pass 前 N 个门控调用的统计量进行因果在线归一化；输入轻量树模型得到剩余深搜产生正实际节点增益的概率；当概率低于阈值且满足成本启用条件时跳过剩余深搜，否则继续搜索并更新网络。该方法保留便宜且高成功率的早期搜索，只剪昂贵低收益的剩余深搜，降低逻辑综合运行时间，并通过小 pass 旁路、级联门控、shadow/apply 一致性和模型校验控制 QoR 与部署风险。"""


def build_body_markdown() -> str:
    sections = dict(read_sections(SOURCE.read_text(encoding="utf-8")))
    expected = [
        "一、发明名称",
        "二、技术领域",
        "三、背景技术",
        "四、发明目的",
        "五、技术方案",
        "六、有益效果",
        "七、具体实施方式",
        "八、权利要求书（建议稿）",
        "九、附图说明",
        "十、检索与规避提示",
        "十一、待补充事项",
        "附录 A：实验数据来源",
        "附录 B：代码位置",
    ]
    missing = [name for name in expected if name not in sections]
    if missing:
        raise RuntimeError(f"Missing Markdown sections: {missing}")

    purpose = sections["四、发明目的"]
    solution = demote_markdown_headings(sections["五、技术方案"])
    solution = re.sub(r"^#### 5\.(\d+)", r"#### 4.2.\1", solution, flags=re.M)
    solution = re.sub(r"^##### 5\.(\d+)\.(\d+)", r"##### 4.2.\1.\2", solution, flags=re.M)
    effects = demote_markdown_headings(sections["六、有益效果"])
    effects = re.sub(r"^#### 6\.(\d+)", r"#### 4.3.\1", effects, flags=re.M)

    search = sections["十、检索与规避提示"]
    search = renumber_heading(search, "10.1", "9.1")
    search = renumber_heading(search, "10.2", "9.2")
    search = renumber_heading(search, "10.3", "9.3")

    toc = """## 目录

1. 发明名称

2. 技术领域

3. 背景技术

4. 发明内容

5. 附图说明

6. 具体实施方式

7. 权利要求书

8. 说明书摘要

9. 现有技术检索情况

10. 待补充事项

附录 A 实验数据来源

附录 B 代码位置

```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```
"""

    parts = [
        toc,
        f"## 一、发明名称\n\n{sections['一、发明名称']}",
        f"## 二、技术领域\n\n{sections['二、技术领域']}",
        f"## 三、背景技术\n\n{sections['三、背景技术']}",
        "## 四、发明内容\n\n### 4.1 发明目的\n\n" + purpose,
        "### 4.2 技术方案\n\n" + solution,
        "### 4.3 有益效果\n\n" + effects,
        f"## 五、附图说明\n\n{sections['九、附图说明']}",
        f"## 六、具体实施方式\n\n{sections['七、具体实施方式']}",
        f"## 七、权利要求书\n\n{sections['八、权利要求书（建议稿）']}",
        f"## 八、说明书摘要\n\n{ABSTRACT}",
        f"## 九、现有技术检索情况\n\n{search}",
        f"## 十、待补充事项\n\n{sections['十一、待补充事项']}",
        f"## 附录 A：实验数据来源\n\n{sections['附录 A：实验数据来源']}",
        f"## 附录 B：代码位置\n\n{sections['附录 B：代码位置']}",
    ]
    return "\n\n".join(parts).strip() + "\n"


def run_pandoc(body_markdown: str) -> None:
    cmd = [
        "pandoc",
        str(COVER),
        "-",
        "--shift-heading-level-by=-1",
        "--metadata",
        "lang=zh-CN",
        "-o",
        str(RAW_DOCX),
    ]
    proc = subprocess.run(cmd, input=body_markdown, text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Pandoc failed:\n{proc.stderr}")


def set_or_add(parent: ET.Element, tag: str, **attrs) -> ET.Element:
    el = parent.find(qn(tag))
    if el is None:
        el = ET.SubElement(parent, qn(tag))
    for key, value in attrs.items():
        el.set(qn(key), str(value))
    return el


def style_by_id(root: ET.Element, style_id: str) -> ET.Element | None:
    for style in root.findall("w:style", NS):
        if style.get(qn("w:styleId")) == style_id:
            return style
    return None


def ensure_style(root: ET.Element, style_id: str, name: str, style_type: str = "paragraph") -> ET.Element:
    style = style_by_id(root, style_id)
    if style is not None:
        return style
    style = ET.SubElement(root, qn("w:style"))
    style.set(qn("w:type"), style_type)
    style.set(qn("w:styleId"), style_id)
    name_el = ET.SubElement(style, qn("w:name"))
    name_el.set(qn("w:val"), name)
    ET.SubElement(style, qn("w:qFormat"))
    return style


def clear_style_formatting(style: ET.Element) -> None:
    for child in list(style):
        if child.tag in {
            qn("w:pPr"),
            qn("w:rPr"),
            qn("w:tblPr"),
            qn("w:trPr"),
            qn("w:tcPr"),
            qn("w:tblStylePr"),
        }:
            style.remove(child)


def set_run_fonts(rpr: ET.Element, east_asia: str, ascii_font: str = "Times New Roman") -> None:
    fonts = set_or_add(rpr, "w:rFonts")
    fonts.set(qn("w:ascii"), ascii_font)
    fonts.set(qn("w:hAnsi"), ascii_font)
    fonts.set(qn("w:eastAsia"), east_asia)
    fonts.set(qn("w:cs"), ascii_font)


def set_style_font(style: ET.Element, east_asia: str, size_half_points: int, bold: bool = False) -> None:
    rpr = style.find("w:rPr", NS)
    if rpr is None:
        rpr = ET.SubElement(style, qn("w:rPr"))
    set_run_fonts(rpr, east_asia)
    set_or_add(rpr, "w:sz", **{"w:val": size_half_points})
    set_or_add(rpr, "w:szCs", **{"w:val": size_half_points})
    if bold:
        set_or_add(rpr, "w:b")
        set_or_add(rpr, "w:bCs")


def set_style_paragraph(
    style: ET.Element,
    *,
    before: int = 0,
    after: int = 0,
    line: int = 360,
    align: str = "both",
    first_line: int | None = 420,
    keep_next: bool = False,
    outline: int | None = None,
) -> None:
    ppr = style.find("w:pPr", NS)
    if ppr is None:
        ppr = ET.SubElement(style, qn("w:pPr"))
    for child in list(ppr):
        ppr.remove(child)
    spacing = set_or_add(ppr, "w:spacing")
    spacing.set(qn("w:before"), str(before))
    spacing.set(qn("w:after"), str(after))
    spacing.set(qn("w:line"), str(line))
    spacing.set(qn("w:lineRule"), "auto")
    set_or_add(ppr, "w:jc", **{"w:val": align})
    if first_line is not None:
        ind = set_or_add(ppr, "w:ind")
        ind.set(qn("w:firstLine"), str(first_line))
    if keep_next:
        set_or_add(ppr, "w:keepNext")
        set_or_add(ppr, "w:keepLines")
    if outline is not None:
        set_or_add(ppr, "w:outlineLvl", **{"w:val": outline})


def add_table_borders(tbl_pr: ET.Element) -> None:
    borders = set_or_add(tbl_pr, "w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = set_or_add(borders, f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "808080")


def configure_styles(xml_bytes: bytes) -> bytes:
    root = ET.fromstring(xml_bytes)
    styles = root

    # Document defaults: Chinese Song, 10.5 pt, 1.5 line spacing.
    rpr_default = root.find("w:docDefaults/w:rPrDefault/w:rPr", NS)
    if rpr_default is not None:
        set_run_fonts(rpr_default, "宋体")
        set_or_add(rpr_default, "w:sz", **{"w:val": 21})
        set_or_add(rpr_default, "w:szCs", **{"w:val": 21})
        lang = set_or_add(rpr_default, "w:lang")
        lang.set(qn("w:val"), "zh-CN")
        lang.set(qn("w:eastAsia"), "zh-CN")
    ppr_default = root.find("w:docDefaults/w:pPrDefault/w:pPr", NS)
    if ppr_default is not None:
        spacing = set_or_add(ppr_default, "w:spacing")
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), "360")
        spacing.set(qn("w:lineRule"), "auto")

    normal = style_by_id(styles, "Normal")
    if normal is not None:
        set_style_font(normal, "宋体", 21)
        set_style_paragraph(normal, before=0, after=0, line=360, align="both", first_line=420)

    body = style_by_id(styles, "BodyText")
    if body is not None:
        set_style_font(body, "宋体", 21)
        set_style_paragraph(body, before=0, after=120, line=360, align="both", first_line=420)

    first = style_by_id(styles, "FirstParagraph")
    if first is not None:
        set_style_font(first, "宋体", 21)
        set_style_paragraph(first, before=0, after=120, line=360, align="both", first_line=420)

    compact = style_by_id(styles, "Compact")
    if compact is not None:
        set_style_font(compact, "宋体", 21)
        set_style_paragraph(compact, before=0, after=60, line=300, align="left", first_line=None)

    heading_specs = {
        "Heading1": ("黑体", 32, 360, 180, 0),
        "Heading2": ("黑体", 28, 240, 120, 1),
        "Heading3": ("黑体", 24, 180, 80, 2),
        "Heading4": ("黑体", 21, 120, 60, 3),
    }
    for style_id, (font, size, before, after, outline) in heading_specs.items():
        style = style_by_id(styles, style_id)
        if style is not None:
            clear_style_formatting(style)
            set_style_font(style, font, size, bold=True)
            set_style_paragraph(
                style,
                before=before,
                after=after,
                line=300,
                align="left",
                first_line=None,
                keep_next=True,
                outline=outline,
            )

    title = style_by_id(styles, "Title")
    if title is not None:
        set_style_font(title, "黑体", 44, bold=True)
        set_style_paragraph(title, before=0, after=120, line=300, align="center", first_line=None)

    subtitle = style_by_id(styles, "Subtitle")
    if subtitle is not None:
        set_style_font(subtitle, "楷体", 28, bold=False)
        set_style_paragraph(subtitle, before=0, after=240, line=300, align="center", first_line=None)

    toc_heading = style_by_id(styles, "TOCHeading")
    if toc_heading is not None:
        set_style_font(toc_heading, "黑体", 32, bold=True)
        set_style_paragraph(toc_heading, before=0, after=240, line=300, align="center", first_line=None)

    caption = style_by_id(styles, "Caption")
    if caption is not None:
        set_style_font(caption, "宋体", 18)
        set_style_paragraph(caption, before=60, after=60, line=240, align="center", first_line=None)

    # Cover styles used by custom-style divs in cover.md.
    cover_title = ensure_style(styles, "CoverTitle", "Cover Title")
    clear_style_formatting(cover_title)
    set_style_font(cover_title, "黑体", 52, bold=True)
    set_style_paragraph(cover_title, before=2400, after=600, line=300, align="center", first_line=None)

    cover_subtitle = ensure_style(styles, "CoverSubtitle", "Cover Subtitle")
    clear_style_formatting(cover_subtitle)
    set_style_font(cover_subtitle, "楷体", 32, bold=False)
    set_style_paragraph(cover_subtitle, before=0, after=600, line=360, align="center", first_line=None)

    cover_note = ensure_style(styles, "CoverNote", "Cover Note")
    clear_style_formatting(cover_note)
    set_style_font(cover_note, "宋体", 21)
    set_style_paragraph(cover_note, before=0, after=600, line=300, align="center", first_line=None)
    rpr = cover_note.find("w:rPr", NS)
    color = set_or_add(rpr, "w:color")
    color.set(qn("w:val"), "808080")

    cover_meta = ensure_style(styles, "CoverMeta", "Cover Meta")
    clear_style_formatting(cover_meta)
    set_style_font(cover_meta, "宋体", 21)
    set_style_paragraph(cover_meta, before=0, after=80, line=300, align="left", first_line=None)

    table_text = ensure_style(styles, "TableText", "Table Text")
    clear_style_formatting(table_text)
    set_style_font(table_text, "宋体", 18)
    set_style_paragraph(table_text, before=0, after=0, line=240, align="left", first_line=None)

    source = ensure_style(styles, "SourceCode", "Source Code")
    clear_style_formatting(source)
    set_style_font(source, "宋体", 17)
    set_style_paragraph(source, before=0, after=0, line=240, align="left", first_line=None, keep_next=False)
    ppr = source.find("w:pPr", NS)
    shd = set_or_add(ppr, "w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "F7F7F7")

    verbatim = style_by_id(styles, "VerbatimChar")
    if verbatim is not None:
        rpr = verbatim.find("w:rPr", NS)
        if rpr is None:
            rpr = ET.SubElement(verbatim, qn("w:rPr"))
        set_run_fonts(rpr, "宋体", "Consolas")
        set_or_add(rpr, "w:sz", **{"w:val": 17})
        set_or_add(rpr, "w:szCs", **{"w:val": 17})

    table = style_by_id(styles, "Table")
    if table is not None:
        clear_style_formatting(table)
        rpr = ET.SubElement(table, qn("w:rPr"))
        set_or_add(rpr, "w:sz", **{"w:val": 18})
        set_or_add(rpr, "w:szCs", **{"w:val": 18})
        tbl_pr = ET.SubElement(table, qn("w:tblPr"))
        set_or_add(tbl_pr, "w:tblW", **{"w:w": 5000, "w:type": "pct"})
        set_or_add(tbl_pr, "w:jc", **{"w:val": "center"})
        add_table_borders(tbl_pr)
        cell_mar = set_or_add(tbl_pr, "w:tblCellMar")
        for edge, width in (("top", 40), ("left", 80), ("bottom", 40), ("right", 80)):
            el = set_or_add(cell_mar, f"w:{edge}")
            el.set(qn("w:w"), str(width))
            el.set(qn("w:type"), "dxa")

    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def format_tables(document_root: ET.Element) -> None:
    for table in document_root.findall(".//w:tbl", NS):
        tbl_pr = table.find("w:tblPr", NS)
        if tbl_pr is None:
            tbl_pr = ET.Element(qn("w:tblPr"))
            table.insert(0, tbl_pr)
        set_or_add(tbl_pr, "w:tblW", **{"w:w": 5000, "w:type": "pct"})
        set_or_add(tbl_pr, "w:jc", **{"w:val": "center"})
        set_or_add(tbl_pr, "w:tblLayout", **{"w:type": "autofit"})

        first_row = table.find("w:tr", NS)
        header_text = ""
        if first_row is not None:
            header_text = "".join(
                t.text or "" for t in first_row.findall(".//w:t", NS)
            )

        widths: list[int] | None = None
        if "工程效果" in header_text:
            widths = [2600, 2600, 3106]
        elif "数据" in header_text or "模块" in header_text:
            widths = [2200, 6106]
        elif len(table.findall("w:tr", NS)[0].findall("w:tc", NS)) == 2:
            widths = [3600, 4706]

        if widths:
            grid = table.find("w:tblGrid", NS)
            if grid is not None:
                for grid_col, width in zip(grid.findall("w:gridCol", NS), widths):
                    grid_col.set(qn("w:w"), str(width))

        for row_idx, row in enumerate(table.findall("w:tr", NS)):
            if row_idx == 0:
                tr_pr = row.find("w:trPr", NS)
                if tr_pr is None:
                    tr_pr = ET.Element(qn("w:trPr"))
                    row.insert(0, tr_pr)
                set_or_add(tr_pr, "w:tblHeader")

            for cell_idx, cell in enumerate(row.findall("w:tc", NS)):
                tc_pr = cell.find("w:tcPr", NS)
                if tc_pr is None:
                    tc_pr = ET.Element(qn("w:tcPr"))
                    cell.insert(0, tc_pr)
                if widths:
                    if cell_idx < len(widths):
                        tc_w = set_or_add(tc_pr, "w:tcW")
                        tc_w.set(qn("w:w"), str(widths[cell_idx]))
                        tc_w.set(qn("w:type"), "dxa")
                if row_idx == 0:
                    shd = set_or_add(tc_pr, "w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), "F2F2F2")
                for p in cell.findall("w:p", NS):
                    p_pr = p.find("w:pPr", NS)
                    if p_pr is None:
                        p_pr = ET.Element(qn("w:pPr"))
                        p.insert(0, p_pr)
                    p_style = set_or_add(p_pr, "w:pStyle")
                    p_style.set(qn("w:val"), "TableText")
                    if row_idx == 0:
                        for run in p.findall(".//w:r", NS):
                            r_pr = run.find("w:rPr", NS)
                            if r_pr is None:
                                r_pr = ET.Element(qn("w:rPr"))
                                run.insert(0, r_pr)
                            set_or_add(r_pr, "w:b")
                            set_or_add(r_pr, "w:bCs")


def configure_document(xml_bytes: bytes, header_rid: str, footer_rid: str, first_header_rid: str, first_footer_rid: str) -> bytes:
    root = ET.fromstring(xml_bytes)
    body = root.find("w:body", NS)
    if body is None:
        raise RuntimeError("document.xml has no body")

    sect_pr = body.find("w:sectPr", NS)
    if sect_pr is None:
        sect_pr = ET.SubElement(body, qn("w:sectPr"))

    # Remove existing page geometry/numbering; keep footnotePr.
    for tag in (
        "w:headerReference",
        "w:footerReference",
        "w:pgSz",
        "w:pgMar",
        "w:pgNumType",
        "w:cols",
        "w:titlePg",
        "w:docGrid",
    ):
        for el in sect_pr.findall(tag, NS):
            sect_pr.remove(el)

    # Header/footer references must precede footnotePr.
    insert_at = 0
    for el in sect_pr.findall("w:footnotePr", NS):
        insert_at = list(sect_pr).index(el)
        break
    refs = [
        ("w:headerReference", {"w:type": "default", "r:id": header_rid}),
        ("w:headerReference", {"w:type": "first", "r:id": first_header_rid}),
        ("w:footerReference", {"w:type": "default", "r:id": footer_rid}),
        ("w:footerReference", {"w:type": "first", "r:id": first_footer_rid}),
    ]
    for offset, (tag, attrs) in enumerate(refs):
        el = ET.Element(qn(tag))
        for key, value in attrs.items():
            el.set(qn(key), value)
        sect_pr.insert(insert_at + offset, el)

    pg_sz = ET.SubElement(sect_pr, qn("w:pgSz"))
    pg_sz.set(qn("w:w"), "11906")
    pg_sz.set(qn("w:h"), "16838")
    pg_mar = ET.SubElement(sect_pr, qn("w:pgMar"))
    for key, value in {
        "w:top": "1440",
        "w:right": "1800",
        "w:bottom": "1440",
        "w:left": "1800",
        "w:header": "720",
        "w:footer": "720",
        "w:gutter": "0",
    }.items():
        pg_mar.set(qn(key), value)
    pg_num = ET.SubElement(sect_pr, qn("w:pgNumType"))
    pg_num.set(qn("w:start"), "0")
    cols = ET.SubElement(sect_pr, qn("w:cols"))
    cols.set(qn("w:space"), "720")
    ET.SubElement(sect_pr, qn("w:titlePg"))
    doc_grid = ET.SubElement(sect_pr, qn("w:docGrid"))
    doc_grid.set(qn("w:linePitch"), "312")

    format_tables(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def header_xml() -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="{W}" xmlns:r="{R}">
  <w:p>
    <w:pPr><w:jc w:val="right"/></w:pPr>
    <w:r>
      <w:rPr>
        <w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体"/>
        <w:sz w:val="18"/><w:szCs w:val="18"/><w:color w:val="808080"/>
      </w:rPr>
      <w:t>专利交底书 | 商业秘密</w:t>
    </w:r>
  </w:p>
</w:hdr>
""".encode("utf-8")


def footer_xml() -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="{W}" xmlns:r="{R}">
  <w:p>
    <w:pPr><w:jc w:val="center"/></w:pPr>
    <w:r><w:fldChar w:fldCharType="begin"/></w:r>
    <w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>
    <w:r><w:fldChar w:fldCharType="separate"/></w:r>
    <w:r><w:t>1</w:t></w:r>
    <w:r><w:fldChar w:fldCharType="end"/></w:r>
  </w:p>
</w:ftr>
""".encode("utf-8")


def empty_header_xml() -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:hdr xmlns:w="{W}" xmlns:r="{R}"><w:p/></w:hdr>
""".encode("utf-8")


def empty_footer_xml() -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="{W}" xmlns:r="{R}"><w:p/></w:ftr>
""".encode("utf-8")


def postprocess_docx() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(RAW_DOCX, "r") as zin:
            zin.extractall(tmp_path)

        styles_path = tmp_path / "word" / "styles.xml"
        styles_path.write_bytes(configure_styles(styles_path.read_bytes()))

        document_path = tmp_path / "word" / "document.xml"
        document_path.write_bytes(
            configure_document(
                document_path.read_bytes(),
                header_rid="rId901",
                footer_rid="rId902",
                first_header_rid="rId903",
                first_footer_rid="rId904",
            )
        )

        (tmp_path / "word" / "header1.xml").write_bytes(header_xml())
        (tmp_path / "word" / "footer1.xml").write_bytes(footer_xml())
        (tmp_path / "word" / "header2.xml").write_bytes(empty_header_xml())
        (tmp_path / "word" / "footer2.xml").write_bytes(empty_footer_xml())

        content_types_path = tmp_path / "[Content_Types].xml"
        content_types = content_types_path.read_text(encoding="utf-8")
        overrides = """
  <Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
  <Override PartName="/word/header2.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>
  <Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
  <Override PartName="/word/footer2.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
"""
        content_types = content_types.replace("</Types>", overrides + "</Types>")
        content_types_path.write_text(content_types, encoding="utf-8")

        rels_path = tmp_path / "word" / "_rels" / "document.xml.rels"
        rels = rels_path.read_text(encoding="utf-8")
        relationships = """
  <Relationship Id="rId901" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>
  <Relationship Id="rId902" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
  <Relationship Id="rId903" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header2.xml"/>
  <Relationship Id="rId904" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer2.xml"/>
"""
        rels = rels.replace("</Relationships>", relationships + "</Relationships>")
        rels_path.write_text(rels, encoding="utf-8")

        core_path = tmp_path / "docProps" / "core.xml"
        core = core_path.read_text(encoding="utf-8")
        core = re.sub(r"<dc:title>.*?</dc:title>", "<dc:title>专利交底书：基于重替换搜索中间状态的低开销在线剪枝方法</dc:title>", core)
        core = re.sub(r"<dc:subject>.*?</dc:subject>", "<dc:subject>EDA 逻辑综合、AIG resubstitution、机器学习在线剪枝</dc:subject>", core)
        core = re.sub(r"<dc:creator>.*?</dc:creator>", "<dc:creator>待填写</dc:creator>", core)
        core = re.sub(r"<cp:keywords>.*?</cp:keywords>", "<cp:keywords>专利交底书; resub; AIG; LightGBM; EDA</cp:keywords>", core)
        core_path.write_text(core, encoding="utf-8")

        with zipfile.ZipFile(OUTPUT_DOCX, "w", zipfile.ZIP_DEFLATED) as zout:
            for path in sorted(tmp_path.rglob("*")):
                if path.is_file():
                    zout.write(path, path.relative_to(tmp_path).as_posix())


def main() -> None:
    body = build_body_markdown()
    run_pandoc(body)
    postprocess_docx()
    print(f"Wrote {OUTPUT_DOCX}")


if __name__ == "__main__":
    main()
