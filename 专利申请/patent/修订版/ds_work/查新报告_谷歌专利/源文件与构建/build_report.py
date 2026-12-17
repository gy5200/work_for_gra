# -*- coding: utf-8 -*-
"""在周鑫月《查新检索报告》模板上生成基于重替换搜索中间状态的低开销在线剪枝方法查新报告。"""
import copy, os, re, shutil, zipfile
from datetime import datetime
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.table import _Cell

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'report_base.docx')
OUT = os.path.join(HERE, 'out', '查新检索报告-基于重替换搜索中间状态的低开销在线剪枝方法.docx')

TITLE = '一种基于重替换搜索中间状态的低开销在线剪枝方法'

SEARCH_DB = '谷歌专利（Google Patents，含中国、美国、欧洲、世界知识产权组织（WIPO）等公开文本）'
CPC = ('G06F 30/327  G06F 30/337  G06F 30/343  G06N 20/00  G06N 20/20  '
       'G06N 5/01  G06N 3/04  G06N 3/08')
KEYWORDS = ('逻辑综合、逻辑优化、重替换、与反相图、割、除子、最大无扇出锥、剪枝、门控、在线、'
            '中间状态、预热归一化、代价感知、影子模式、机器学习、梯度提升决策树、决策树、随机森林、'
            '强化学习、图神经网络、resubstitution、logic synthesis、AIG、cut、divisor、MFFC、pruning、gate、online、'
            'machine learning、gradient boosting、decision tree、reinforcement learning、graph neural network、'
            'warm-up normalization、shadow mode')
FORMULAS = [
    'CPC=G06F30/327 AND TAC=("逻辑综合" OR "logic synthesis" OR "逻辑优化" OR "logic optimization" OR "与反相图" OR "AIG" OR "And-Inverter Graph")',
    'CPC=G06F30/327 AND TAC=("重替换" OR "resubstitution" OR "割" OR "cut" OR "除子" OR "divisor") AND TAC=("机器学习" OR "machine learning" OR "深度学习" OR "deep learning" OR "决策树" OR "decision tree" OR "梯度提升" OR "gradient boosting")',
    'CPC=G06F30/327 AND TAC=("重替换" OR "resubstitution" OR "逻辑优化" OR "logic optimization" OR "逻辑综合" OR "logic synthesis") AND TAC=("剪枝" OR "pruning" OR "门控" OR "gate" OR "跳过" OR "skip" OR "在线" OR "online" OR "中间状态" OR "intermediate state")',
    'CPC=G06F30/327 AND TAC=("逻辑综合" OR "logic synthesis") AND TAC=("强化学习" OR "reinforcement learning" OR "图神经网络" OR "graph neural network")',
]

DOCS = [
    ('US11010511B2', 'Scalable boolean methods in a modern synthesis flow', 'Y'),
    ('CN119647361B', '一种基于奖励修正的强化学习的逻辑综合序列优化空间探索方法及系统', 'A'),
    ('CN120874697B', '一种基于图神经网络的逻辑综合切割延迟预测方法', 'A'),
]

INTRO = ('本发明提出“一种基于重替换搜索中间状态的低开销在线剪枝方法”，针对现有重替换算子对所有割一律执行完整搜索阶梯、'
         '深度搜索命中率低，以及现有机器学习剪枝方案决策点偏早、特征采集开销高、跨设计不稳定和缺少净运行时间约束等问题，'
         '其核心创新机制为：')
INVENTION = [
    ('后置门控的决策位置：在重替换搜索的单除子分类和单节点替换搜索之后、多节点组合深度搜索之前设置后置门控；'
     '浅层搜索命中的割直接更新网络，不进入门控，只有浅层搜索未命中的割才由门控判断是否跳过剩余深度搜索，'
     '从而完整保留浅层搜索获得的增益。'),
    ('中间状态特征：门控使用前序搜索已经产生的中间状态，包括割叶数、最大无扇出锥大小、除子数量、目标节点扇出数、'
     '目标节点层级、要求层级、层级裕量、正单边桶大小、负单边桶大小、双边桶大小、真值表置位数等12维原始量，'
     '以及在其上构造的8维比值特征、7维对数特征和10维预热归一化特征，共37维；其中三类桶的大小由单除子分类直接产生，'
     '读取这些特征不需要额外的图遍历。'),
    ('预热归一化：在当前轮次的前Nw个门控调用中只统计各原始量的中位数，之后以“当前取值的对数减去预热中位数的对数”构造归一化特征；'
     '归一化基准只来自当前设计、当前门控调用之前的样本，不使用未来样本、全设计分位数或测试设计标签，'
     '使同一模型和全局阈值可跨设计部署。'),
    ('成本感知的剪枝控制：以“剩余深度搜索产生正的实际增益的概率低于阈值”为剪枝条件；阈值按增益召回率不低于98%、'
     '误剪率不高于1%的约束选择（误剪率指本可获得正增益的割中被剪枝的割所占的比例）；规模很小的轮次（例如节点数少于12500）'
     '不启用门控；并设置影子模式、模型校验与失败回退，保证剪枝带来净运行时间收益。'),
    ('级联门控与训练方式：第一级门控只使用中间状态特征，幸存割再采集最大无扇出锥外部引用、侧输入、主输出扇出等上下文特征，'
     '由第二级模型判断；训练样本在与在线应用一致的真实改写轮次中生成，以应用替换前后的节点数之差（实际增益）为标签，'
     '并按设计划分训练集、验证集和测试集，避免特征泄漏。'),
]

HEAD1 = '对比文件1至3对本发明创造专利性的说明和解释：'
ANALYSIS = [
    ('对比文件1（US11010511B2）公开一种现代逻辑综合流程中的可扩展布尔方法：包括基于布尔差分的重替换框架、割枚举、'
     '真值表/BDD/SAT等布尔方法，用于重新表达节点函数并减小逻辑网络规模；其涉及重替换本身以及割/除子候选的选择，'
     '但未涉及机器学习预测、概率门控、搜索中间状态特征、预热归一化或成本感知剪枝。对比文件1是重替换算子本身的代表文献，'
     '可作为最接近的现有技术；但其未公开后置门控、桶大小等中间状态特征、预热归一化、成本感知控制，也未给出将机器学习预测'
     '或门控用于重替换搜索的技术启示。'),
    ('对比文件2（CN119647361B）公开一种基于奖励修正的强化学习的逻辑综合序列优化空间探索方法及系统：以AIG整体特征'
     '（与门数量、连接边数量、关键路径长度、映射为LUT网表后的节点数、逻辑级数及图卷积特征等）为输入，通过策略智能体和'
     '奖励智能体选择优化脚本，输出优化脚本序列以优化面积和延时。其决策粒度为流程级、整电路级，不是单个割的重替换深度搜索；'
     '未公开重替换搜索阶梯、浅层/深度搜索划分、后置门控、中间状态特征、预热归一化、成本启用条件等。因此，对比文件2不破坏本发明的新颖性；'
     '作为背景文件，其与对比文件1、3的组合也未给出本发明的具体技术手段。'),
    ('对比文件3（CN120874697B）公开一种基于图神经网络的逻辑综合切割延迟预测方法：将电路转换为AIG，针对每个逻辑节点'
     '提取切割子图并构建异构割级图，提取节点结构特征和功能特征，采用指针注意力图神经网络和多层感知机预测切割映射后的'
     '路径最大延迟，用于映射阶段的切割选择。其预测对象是映射后的延迟，而不是“剩余深度搜索能否产生正的实际增益”；'
     '其特征是为延迟预测专门构造的切割子图嵌入，需要构建异构图并由图神经网络推理；未公开重替换搜索内部的后置门控、'
     '桶大小等中间状态特征、预热归一化和成本感知控制。因此，对比文件3与本发明不同。'),
]

HEAD2 = '本申请与对比文件1至3存在以下区别技术特征：'
DIFFS = [
    ('决策点后置：本申请在重替换的单除子分类和单节点替换搜索之后、多节点组合深度搜索之前设置后置门控，浅层搜索全部保留，'
     '只跳过剩余深度搜索；对比文件1为重替换算子本身，对比文件2为流程级序列优化，对比文件3为映射阶段切割延迟预测，'
     '均未公开该决策点。'),
    ('中间状态特征：本申请的37维特征来自前序搜索已产生的原始量及其派生量，其中正单边桶、负单边桶和双边桶大小由'
     '单除子分类直接产生，可直接读取，不增加图遍历；对比文件2的AIG整体特征、对比文件3的切割子图特征均需要额外构造'
     '或图推理，不是重替换搜索的中间状态。'),
    ('预热归一化与跨设计部署：本申请只使用当前设计、当前轮次、当前门控调用之前样本的中位数进行对数比值归一化，'
     '不使用未来样本、全设计分位数或测试设计标签，同一模型和全局阈值可跨设计部署；对比文件1至3均未公开该归一化方式。'),
    ('成本感知控制与训练方式：本申请按增益召回率和误剪率选择阈值，对规模很小的轮次旁路门控，设置影子模式与模型校验回退，'
     '并在真实改写轮次中采集实际增益标签、按设计划分数据；对比文件1至3均未公开上述控制与训练方式。'),
]

FINAL = ('因此，本申请相对于对比文件1至3具备新颖性；对比文件1公开了重替换布尔方法，对比文件2、3分别公开了流程级强化学习'
         '逻辑综合优化和映射阶段切割延迟预测，但均未给出后置门控、桶大小等中间状态特征、预热归一化、成本感知启用和'
         '真实改写轮次训练的具体技术手段，本申请具备创造性。')

SHORT_NOTE = ('补充说明：非专利文献 PruneX、EffiSyn、ELF 等已公开搜索前或割形成时的机器学习剪枝，'
              '但未公开本申请的后置门控、中间状态特征、预热归一化和成本感知控制组合；详见附录2。')
NOTE_HEAD = '补充说明（非专利文献）：'
NOTE1 = ('除专利文献外，非专利文献中还有针对重替换/重构/割的机器学习剪枝研究，例如PruneX（arXiv:2309.03208）在重替换等算子执行前'
         '对节点一次性评分，EffiSyn（ICCAD 2023）使用轻量特征对割或子图动态评分，ELF（DAC 2025）使用小型多层感知机预剪重构算子中'
         '不成功的割。上述工作同属机器学习辅助逻辑优化中的剪枝方向，但其决策点位于搜索开始之前或割刚形成时，未公开本发明的后置门控、'
         '中间状态特征、预热归一化、成本感知启用和真实改写轮次标签生成。建议在申请文件中将上述组合作为核心区别特征，并在提交前补充'
         '与PruneX、ELF的对比论证。')
NOTE2 = ('本次检索库为谷歌专利，专利文献中未发现公开本申请全部技术特征的对比文件；非专利文献仅作补充核对，'
         '不排除审查员引用PruneX、EffiSyn、ELF等文献，故本报告结论仅供参考。')

CONCLUSION = ('经过对谷歌专利的检索与核查，仅就本次检索的专利文献而言，本提案相对对比文件1至3具备新颖性；'
              '对比文件1至3均未给出后置门控、中间状态特征、预热归一化和成本感知控制的完整技术手段，'
              '本提案具备创造性，可以申请发明专利。')
RECOMMEND = ('建议：申请时以“浅层搜索之后、深度搜索之前的后置门控”和“单除子分类产生的桶大小等中间状态特征”作为独立权利要求的'
             '核心限定，将预热归一化、成本感知启用条件和影子模式作为从属权利要求；提交前补充与PruneX、EffiSyn、ELF的对比论证。')

LEGAL = ('由于检索人仅能检索目前已公开的专利文献（本次检索库为谷歌专利），数据库覆盖有限，审查员可能提出与本检索结果不同的'
         '对比文件，因此本结果仅供参考，不能作为将来是否授权的依据，且不具有任何法律效力。')

COMPARE_LIST = [
    '对比文件1：US11010511B2',
    '对比文件2：CN119647361B（授权公告文本；申请公布文本为 CN119647361A）',
    '对比文件3：CN120874697B（授权公告文本；申请公布文本为 CN120874697A）',
    '以上对比文件均可在谷歌专利按公开号检索获得。',
]


def set_run_font(run, name, size=None, bold=None):
    run.font.name = name
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn('w:rFonts'))
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        rPr.insert(0, rFonts)
    for attr in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'):
        rFonts.set(qn(attr), name)


def set_para(p, text, font='宋体', size=12, bold=False):
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    run = p.add_run(text)
    set_run_font(run, font, size, bold)


def set_clone_text(p, text):
    """保留段落的首个 run 格式并替换文字；用于克隆模板段落。"""
    runs = p.runs
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r._element.getparent().remove(r._element)
    else:
        run = p.add_run(text)
        set_run_font(run, '宋体', 12)


def cell_from_tc(tc, table):
    return _Cell(tc, table)


def set_cell_single_text(tc, table, text):
    cell = cell_from_tc(tc, table)
    p = cell.paragraphs[0]
    set_clone_text(p, text)


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc = Document(SRC)
    table = doc.tables[0]
    trs = table._tbl.tr_lst

    # ---------------- 1. 标题行 ----------------
    p = table.rows[0].cells[0].paragraphs[0]
    runs = p.runs
    runs[0].text = '1.本发明创造名称：'
    runs[1].text = TITLE
    for r in runs[2:]:
        r._element.getparent().remove(r._element)

    # 检索信息行与对比文件说明行允许随内容增高（模板中为固定高度）
    for ri in (2, 3):
        trPr = trs[ri].find(qn('w:trPr'))
        if trPr is not None:
            th = trPr.find(qn('w:trHeight'))
            if th is not None:
                th.set(qn('w:hRule'), 'atLeast')

    # ---------------- 2. 检索信息 ----------------
    cell = cell_from_tc(trs[2].findall(qn('w:tc'))[0], table)
    ps = cell.paragraphs
    def label_value(pp, label, value, value_size=10.5):
        for r in list(pp.runs):
            r._element.getparent().remove(r._element)
        r1 = pp.add_run(label); set_run_font(r1, '楷体_GB2312', 12)
        r2 = pp.add_run(value); set_run_font(r2, '宋体', value_size)
    label_value(ps[0], '1）检索库：', SEARCH_DB)
    label_value(ps[1], '2）检索分类号：', CPC)
    label_value(ps[2], '3）关键词：', KEYWORDS)
    set_para(ps[3], '检索式：', font='楷体_GB2312', size=12)
    for i, f in enumerate(FORMULAS):
        set_para(ps[4 + i], f, font='宋体', size=8.5)
    for pp in ps[4 + len(FORMULAS):]:
        pp._element.getparent().remove(pp._element)

    # ---------------- 3. 对比文件说明 + 注释 ----------------
    cell3 = cell_from_tc(trs[3].findall(qn('w:tc'))[0], table)
    note = cell3.add_paragraph()
    note.paragraph_format.space_before = Pt(2)
    note.paragraph_format.space_after = Pt(0)
    nr = note.add_run('注：对比文件1为美国授权专利；对比文件2、3以授权公告文本为准，'
                      '其申请公布文本分别为 CN119647361A、CN120874697A，并由检索式4复核命中。')
    set_run_font(nr, '宋体', 10.5)

    # ---------------- 4. 对比文件表（3 篇） ----------------
    tr5, tr6, tr7 = trs[5], trs[6], trs[7]
    for _ in range(len(DOCS) - 2):
        new_tr = copy.deepcopy(tr5)
        tr7.addprevious(new_tr)
    trs2 = table._tbl.tr_lst
    data_rows = trs2[5:5 + len(DOCS)]
    for tr, (num, title, typ), idx in zip(data_rows, DOCS, range(1, len(DOCS) + 1)):
        tcs = tr.findall(qn('w:tc'))
        set_cell_single_text(tcs[0], table, str(idx))
        set_cell_single_text(tcs[1], table, num)
        set_cell_single_text(tcs[2], table, title)
        set_cell_single_text(tcs[3], table, typ)

    # 插入 len(DOCS)-2 行后，后续行的索引整体后移
    OFF = len(DOCS) - 2

    # ---------------- 5. 分析单元格 ----------------
    tc8 = table._tbl.tr_lst[8 + OFF].findall(qn('w:tc'))[0]
    cell8 = cell_from_tc(tc8, table)
    ps = cell8.paragraphs
    tpl_num1 = copy.deepcopy(ps[2]._p)
    tpl_head = copy.deepcopy(ps[5]._p)
    tpl_num2 = copy.deepcopy(ps[6]._p)
    tpl_head2 = copy.deepcopy(ps[8]._p)
    tpl_num3 = copy.deepcopy(ps[9]._p)
    tpl_final = copy.deepcopy(ps[12]._p)
    set_clone_text(ps[1], INTRO)
    for pp in ps[2:]:
        pp._element.getparent().remove(pp._element)

    def append_clone(tpl, text):
        new_p = copy.deepcopy(tpl)
        cell8._tc.append(new_p)
        set_clone_text(Paragraph(new_p, cell8), text)

    for t in INVENTION:
        append_clone(tpl_num1, t)
    append_clone(tpl_head, HEAD1)
    for t in ANALYSIS:
        append_clone(tpl_num2, t)
    append_clone(tpl_head2, HEAD2)
    for t in DIFFS:
        append_clone(tpl_num3, t)
    append_clone(tpl_final, FINAL)
    append_clone(tpl_final, SHORT_NOTE)

    # ---------------- 6. 初步结论 ----------------
    cell9 = cell_from_tc(table._tbl.tr_lst[9 + OFF].findall(qn('w:tc'))[0], table)
    ps9 = cell9.paragraphs
    p9 = ps9[2]
    if len(p9.runs) >= 2:
        p9.runs[1].text = CONCLUSION
        for r in p9.runs[2:]:
            r._element.getparent().remove(r._element)
    else:
        set_clone_text(p9, '   ' + CONCLUSION)
    if len(ps9) >= 4:
        p9b = ps9[3]
        set_para(p9b, '   ' + RECOMMEND, font='楷体_GB2312', size=12, bold=False)

    # ---------------- 7. 签名 / 日期 ----------------
    cell10 = cell_from_tc(table._tbl.tr_lst[10 + OFF].findall(qn('w:tc'))[0], table)
    ps10 = cell10.paragraphs
    set_clone_text(ps10[0], '5、检索人签名：官昱')
    set_clone_text(ps10[1], '   报告日期：2026.12.16')

    # ---------------- 8. 对比文件清单（移除原 OLE 附件） ----------------
    cell11 = cell_from_tc(table._tbl.tr_lst[11 + OFF].findall(qn('w:tc'))[0], table)
    ps11 = cell11.paragraphs
    for pp in ps11[1:]:
        pp._element.getparent().remove(pp._element)
    for text in COMPARE_LIST:
        np = cell11.add_paragraph()
        np.paragraph_format.space_before = Pt(0)
        np.paragraph_format.space_after = Pt(0)
        r = np.add_run(text)
        set_run_font(r, '宋体', 10.5)

    # ---------------- 9. 法律声明 ----------------
    cell12 = cell_from_tc(table._tbl.tr_lst[12 + OFF].findall(qn('w:tc'))[0], table)
    set_clone_text(cell12.paragraphs[1], LEGAL)

    # ---------------- 10. 附录：推荐改成本次检索使用 ----------------
    for p in doc.paragraphs:
        for r in p.runs:
            if '推荐' in r.text:
                r.text = r.text.replace('推荐', '本次检索使用')
            if 'http://www.google.com/patents' in r.text:
                r.text = r.text.replace('http://www.google.com/patents', 'https://patents.google.com/')
            if '谷歌美国专利检索平台' in r.text:
                r.text = r.text.replace('谷歌美国专利检索平台', '谷歌专利检索平台')

    # ---------------- 10.1 附录2 非专利文献补充说明 ----------------
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    h = doc.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    hr = h.add_run('附录 2 非专利文献补充说明')
    set_run_font(hr, '楷体_GB2312', 15, bold=True)
    for txt in (NOTE1, NOTE2):
        ap = doc.add_paragraph()
        ap.paragraph_format.first_line_indent = Pt(24)
        ap.paragraph_format.line_spacing = 1.2
        ap.paragraph_format.space_before = Pt(0)
        ap.paragraph_format.space_after = Pt(0)
        ar = ap.add_run(txt)
        set_run_font(ar, '宋体', 11.5)

    # 附录1 标题改用“段前分页”，并删除正文表后的空段，避免正文排满时出现空白页
    paras = doc.paragraphs
    app_idx = next((i for i, p in enumerate(paras) if p.text.strip().startswith('附录1 专利检索库')), None)
    if app_idx is not None:
        app_para = paras[app_idx]
        for j in range(app_idx - 1, -1, -1):
            if not paras[j].text.strip():
                paras[j]._element.getparent().remove(paras[j]._element)
            else:
                break
        p = app_para
        p.paragraph_format.page_break_before = True
        for br in list(p._p.iter(qn('w:br'))):
            if br.get(qn('w:type')) == 'page':
                br.getparent().remove(br)
        print('appendix page break fixed')

    # ---------------- 11. 文档属性 ----------------
    doc.core_properties.title = '查新检索报告-基于重替换搜索中间状态的低开销在线剪枝方法'
    doc.core_properties.author = '官昱'
    doc.core_properties.last_modified_by = '官昱'
    doc.core_properties.modified = datetime(2026, 12, 16, 16, 0, 0)

    doc.save(OUT)
    print('saved', OUT)


if __name__ == '__main__':
    main()
