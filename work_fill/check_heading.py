import sys, re
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
from lxml import etree
P = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\硕士学位论文_第二章已填入_扩充版.docx"
doc = Document(P)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
body = doc.element.body
children = list(body)
start = None
for i, el in enumerate(children):
    if el.tag == W + "p" and "相关理论与关键技术" in "".join(el.itertext()):
        start = i
        break

def clean(x):
    x = re.sub(r'xmlns:[a-z0-9]+="[^"]*"\s*', '', x)
    x = re.sub(r'\sw:rsid[A-Za-z]*="[^"]*"', '', x)
    x = re.sub(r'\sw14:[a-zA-Z]+="[^"]*"', '', x)
    return x

for off in (0, 2):
    el = children[start + off]
    print("=== child", start + off, "===")
    print(clean(etree.tostring(el, pretty_print=True, encoding="unicode"))[:2600])
