import sys
sys.stdout.reconfigure(encoding="utf-8")
from docx import Document
P = r"C:\Users\Administrator\Desktop\毕业论文-硕士\毕业论文\2-相关理论与关键技术\硕士学位论文_第二章已填入_扩充版.docx"
doc = Document(P)
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
body = doc.element.body
children = list(body)
el = children[281]
print("tag:", el.tag)
print("runs:", len(el.findall(W + "r")))
print("w:t count:", len(el.findall(".//" + W + "t")))
print("itertext items:", list(el.itertext()))
print("---")
# how many paragraphs in the whole body contain the chapter title?
hits = [i for i, e in enumerate(children) if e.tag == W + "p" and "相关理论与关键技术" in "".join(e.itertext())]
print("paragraphs containing the chapter title:", hits[:10])
for i in hits[:6]:
    e = children[i]
    ppr = e.find(W + "pPr")
    st = ppr.find(W + "pStyle") if ppr is not None else None
    print("  child", i, "style:", st.get(W + "val") if st is not None else None, "text:", repr("".join(e.itertext())[:60]))
