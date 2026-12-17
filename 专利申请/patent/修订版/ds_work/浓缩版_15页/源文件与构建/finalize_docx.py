# -*- coding: utf-8 -*-
import sys, re, zipfile, shutil, os
from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
def q(t): return '{%s}%s' % (W, t)

src = sys.argv[1]
pages = sys.argv[2] if len(sys.argv) > 2 else '15'
out = src
tmp = src + '.tmp'

with zipfile.ZipFile(src) as z:
    entries = {n: z.read(n) for n in z.namelist()}

doc = entries['word/document.xml']
root = etree.fromstring(doc)
body = root.find(q('body'))
texts = []
for t in body.iter(q('t')):
    if t.text:
        texts.append(t.text)
text = ''.join(texts)
cjk = len(re.findall(r'[\u4e00-\u9fff]', text))
eng_words = len(re.findall(r'[A-Za-z]+(?:[-_][A-Za-z0-9]+)*', text))
digits_tokens = len(re.findall(r'\d+(?:\.\d+)?%?', text))
words = cjk + eng_words
chars_nospace = len(re.sub(r'\s', '', text))
chars_space = len(text)
paras = sum(1 for _ in body.iter(q('p')))
lines = int(round(chars_nospace / 32))
print(f'text chars={len(text)} cjk={cjk} eng_words={eng_words} nums={digits_tokens} words={words} chars_nospace={chars_nospace} paras={paras} lines~{lines}')

# patch app.xml
app = entries['docProps/app.xml'].decode('utf-8')
def set_tag(s, tag, val):
    s2, n = re.subn(r'<%s>[^<]*</%s>' % (tag, tag), '<%s>%s</%s>' % (tag, val, tag), s)
    if n == 0:
        s2 = s.replace('</Properties>', '<%s>%s</%s></Properties>' % (tag, val, tag))
    return s2
app = set_tag(app, 'Pages', pages)
app = set_tag(app, 'Words', str(words))
app = set_tag(app, 'Characters', str(chars_nospace))
app = set_tag(app, 'CharactersWithSpaces', str(chars_space))
app = set_tag(app, 'Lines', str(lines))
app = set_tag(app, 'Paragraphs', str(paras))
entries['docProps/app.xml'] = app.encode('utf-8')

# 封面“交底书名称”单元格：在“状态”后换行，避免把“剪枝”拆到两行
xml_text = doc.decode('utf-8')
old_title_run = '<w:r><w:rPr><w:rFonts w:hint="eastAsia" /></w:rPr><w:t xml:space="preserve">一种基于重替换搜索中间状态的低开销在线剪枝方法</w:t></w:r>'
new_title_run = '<w:r><w:rPr><w:rFonts w:hint="eastAsia" /></w:rPr><w:t xml:space="preserve">一种基于重替换搜索中间状态</w:t><w:br/><w:t xml:space="preserve">的低开销在线剪枝方法</w:t></w:r>'
if old_title_run in xml_text:
    xml_text = xml_text.replace(old_title_run, new_title_run, 1)
    entries['word/document.xml'] = xml_text.encode('utf-8')
    print('cover title line break added')
else:
    print('cover title run not found; skipped line break')
rels = entries['word/_rels/document.xml.rels'].decode('utf-8')
removed = []
for m in re.finditer(r'<Relationship Id="(rId\d+)" Type="[^"]*hyperlink"[^>]*/>', rels):
    rid = m.group(1)
    if ('r:id="%s"' % rid) not in xml_text and ('r:embed="%s"' % rid) not in xml_text:
        rels = rels.replace(m.group(0), '')
        removed.append(rid)
entries['word/_rels/document.xml.rels'] = rels.encode('utf-8')
print('removed unused hyperlink rels:', removed)

# write
with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
    for n, data in entries.items():
        z.writestr(n, data)
shutil.move(tmp, out)
print('patched ->', out)
