# -*- coding: utf-8 -*-
"""Extract text from the three disclosure docx files plus the revision notes."""
import sys, zipfile, re, os
from xml.etree import ElementTree as ET

NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
W = NS['w']

def para_text(p):
    parts = []
    for node in p.iter():
        tag = node.tag.split('}')[-1]
        if tag == 't' and node.text:
            parts.append(node.text)
        elif tag == 'tab':
            parts.append('\t')
        elif tag == 'br':
            parts.append('\n')
        elif tag == 'drawing':
            parts.append('[IMAGE]')
    return ''.join(parts)

def para_style(p, styles):
    pPr = p.find('w:pPr', NS)
    if pPr is not None:
        s = pPr.find('w:pStyle', NS)
        if s is not None:
            sid = s.get('{%s}val' % W)
            return styles.get(sid, sid)
    return ''

def extract(path, out):
    z = zipfile.ZipFile(path)
    doc = ET.fromstring(z.read('word/document.xml'))
    styles = {}
    try:
        st = ET.fromstring(z.read('word/styles.xml'))
        for s in st.findall('w:style', NS):
            sid = s.get('{%s}styleId' % W)
            nm = s.find('w:name', NS)
            if nm is not None:
                styles[sid] = nm.get('{%s}val' % W)
    except KeyError:
        pass
    lines = []
    body = doc.find('w:body', NS)
    for el in body:
        tag = el.tag.split('}')[-1]
        if tag == 'p':
            style = para_style(el, styles)
            txt = para_text(el)
            prefix = ('<%s> ' % style) if style and 'Heading' in style or style in ('1','2','3') else ''
            if style:
                prefix = '[%s] ' % style
            lines.append(prefix + txt)
        elif tag == 'tbl':
            lines.append('[TABLE]')
            for row in el.findall('w:tr', NS):
                cells = []
                for tc in row.findall('w:tc', NS):
                    ct = ' '.join(para_text(p) for p in tc.findall('w:p', NS))
                    cells.append(ct.strip())
                lines.append(' | '.join(cells))
            lines.append('[/TABLE]')
    media = [n for n in z.namelist() if n.startswith('word/media/')]
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(os.path.basename(path), '->', out, '| paragraphs+rows:', len(lines), '| media files:', len(media))

if __name__ == '__main__':
    base = r'C:\Users\Administrator\Desktop\patent'
    jobs = [
        (os.path.join(base, '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法.docx'), os.path.join(base, 'eval_original.txt')),
        (os.path.join(base, '修订版', '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法（修订版）.docx'), os.path.join(base, 'eval_content_rev.txt')),
        (os.path.join(base, '修订版', '技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法-格式修订.docx'), os.path.join(base, 'eval_format_rev.txt')),
        (os.path.join(base, '修订版', '修订说明与修改建议.docx'), os.path.join(base, 'eval_notes.txt')),
    ]
    for src, dst in jobs:
        extract(src, dst)
