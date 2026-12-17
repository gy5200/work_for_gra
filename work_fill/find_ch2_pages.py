# -*- coding: utf-8 -*-
import sys
sys.stdout.reconfigure(encoding="utf-8")
import pdfplumber

pdf = pdfplumber.open(r"C:\Users\Administrator\Desktop\毕业论文-硕士\work_fill\ch2_preview.pdf")
keys = ["相关理论与关键技术", "逻辑综合概述", "与反相器图", "重替换算子", "梯度提升决策树", "本章小结",
        "(2-1)", "(2-2)", "(2-3)", "(2-4)", "目  录", "目录"]
for i, page in enumerate(pdf.pages, 1):
    t = page.extract_text() or ""
    hits = [k for k in keys if k in t]
    if hits:
        first = t.split("\n")[0][:40]
        print(i, hits, "|", first)
