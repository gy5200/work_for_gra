# -*- coding: utf-8 -*-
import zipfile

path = r'C:\Users\Administrator\Desktop\patent\修订版\技术交底书-基于重替换搜索中间状态的低开销在线剪枝方法（修订版）.docx'
z = zipfile.ZipFile(path)
rels = z.read('word/_rels/document.xml.rels').decode('utf-8')
print('image rels:', rels.count('image'))
print(rels[:800])
doc = z.read('word/document.xml').decode('utf-8')
for k in ['a:blip', 'r:embed', 'imagedata', 'w:pict', 'o:relid', 'r:id']:
    print(k, doc.count(k))
i = doc.find('imagedata')
if i < 0:
    i = doc.find('blip')
print(doc[max(0, i-300):i+300] if i >= 0 else 'no image markup')
print('caption occurrences:', doc.count('caption'), doc.count('Caption'))
j = doc.find('图1 现有重替换单割评估流程')
print(doc[max(0, j-400):j+80] if j >= 0 else 'caption text not found')
