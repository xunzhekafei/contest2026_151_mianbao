#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把中期报告 Markdown 转成 Word（A4，含封面、表格、图片与提交截图附录）。

用法：
    python tools/build_midterm_docx.py
输入：D:\\面包包\\demo\\中期材料\\中期检查报告草稿.md
输出：D:\\面包包\\demo\\中期材料\\预面_中期检查报告_面包包.docx
"""
import os
import re
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from docx import Document
from docx.shared import Pt, Cm, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from PIL import Image, ImageOps

MD = r"D:\面包包\demo\中期材料\中期检查报告草稿.md"
OUT = r"D:\面包包\demo\中期材料\预面_中期检查报告_面包包.docx"
BASE = os.path.dirname(MD)

INK = RGBColor(0x1F, 0x2A, 0x44)
MUTED = RGBColor(0x5B, 0x65, 0x77)
HEAD_BLUE = RGBColor(0x1F, 0x3A, 0x5F)

doc = Document()

# ---------------------------------------------------------------------------
# 页面与样式
# ---------------------------------------------------------------------------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.left_margin = Cm(2.6)
sec.right_margin = Cm(2.6)
sec.top_margin = Cm(2.4)
sec.bottom_margin = Cm(2.4)
sec.different_first_page_header_footer = True

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(11)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
normal.paragraph_format.line_spacing = 1.5
normal.paragraph_format.space_after = Pt(6)

for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
    st = doc.styles[name]
    st.font.name = "Times New Roman"
    st.font.size = Pt(size)
    st.font.bold = True
    st.font.color.rgb = HEAD_BLUE
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    st.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.keep_with_next = True


def set_run(run, size=11, bold=False, color=None, mono=False, ea="宋体"):
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run.font.name = "Consolas" if mono else "Times New Roman"
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), "Consolas" if mono else ea)


def add_page_field(par, instr):
    run = par.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_el = OxmlElement("w:instrText")
    instr_el.set(qn("xml:space"), "preserve")
    instr_el.text = f" {instr} "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_el)
    run._r.append(fld_end)


def add_footer():
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("第 ")
    set_run(r, 9, color=MUTED)
    add_page_field(p, "PAGE")
    r = p.add_run(" 页 / 共 ")
    set_run(r, 9, color=MUTED)
    add_page_field(p, "NUMPAGES")
    r = p.add_run(" 页")
    set_run(r, 9, color=MUTED)


def add_header():
    p = sec.header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("预面 Preview · 中期检查报告")
    set_run(r, 9, color=MUTED)


def shade_cell(cell, fill="E7EDF7"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)


def add_inline(par, text, size=11, color=None, bold=False):
    """处理 **粗体** 与 `代码`，其余按普通文本。"""
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]*`)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            r = par.add_run(tok[2:-2])
            set_run(r, size, bold=True, color=color)
        elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
            r = par.add_run(tok[1:-1])
            set_run(r, size, bold=bold, color=color, mono=True)
        else:
            r = par.add_run(tok)
            set_run(r, size, bold=bold, color=color)


def add_para(text, indent=True, size=11, color=None, bold=False,
             align=WD_ALIGN_PARAGRAPH.JUSTIFY, style=None, space_after=6):
    p = doc.add_paragraph(style=style)
    p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    if indent and style is None:
        p.paragraph_format.first_line_indent = Pt(size * 2)
    add_inline(p, text, size=size, color=color, bold=bold)
    return p


def add_heading(text, level):
    text = text.replace("**", "").replace("`", "")
    p = doc.add_heading(text, level=level)
    # 让标题字体在 Word 里也落到中文黑体
    for r in p.runs:
        set_run(r, 16 if level == 1 else 14 if level == 2 else 12,
                bold=True, color=HEAD_BLUE, ea="黑体")
    return p


def add_table(rows):
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for ri, row in enumerate(rows):
        trPr = table.rows[ri]._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        for ci in range(cols):
            cell = table.cell(ri, ci)
            cell.text = ""
            text = row[ci] if ci < len(row) else ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            if ri == 0:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_inline(p, text, size=9, bold=True)
                shade_cell(cell)
            else:
                add_inline(p, text, size=9)
    repeat_header(table.rows[0])
    # 表后留一点空
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code(lines):
    for line in lines:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(12)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        pPr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F3F6FB")
        pPr.append(shd)
        r = p.add_run(line if line else " ")
        set_run(r, 9, mono=True)


def resolve(path):
    path = path.strip()
    if re.match(r"^[A-Za-z]:[\\/]", path):
        return path
    return os.path.normpath(os.path.join(BASE, path))


def add_picture(path, caption=None, max_width=6.2):
    full = resolve(path)
    if not os.path.exists(full):
        add_para("【缺图：" + path + "】", indent=False, color=MUTED)
        return
    im = Image.open(full)
    im = ImageOps.exif_transpose(im)
    ratio = im.height / im.width
    width = min(max_width, 3.2 if ratio > 1.2 else max_width)
    use = full
    tmp = None
    if full.lower().endswith((".jpg", ".jpeg")):
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        im.save(tmp.name)
        use = tmp.name
    im.close()
    doc.add_picture(use, width=Inches(width))
    if tmp:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if caption:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(8)
        r = p.add_run(caption)
        set_run(r, 9, color=MUTED, ea="楷体")


# ---------------------------------------------------------------------------
# 封面
# ---------------------------------------------------------------------------
for _ in range(4):
    doc.add_paragraph()

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("智能嵌入式设备综合实验")
set_run(r, 24, bold=True, color=INK, ea="黑体")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(30)
r = p.add_run("中期检查报告")
set_run(r, 26, bold=True, color=HEAD_BLUE, ea="黑体")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(6)
r = p.add_run("预面 Preview —— AI 模拟面试官")
set_run(r, 18, bold=True, color=INK, ea="黑体")

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(40)
r = p.add_run("组名：面包包")
set_run(r, 14, color=INK)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("成员：刘宇童、杨灿、陈希、朱慧婷")
set_run(r, 14, color=INK)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("日期：2026 年 11 月 30 日")
set_run(r, 14, color=INK)

doc.add_page_break()

# ---------------------------------------------------------------------------
# 正文解析
# ---------------------------------------------------------------------------
lines = open(MD, encoding="utf-8").read().splitlines()
i = 0
while i < len(lines) and not lines[i].startswith("## "):
    i += 1

para_buf = []


def flush_para():
    global para_buf
    if para_buf:
        text = ""
        for part in para_buf:
            if not text:
                text = part
            elif text[-1].isascii() and part and part[0].isascii():
                text += " " + part
            else:
                text += part
        add_para(text)
        para_buf = []


while i < len(lines):
    line = lines[i]
    stripped = line.strip()

    if stripped.startswith("#### "):
        flush_para()
        add_heading(stripped[5:], 3)
        i += 1
        continue
    if stripped.startswith("### "):
        flush_para()
        add_heading(stripped[4:], 2)
        i += 1
        continue
    if stripped.startswith("## "):
        flush_para()
        add_heading(stripped[3:], 1)
        i += 1
        continue
    if stripped == "---":
        flush_para()
        i += 1
        continue

    # 表格
    if stripped.startswith("|"):
        flush_para()
        raw = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            raw.append(lines[i].strip())
            i += 1
        rows = []
        for idx, row in enumerate(raw):
            cells = [c.strip() for c in row.strip().strip("|").split("|")]
            if idx == 1 and all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                continue
            rows.append(cells)
        add_table(rows)
        continue

    # 代码块
    if stripped.startswith("```"):
        flush_para()
        i += 1
        code = []
        while i < len(lines) and not lines[i].strip().startswith("```"):
            code.append(lines[i])
            i += 1
        i += 1
        add_code(code)
        continue

    # 图片
    m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", stripped)
    if m:
        flush_para()
        add_picture(m.group(2), m.group(1))
        i += 1
        continue

    # 引用
    if stripped.startswith(">"):
        flush_para()
        text = stripped.lstrip(">").strip()
        if text:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            p.paragraph_format.space_after = Pt(6)
            add_inline(p, text, size=10, color=MUTED)
        i += 1
        continue

    # 列表
    m = re.match(r"^\s*-\s+(\[[ xX]\]\s*)?(.*)$", line)
    if m:
        flush_para()
        check = m.group(1)
        text = m.group(2).strip()
        prefix = ""
        if check:
            prefix = "☑ " if "x" in check.lower() else "☐ "
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        add_inline(p, prefix + text)
        i += 1
        continue

    m = re.match(r"^\s*(\d+)\.\s+(.*)$", line)
    if m:
        flush_para()
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(18)
        p.paragraph_format.first_line_indent = Pt(-18)
        p.paragraph_format.space_after = Pt(3)
        add_inline(p, f"{m.group(1)}. {m.group(2).strip()}")
        i += 1
        continue

    if not stripped:
        flush_para()
        i += 1
        continue

    para_buf.append(stripped)
    i += 1

flush_para()

# ---------------------------------------------------------------------------
# 附录 D：提交记录与功能截图
# ---------------------------------------------------------------------------
doc.add_page_break()
add_heading("附录 D 提交记录与功能截图", 1)
add_para("以下为各成员提交记录与关键功能截图（节选）。原始文件保存在仓库的 "
         "documents/evidence/midterm/ 与本地素材目录。", indent=False, size=9.5,
         color=MUTED)

shots = [
    ("刘宇童（GitHub：xunzhekafei）", [
        (r"D:\面包包\我的提交记录：带名称版.png", "图 D-1 刘宇童提交记录（每行含作者名）"),
    ]),
    ("杨灿（GitHub：Solanay）", [
        (r"D:\面包包\杨灿截图1：分支记录.png", "图 D-2 杨灿分支记录"),
        (r"D:\面包包\杨灿截图2：提交记录.png", "图 D-3 杨灿 commit 48ad41c（24 files）"),
    ]),
    ("陈希（GitHub：7cnnnnnn）", [
        (r"D:\面包包\陈希截图1：提交记录.png", "图 D-4 陈希提交记录（5108835）"),
        (r"D:\面包包\陈希截图2：改动内容.png", "图 D-5 陈希改动内容（+449/−42）"),
        (r"D:\面包包\陈希截图3：岗位增加.png", "图 D-6 文字演练岗位扩充到 9 个"),
        (r"D:\面包包\报告关键词检索.png", "图 D-7 历史页关键词检索"),
        (r"D:\面包包\报告岗位检索+分数由高到低.png", "图 D-8 岗位筛选 + 总分降序"),
        (r"D:\面包包\报告打印预览界面.png", "图 D-9 报告打印预览"),
    ]),
    ("朱慧婷（GitHub：ting-65）", [
        (r"D:\面包包\朱慧婷截图1：提交记录、哈希.png", "图 D-10 朱慧婷提交记录（5b8ecbf）"),
        (r"D:\面包包\朱慧婷截图2：更改内容.png", "图 D-11 朱慧婷改动内容（+76,048/−66）"),
    ]),
]

for name, items in shots:
    add_heading(name, 2)
    for path, cap in items:
        add_picture(path, cap, max_width=6.2)

# ---------------------------------------------------------------------------
add_header()
add_footer()
doc.save(OUT)
print("✅ 生成", OUT)
