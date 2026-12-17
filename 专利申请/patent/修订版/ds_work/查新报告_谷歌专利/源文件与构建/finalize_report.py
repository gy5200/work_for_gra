# -*- coding: utf-8 -*-
import sys, re, zipfile, shutil
from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
def q(t): return '{%s}%s' % (W, t)

src = sys.argv[1]
pages = sys.argv[2] if len(sys.argv) > 2 else '7'
tmp = src + '.tmp'
with zipfile.ZipFile(src) as z:
    entries = {n: z.read(n) for n in z.namelist()}

# 删除原模板中的 OLE 附件、EMF 图标与 WPS 自定义属性
for n in list(entries):
    if n.startswith('word/embeddings/') or n in ('word/media/image1.emf', 'word/media/image2.emf', 'docProps/custom.xml'):
        del entries[n]
if '_rels/.rels' in entries:
    rr = entries['_rels/.rels'].decode('utf-8')
    rr = re.sub(r'<Relationship Id="rId4" Type="[^"]*custom-properties"[^>]*/>', '', rr)
    entries['_rels/.rels'] = rr.encode('utf-8')

# 删除对应关系
rels = entries['word/_rels/document.xml.rels'].decode('utf-8')
for rid in ('rId7', 'rId8', 'rId9', 'rId10'):
    rels = re.sub(r'<Relationship Id="%s" [^>]*/>' % rid, '', rels)
entries['word/_rels/document.xml.rels'] = rels.encode('utf-8')
# 附录中的谷歌专利链接更新为现行地址
doc_xml = entries['word/document.xml'].decode('utf-8')
doc_xml = doc_xml.replace('http://www.google.com/patents', 'https://patents.google.com/')
entries['word/document.xml'] = doc_xml.encode('utf-8')
rels = rels.replace('Target="http://www.google.com/patents"', 'Target="https://patents.google.com/"')
entries['word/_rels/document.xml.rels'] = rels.encode('utf-8')

# 删除 content types 中不再需要的 EMF/嵌入对象声明
ct = entries['[Content_Types].xml'].decode('utf-8')
ct = ct.replace('<Default Extension="emf" ContentType="image/x-emf"/>', '')
for p in ('/word/embeddings/oleObject1.bin', '/word/embeddings/oleObject2.bin', '/docProps/custom.xml'):
    ct = re.sub(r'<Override PartName="%s" [^>]*/>' % re.escape(p), '', ct)
entries['[Content_Types].xml'] = ct.encode('utf-8')

# 统计正文
root = etree.fromstring(entries['word/document.xml'])
texts = [t.text for t in root.iter(q('t')) if t.text]
text = ''.join(texts)
cjk = len(re.findall(r'[\u4e00-\u9fff]', text))
eng_words = len(re.findall(r'[A-Za-z]+(?:[-_][A-Za-z0-9]+)*', text))
words = cjk + eng_words
chars_nospace = len(re.sub(r'\s', '', text))
chars_space = len(text)
paras = sum(1 for _ in root.iter(q('p')))
lines = int(round(chars_nospace / 32))
print(f'chars={len(text)} cjk={cjk} eng={eng_words} words={words} chars_no={chars_nospace} paras={paras} lines~{lines}')

# 更新 app.xml
app = entries['docProps/app.xml'].decode('utf-8')
def set_tag(s, tag, val):
    s2, n = re.subn(r'<%s>[^<]*</%s>' % (tag, tag), '<%s>%s</%s>' % (tag, val, tag), s)
    if n == 0:
        s2 = s.replace('</Properties>', '<%s>%s</%s></Properties>' % (tag, val, tag))
    return s2
for tag, val in [('Pages', pages), ('Words', words), ('Characters', chars_nospace),
                 ('CharactersWithSpaces', chars_space), ('Lines', lines), ('Paragraphs', paras)]:
    app = set_tag(app, tag, str(val))
entries['docProps/app.xml'] = app.encode('utf-8')

# 检查残留的旧模板内容
for n, data in entries.items():
    if n.endswith('.xml') or n.endswith('.rels'):
        s = data.decode('utf-8', errors='ignore')
        for key in ['周鑫月', '扫描链', 'CN119224550', 'CN121188709', '多帧累积']:
            if key in s:
                print('LEFTOVER', key, 'in', n)

with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
    for n, data in entries.items():
        z.writestr(n, data)
shutil.move(tmp, src)
print('cleaned ->', src)
