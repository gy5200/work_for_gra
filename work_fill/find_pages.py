# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pdfplumber

pdf = pdfplumber.open(r"C:\Users\Administrator\Desktop\毕业论文-硕士\work_fill\preview.pdf")
keys = ["绪论", "研究背景及意义", "国内外研究现状", "现有研究存在的问题", "结构安排",
        "表1-1", "Table 1-1", "参考文献", "目录", "表目录"]
for i, page in enumerate(pdf.pages, 1):
    t = page.extract_text() or ""
    hits = [k for k in keys if k in t]
    if hits:
        first = t.split("\n")[0][:40]
        print(i, hits, "|", first)
