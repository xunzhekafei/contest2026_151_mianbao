#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「智能嵌入式设备综合实验 · 中期检查」9 页 PPT 框架（16:9）。

内容顺序按课程要求：
    目标与指标 → 方案框图 → 已完成（实物）→ 难点与对策 → 剩余任务与风险 → 分工

用法：
    python tools/build_midterm_ppt.py [输出目录]
默认输出到 D:\\面包包\\demo\\预面_中期检查_框架.pptx。
标注【待补】的地方等板测数据/队友截图到位后替换，然后重跑本脚本。
"""
import os
import sys
import tempfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE
from pptx.oxml.ns import qn
from lxml import etree
from PIL import Image, ImageOps

# ---------------------------------------------------------------------------
# 配色与字体
# ---------------------------------------------------------------------------
INK      = RGBColor(0x1A, 0x22, 0x33)
MUTED    = RGBColor(0x5B, 0x65, 0x77)
BRAND    = RGBColor(0x3B, 0x6E, 0xF6)
NAVY     = RGBColor(0x1F, 0x2A, 0x44)
LIGHT    = RGBColor(0xF3, 0xF6, 0xFB)
LINE     = RGBColor(0xDC, 0xE3, 0xEF)
WHITE    = RGBColor(0xFF, 0xFF, 0xFF)
GREEN    = RGBColor(0x16, 0xA3, 0x4A)
AMBER    = RGBColor(0xD9, 0x77, 0x06)
RED      = RGBColor(0xB4, 0x23, 0x18)
SOFT_BLUE = RGBColor(0xEA, 0xF1, 0xFF)
PALE_GREEN = RGBColor(0xE8, 0xF8, 0xEE)
PALE_AMBER = RGBColor(0xFF, 0xF4, 0xE5)
GREY_BAR = RGBColor(0xC9, 0xD1, 0xDE)

FONT = "Microsoft YaHei"
W, H = 13.333, 7.5  # 16:9 英寸

IMG_DIR = r"D:\面包包\demo"
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else IMG_DIR
OUT = os.path.join(OUT_DIR, "预面_中期检查_框架.pptx")

# ---------------------------------------------------------------------------
# 基础绘制工具
# ---------------------------------------------------------------------------

def set_font(run, size=14, bold=False, color=INK, name=FONT, italic=False):
    f = run.font
    f.name = name
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rPr, qn("a:ea"))
    ea.set("typeface", name)


def add_text(slide, x, y, w, h, text, size=14, color=INK, bold=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
             line_spacing=1.15, space_after=0, name=FONT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    lines = []
    for item in (text if isinstance(text, list) else [text]):
        lines.extend(str(item).split("\n"))
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(space_after)
        r = p.add_run()
        r.text = line
        set_font(r, size, bold, color, name)
    return tb


def add_rect(slide, x, y, w, h, fill=None, line=None, line_w=1.0,
             radius=0.08, dash=None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(line_w)
        if dash is not None:
            shape.line.dash_style = dash
    try:
        shape.adjustments[0] = radius
    except Exception:
        pass
    # 去掉默认阴影
    spPr = shape._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))
    return shape


def add_plain_rect(slide, x, y, w, h, fill):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    spPr = shape._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))
    return shape


def add_arrow(slide, x, y, w, h, color=BRAND):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    spPr = shape._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))
    return shape


def add_placeholder(slide, x, y, w, h, text):
    add_rect(slide, x, y, w, h, fill=RGBColor(0xFA, 0xFB, 0xFD),
             line=RGBColor(0xA9, 0xB6, 0xCB), line_w=1.0,
             radius=0.06, dash=MSO_LINE.DASH)
    add_text(slide, x + 0.12, y, w - 0.24, h, text, size=13,
             color=RGBColor(0x7B, 0x87, 0x99), align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)


def add_image_fit(slide, path, x, y, w, h, caption=None):
    if not os.path.exists(path):
        add_placeholder(slide, x, y, w, h, "【缺图：" + os.path.basename(path) + "】")
        return False
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    ratio = im.width / im.height
    box_ratio = w / h
    if ratio > box_ratio:
        nw, nh = w, w / ratio
    else:
        nh, nw = h, h * ratio
    nx, ny = x + (w - nw) / 2, y + (h - nh) / 2
    use = path
    tmp = None
    if path.lower().endswith((".jpg", ".jpeg")):
        # EXIF 方向可能让照片横过来；统一转成 PNG 再嵌入。
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp.close()
        im.save(tmp.name)
        use = tmp.name
    im.close()
    slide.shapes.add_picture(use, Inches(nx), Inches(ny), Inches(nw), Inches(nh))
    if tmp:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    if caption:
        add_text(slide, x, y + h + 0.06, w, 0.28, caption, size=10,
                 color=MUTED, align=PP_ALIGN.CENTER)
    return True


def add_table(slide, x, y, w, h, data, col_widths, font_size=12,
              header_fill=NAVY, first_col_bold=False, row_heights=None):
    rows, cols = len(data), len(data[0])
    shape = slide.shapes.add_table(rows, cols, Inches(x), Inches(y),
                                   Inches(w), Inches(h))
    table = shape.table
    table.first_row = False
    table.horz_banding = False
    for i, cw in enumerate(col_widths):
        table.columns[i].width = Inches(cw)
    for r in range(rows):
        table.rows[r].height = Inches(
            row_heights[r] if row_heights else h / rows)
        for c in range(cols):
            cell = table.cell(r, c)
            cell.text = ""
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.06)
            cell.margin_top = Inches(0.03)
            cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = str(data[r][c])
            set_font(run, font_size,
                     bold=(r == 0) or (first_col_bold and c == 0),
                     color=WHITE if r == 0 else INK)
            cell.fill.solid()
            cell.fill.fore_color.rgb = (
                header_fill if r == 0 else (WHITE if r % 2 else LIGHT))
    return table


def header(slide, no, title, page):
    """统一页眉：序号块 + 标题 + 强调线 + 页脚。"""
    add_rect(slide, 0.72, 0.48, 0.52, 0.38, fill=BRAND, radius=0.18)
    add_text(slide, 0.72, 0.48, 0.52, 0.38, no, size=12, color=WHITE,
             bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    add_text(slide, 1.36, 0.43, 11.2, 0.5, title, size=26, color=NAVY, bold=True)
    add_plain_rect(slide, 0.72, 1.12, 0.62, 0.055, BRAND)
    add_text(slide, 0.72, 7.12, 8.5, 0.25,
             "预面 Preview · 智能嵌入式设备综合实验中期检查",
             size=9, color=RGBColor(0x8B, 0x96, 0xA8))
    add_text(slide, 11.9, 7.12, 0.7, 0.25, str(page), size=9,
             color=RGBColor(0x8B, 0x96, 0xA8), align=PP_ALIGN.RIGHT)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------------------------------------------------------------------------
# 各页
# ---------------------------------------------------------------------------

def slide_cover(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_plain_rect(s, 0, 0, W, H, NAVY)
    # 装饰圆
    for cx, cy, d, alpha_color in [(11.2, 1.0, 3.2, BRAND),
                                   (12.4, 4.6, 2.2, RGBColor(0x2A, 0x3A, 0x66))]:
        c = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx), Inches(cy),
                               Inches(d), Inches(d))
        c.fill.background()
        c.line.color.rgb = alpha_color
        c.line.width = Pt(1.2)
        spPr = c._element.spPr
        if spPr.find(qn("a:effectLst")) is None:
            etree.SubElement(spPr, qn("a:effectLst"))

    add_plain_rect(s, 0.9, 2.12, 0.9, 0.08, BRAND)
    add_text(s, 0.9, 2.35, 11.5, 1.0, "预面 Preview", size=54, color=WHITE, bold=True)
    add_text(s, 0.9, 3.42, 11.5, 0.6, "端云一体 AI 模拟面试硬件", size=28,
             color=RGBColor(0xC9, 0xD6, 0xF5))
    add_text(s, 0.9, 4.18, 11.5, 0.4, "智能嵌入式设备综合实验 · 中期检查",
             size=18, color=RGBColor(0x8F, 0xA3, 0xC8))
    add_text(s, 0.9, 5.35, 11.5, 0.4,
             "面包包 ｜ 刘宇童 · 杨灿 · 陈希 · 朱慧婷",
             size=16, color=WHITE)
    add_text(s, 0.9, 5.8, 11.5, 0.35, "2026-11-30", size=14,
             color=RGBColor(0x8F, 0xA3, 0xC8))
    add_text(s, 0.9, 6.75, 11.5, 0.3,
             "github.com/xunzhekafei/contest2026_151_mianbao",
             size=11, color=RGBColor(0x6F, 0x80, 0xA6))
    notes(s, "老师好，我们是面包包组，作品是「预面 Preview」，"
             "一个按键就能完成整场语音面试的端云一体硬件。")


def slide_goals(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "02", "目标与指标", 2)
    add_text(s, 0.72, 1.35, 11.9, 0.4,
             "按键 → 说话 → 追问 → 回放 → 报告：一场完整语音面试，不碰电脑。",
             size=17, color=BRAND, bold=True)

    goals = [
        ("01", "端到端语音闭环", "DMIC 录音 → 云端 ASR → LLM 追问 → TTS 回放，全链路在真机跑通。"),
        ("02", "多轮追问与报告", "4~30 轮可调；五段式；结束出四维评分与逐题复盘。"),
        ("03", "低延迟、可恢复", "首句 ≤15 s；录音边录边传；断网只暂停、不丢进度。"),
    ]
    y = 1.95
    for no, title, body in goals:
        add_rect(s, 0.72, y, 5.55, 1.38, fill=WHITE, line=LINE, line_w=1.0)
        add_rect(s, 0.95, y + 0.26, 0.52, 0.52, fill=SOFT_BLUE, radius=0.2)
        add_text(s, 0.95, y + 0.26, 0.52, 0.52, no, size=12, color=BRAND,
                 bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, 1.65, y + 0.2, 4.4, 0.35, title, size=17, color=NAVY, bold=True)
        add_text(s, 1.65, y + 0.6, 4.4, 0.6, body, size=12.5, color=MUTED,
                 line_spacing=1.25)
        y += 1.55

    add_text(s, 6.65, 1.95, 5.95, 0.35, "可测量指标", size=16, color=NAVY, bold=True)
    data = [
        ["指标", "目标", "当前"],
        ["首句响应", "≤ 15 s", "14.2 s（模拟）\n8.2 s（网页）"],
        ["上传方式", "录音期间并行", "边录边传；收尾含云端处理"],
        ["自动化测试", "全部通过", "442 项"],
        ["云端接口", "p95 ≤ 100 ms", "80 ms（mock 压测）"],
        ["断网恢复", "可恢复", "代码完成；补送待实测"],
    ]
    add_table(s, 6.65, 2.42, 5.95, 3.75, data, [1.55, 1.75, 2.65],
              font_size=12, row_heights=[0.5, 0.72, 0.62, 0.62, 0.62, 0.67])
    add_text(s, 6.65, 6.35, 5.95, 0.3,
             "注：14.2 s 为模拟节奏；板测可靠 4 轮中 3 轮 ≤15 s，长回答 32.3 s 待优化。",
             size=10, color=MUTED)
    notes(s, "我们的目标很具体：按一下键，说一句话，几十秒后面试官用语音追问你，"
             "最后出一份带评分的报告。指标上，首句响应压到 15 秒以内；"
             "目前云端模拟是 14.2 秒，网页端 8.2 秒；自动化测试 440 多项；"
             "断网时暂停、不丢进度。")


def slide_arch(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "03", "系统总体方案", 3)
    add_text(s, 0.72, 1.32, 11.9, 0.35,
             "手感在端 · 智能在云 · 数据可回看", size=16, color=BRAND, bold=True)

    boxes = [
        (0.72, "端侧 · openvela / NuttX", LIGHT, LINE,
         ["DMIC 录音 / 静音收尾", "五态状态机 + 按键 / LED", "LVGL 8 寸屏",
          "本地 TTS 缓存", "Wi-Fi 屏上配网"]),
        (4.9, "云端 · Flask + 小米 MIMO", SOFT_BLUE, RGBColor(0xC7, 0xD8, 0xFB),
         ["ASR 识别", "五段式 LLM 追问", "导演环 + 9615 题库", "四维评分 / 报告", "会话 / 成长 / 账号"]),
        (9.08, "Web · HTML / JS", LIGHT, LINE,
         ["对话与流式", "历史检索 / 筛选", "成长曲线", "报告导出", "扫码绑定"]),
    ]
    for x, title, fill, line, items in boxes:
        add_rect(s, x, 1.82, 3.55, 4.35, fill=fill, line=line, line_w=1.0)
        add_text(s, x + 0.22, 1.98, 3.1, 0.35, title, size=14.5, color=NAVY, bold=True)
        yy = 2.48
        for it in items:
            add_rect(s, x + 0.22, yy, 3.1, 0.56, fill=WHITE, line=line, line_w=0.8,
                     radius=0.12)
            add_text(s, x + 0.34, yy, 2.9, 0.56, it, size=11.5, color=INK,
                     anchor=MSO_ANCHOR.MIDDLE)
            yy += 0.68

    # 箭头与协议标签
    add_arrow(s, 4.32, 2.55, 0.52, 0.28)
    add_text(s, 4.18, 2.86, 0.85, 0.25, "chunked", size=9, color=MUTED,
             align=PP_ALIGN.CENTER)
    add_arrow(s, 4.32, 4.55, 0.52, 0.28)
    add_text(s, 4.10, 4.86, 1.0, 0.25, "SSE 逐句", size=9, color=MUTED,
             align=PP_ALIGN.CENTER)
    add_arrow(s, 8.50, 3.55, 0.52, 0.28)
    add_text(s, 8.36, 3.86, 0.85, 0.25, "HTTP/SSE", size=9, color=MUTED,
             align=PP_ALIGN.CENTER)

    add_rect(s, 0.72, 6.38, 11.91, 0.42, fill=RGBColor(0xF7, 0xF9, 0xFE),
             line=LINE, line_w=0.8, radius=0.2)
    add_text(s, 0.9, 6.38, 11.6, 0.42,
             "设备 → 云端：chunked 上传 PCM，失败回退整段 JSON；云端 → 设备：SSE 逐句音频，"
             "收到数据但无 done 时不重传。",
             size=10.5, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
    notes(s, "架构一句话：手感在端、智能在云。板端负责录音、播放、按键和屏幕；"
             "云端负责识别、追问、评分和报告；网页负责看记录和成长。"
             "通信上，录音时用 chunked 边录边传，回答用 SSE 逐句下发，设备边收边播；"
             "失败会回退整段上传，但收到过数据就不重传，避免同一回答记两次。")


def slide_device(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "04", "已完成 · 端侧（实物）", 4)

    add_image_fit(s, os.path.join(IMG_DIR, "作品实物图.jpg"), 0.72, 1.45,
                  2.15, 2.87, "整机实物（3D 打印外壳）")
    add_image_fit(s, os.path.join(IMG_DIR, "面试过程中.jpg"), 3.05, 1.45,
                  2.15, 2.87, "面试中的待机 / 录音状态")
    add_placeholder(s, 0.72, 4.92, 4.48, 1.55,
                    "【待补：板测截图 / 串口日志】\n\n首句延迟、上传耗时、断网补送")

    add_rect(s, 5.55, 1.45, 7.06, 0.52, fill=SOFT_BLUE, radius=0.16)
    add_text(s, 5.72, 1.45, 6.8, 0.52,
             "8 寸屏 · 3 按键 · 2 LED · 3D 打印外壳 95 × 82.5 × 24.2 mm",
             size=11.5, color=BRAND, anchor=MSO_ANCHOR.MIDDLE)

    # 状态机
    add_text(s, 5.55, 2.18, 6.8, 0.3, "五态状态机", size=13, color=NAVY, bold=True)
    states = ["IDLE", "REC", "UPLOAD", "PLAY", "ERROR"]
    x = 5.55
    for i, st in enumerate(states):
        add_rect(s, x, 2.55, 1.12, 0.42, fill=WHITE, line=LINE, line_w=0.9,
                 radius=0.14)
        add_text(s, x, 2.55, 1.12, 0.42, st, size=9.5, color=NAVY,
                 bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < len(states) - 1:
            add_text(s, x + 1.12, 2.55, 0.25, 0.42, "›", size=16, color=BRAND,
                     bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        x += 1.36

    features = [
        ("DMIC 16 kHz 录音，实时 RMS 判静音，说完自动收尾，最长 60 s。"),
        ("K1 开始 · K2 取消 / 补送 · K3 切换岗位；LED 指示录音/上传/播放。"),
        ("LVGL 四页：待机、Wi-Fi 配网、绑定二维码、面试状态。"),
        ("断网也能出声：6 句开场白与错误提示走本地 TTS 缓存。"),
    ]
    y = 3.25
    for i, text in enumerate(features):
        add_rect(s, 5.55, y, 7.06, 0.72, fill=WHITE, line=LINE, line_w=0.8,
                 radius=0.1)
        add_rect(s, 5.72, y + 0.2, 0.32, 0.32, fill=BRAND, radius=0.5)
        add_text(s, 5.72, y + 0.2, 0.32, 0.32, str(i + 1), size=10,
                 color=WHITE, bold=True, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, 6.18, y, 6.25, 0.72, text, size=11.5, color=INK,
                 anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.1)
        y += 0.86

    add_text(s, 5.55, 6.72, 7.06, 0.28,
             "镜像 d76e2597 已烧录；5 轮真机完成，断网补送待测。",
             size=10, color=MUTED)
    notes(s, "端侧是 5 个状态的状态机：待机、录音、上传、播放、错误。"
             "录音时实时算 RMS，说完自动收尾；按键 K1 开始、K2 取消或补送、K3 切岗位；"
             "屏幕四页，配网、二维码、面试状态都在上面。断网时开场白和错误提示走本地缓存。")


def slide_cloud(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "05", "已完成 · 云端与 Web", 5)
    add_text(s, 0.72, 1.32, 8.5, 0.35,
             "ASR → 五段式 LLM → 导演环 / 题库 → TTS",
             size=16, color=BRAND, bold=True)
    add_text(s, 8.9, 1.32, 4.35, 0.35, "新增：9 岗位题库 + 前端检索/打印",
             size=10.5, color=GREEN, align=PP_ALIGN.RIGHT)

    steps = ["ASR 识别", "五段式追问", "导演环 / 题库", "TTS 合成"]
    x = 0.72
    for i, st in enumerate(steps):
        add_rect(s, x, 1.78, 2.85, 0.62, fill=WHITE, line=RGBColor(0xC7, 0xD8, 0xFB),
                 line_w=1.0, radius=0.18)
        add_text(s, x, 1.78, 2.85, 0.62, st, size=12.5, color=NAVY, bold=True,
                 align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < len(steps) - 1:
            add_text(s, x + 2.85, 1.78, 0.3, 0.62, "›", size=18, color=BRAND,
                     bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        x += 3.12

    dims = [("技术正确性", "30%"), ("深度与原理", "30%"),
            ("工程与场景", "25%"), ("表达与结构", "15%")]
    x = 0.72
    for name, weight in dims:
        add_rect(s, x, 2.58, 2.85, 0.52, fill=PALE_GREEN, radius=0.14)
        add_text(s, x + 0.16, 2.58, 1.9, 0.52, name, size=11, color=INK,
                 anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, x + 2.0, 2.58, 0.7, 0.52, weight, size=13, color=GREEN,
                 bold=True, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        x += 3.12

    add_image_fit(s, os.path.join(IMG_DIR, "对话过程.png"), 0.72, 3.35,
                  4.95, 2.67, "对话过程：逐句流式 + 报告")
    add_image_fit(s, os.path.join(IMG_DIR, "面试报告.png"), 5.95, 3.35,
                  2.95, 2.61, "面试报告：四维评分 + 证据")
    add_image_fit(s, os.path.join(IMG_DIR, "成长曲线.png"), 9.18, 3.35,
                  3.0, 2.43, "成长曲线：同岗位跨场次")

    add_text(s, 0.72, 6.35, 11.9, 0.5,
             "题库 9615 道 / 9 个岗位（含前端/后端/算法）；评分证据逐字校验；报告支持 Markdown / JSON / PDF 导出。",
             size=11, color=MUTED)
    notes(s, "云端把小米 MIMO 的识别、大模型、合成串成一条面试流水线，"
             "题库里有 2800 多道真题，追问贴着候选人自己说的内容。"
             "评分是四个维度加权，每条证据都要求是候选人的原话，不能概括。"
             "网页上能看每轮对话、报告和成长曲线，也能导出 PDF。")


def slide_metrics(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "06", "实测数据", 6)
    add_text(s, 0.72, 1.32, 6.3, 0.35,
             "首句响应：从「录完再传、整段合成」到流式分句",
             size=14.5, color=BRAND, bold=True)

    # 手绘横向条形图
    add_text(s, 0.72, 1.82, 1.5, 0.3, "端侧首句", size=11.5, color=NAVY, bold=True)
    add_text(s, 0.72, 3.02, 1.5, 0.3, "网页首句", size=11.5, color=NAVY, bold=True)
    max_v = 26.0
    bar_x, bar_max_w = 2.15, 3.5

    def bar(y, label, value, color):
        w = bar_max_w * value / max_v
        add_text(s, 2.15, y - 0.02, 0.9, 0.28, label, size=9.5, color=MUTED)
        add_rect(s, 3.0, y, w, 0.28, fill=color, radius=0.25)
        add_text(s, 3.0 + w + 0.08, y - 0.02, 0.75, 0.3, f"{value}s",
                 size=10, color=color, bold=True)

    bar(2.18, "旧方案", 24.0, GREY_BAR)
    bar(2.58, "新方案", 14.2, BRAND)
    bar(3.38, "旧方案", 12.0, GREY_BAR)
    bar(3.78, "新方案", 8.2, BRAND)

    add_plain_rect(s, 3.0, 4.28, bar_max_w, 0.02, LINE)
    for tick in (0, 10, 20):
        tx = 3.0 + bar_max_w * tick / max_v
        add_text(s, tx - 0.18, 4.36, 0.36, 0.22, str(tick), size=8.5,
                 color=RGBColor(0x9A, 0xA5, 0xB5), align=PP_ALIGN.CENTER)
    add_text(s, 3.0 + bar_max_w + 0.08, 4.36, 0.3, 0.22, "秒", size=8.5,
             color=RGBColor(0x9A, 0xA5, 0xB5))
    add_text(s, 0.72, 4.75, 6.3, 0.55,
             "旧方案 23~25 s（端侧）/ ≈12 s（网页）；\n新方案为模拟设备节奏与真实网页链路。",
             size=10.5, color=MUTED, line_spacing=1.25)

    add_text(s, 7.1, 1.82, 5.5, 0.35, "其它指标", size=14, color=NAVY, bold=True)
    data = [
        ["指标", "数值"],
        ["边录边传", "已启用；收尾含云端处理"],
        ["自动化测试", "442 项通过"],
        ["云端压测", "241 req/s · p95 80 ms · 0 错"],
        ["板测首句（可靠 4 轮）", "3/4 ≤15 s；长回答 32.3 s"],
        ["断网补送", "未实测"],
        ["单场连续", "约 8 min / 5 轮"],
    ]
    add_table(s, 7.1, 2.3, 5.5, 3.55, data, [1.55, 3.95], font_size=11,
              row_heights=[0.48, 0.52, 0.5, 0.62, 0.48, 0.48, 0.48])
    add_text(s, 7.1, 6.05, 5.5, 0.3,
             "压测为 mock 链路 16 并发；板测来自 2026-11-29 真机会话；报告轮音频修复后定性通过，断网补送未测。",
             size=10, color=MUTED)
    notes(s, "延迟是我们花力气最多的地方。原来一轮要等二十多秒，"
             "定位后发现不是模型慢，是「录完才传、整段生成完才合成」。"
             "改成边录边传、流式输出、分句合成以后，首句从 23 到 25 秒降到 14 秒左右；"
             "网页端 8 秒。压测 16 并发、p95 80 毫秒、零错误。")


def slide_problems(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "07", "难点与对策", 7)
    add_text(s, 0.72, 1.32, 11.9, 0.35,
             "三个问题都在真机上定位，不是纸面推演。",
             size=15, color=BRAND, bold=True)

    rows = [
        ("01", "Wi-Fi 驱动并发崩溃",
         "现象：联网偶发 data abort。原因：驱动在堆锁外遍历堆，与 malloc 并发。",
         "对策：联网初始化放主线程 + 驱动统计改固定值。结果：连续上板不再崩。"),
        ("02", "进 nsh 后断网",
         "现象：进命令行网卡地址被重置。原因：CONFIG_NSH_NETINIT 每次启动都 netinit。",
         "对策：串口逃逸起精简 sh + 直接 spawn 配网命令。结果：逃逸不断网。"),
        ("03", "首句响应慢",
         "现象：一轮要等 20 多秒。原因：录完才传、整段文本生成完才合成。",
         "对策：边录边传 + LLM 流式 + 分句 TTS + SSE。结果：23~25 s → 14.2 s。"),
    ]
    y = 1.85
    for no, title, line1, line2 in rows:
        add_rect(s, 0.72, y, 11.91, 1.52, fill=WHITE, line=LINE, line_w=1.0)
        add_rect(s, 0.95, y + 0.24, 0.58, 0.58, fill=SOFT_BLUE, radius=0.2)
        add_text(s, 0.95, y + 0.24, 0.58, 0.58, no, size=13, color=BRAND,
                 bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, 1.72, y + 0.18, 10.6, 0.35, title, size=16, color=NAVY, bold=True)
        add_text(s, 1.72, y + 0.6, 10.6, 0.35, line1, size=11.5, color=MUTED,
                 line_spacing=1.15)
        add_text(s, 1.72, y + 1.02, 10.6, 0.35, line2, size=11.5, color=INK,
                 line_spacing=1.15)
        y += 1.68
    notes(s, "三个坑。第一，Wi-Fi 驱动统计堆内存时没加锁，和业务线程并发会直接崩，"
             "我们把联网初始化放到主线程，并改了驱动的统计函数。"
             "第二，进命令行会重置网卡，所以串口逃逸改起精简 sh，配网直接调内置命令。"
             "第三，延迟，刚才说的三步改造。")


def slide_left(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "08", "剩余任务与风险", 8)
    add_text(s, 0.72, 1.32, 6.2, 0.35, "到周计划", size=15, color=BRAND, bold=True)

    items = [
        ("11/30–12/6", "板测收口", "断网补送、长回答首句优化、报告播放时长"),
        ("12/7–12/13", "生产部署", "waitress/gunicorn + 部署清单复测"),
        ("12/14–12/20", "板端 9 岗位验证", "重编 9 岗位固件；真实场次录制"),
        ("12/21–12/27", "期末演示准备", "脚本、PPT、视频、答辩问答"),
    ]
    y = 1.9
    for date, title, desc in items:
        add_rect(s, 0.72, y, 6.1, 1.0, fill=WHITE, line=LINE, line_w=0.9)
        add_text(s, 0.95, y + 0.12, 1.35, 0.3, date, size=10.5, color=BRAND, bold=True)
        add_text(s, 2.35, y + 0.1, 4.2, 0.3, title, size=14, color=NAVY, bold=True)
        add_text(s, 2.35, y + 0.46, 4.2, 0.4, desc, size=10.5, color=MUTED)
        y += 1.15

    add_text(s, 7.1, 1.32, 5.5, 0.35, "风险与应对", size=15, color=AMBER, bold=True)
    risks = [
        ("板子只有一台", "杨灿主测，陈希/朱慧婷配合烧录与问题定位。"),
        ("9 岗位要重编固件", "d76e2597 仍是 6 岗位；合并后重编、烧录再验 K3。"),
        ("视频要全员出镜", "本周内统一拍摄，提前约时间、写分镜。"),
        ("长回答首句 32.3 s", "优化 LLM/TTS 首句；断网补送仍待测。"),
    ]
    y = 1.9
    for title, desc in risks:
        add_rect(s, 7.1, y, 5.53, 0.92, fill=PALE_AMBER, radius=0.1)
        add_text(s, 7.3, y + 0.1, 5.1, 0.28, title, size=12.5, color=RGBColor(0x8A, 0x4B, 0x00), bold=True)
        add_text(s, 7.3, y + 0.43, 5.1, 0.4, desc, size=10.5, color=RGBColor(0x7A, 0x4A, 0x12),
                 line_spacing=1.15)
        y += 1.05

    add_text(s, 7.1, 6.3, 5.53, 0.3,
             "本周优先：补断网补送与成片，再定期末演示脚本。",
             size=10.5, color=MUTED)
    notes(s, "剩下的四件事：板测收口、生产部署、板端 9 岗位验证、录真实场次。"
             "风险主要是板子只有一台、题库迁移会动测试、视频要全员出镜，"
             "我们已经在排期里留了缓冲。")


def slide_team(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    header(s, "09", "分工与协作", 9)
    add_text(s, 0.72, 1.32, 11.9, 0.35,
             "每人独立提交，报告附提交记录截图。", size=15, color=BRAND, bold=True)

    members = [
        ("刘宇童", "总体方案 / 端侧 / 云端 / Web / 集成", "核心代码、报告、PPT", BRAND),
        ("陈希", "Web 前端", "检索 / 筛选、打印样式", GREEN),
        ("杨灿", "测试与演示视频", "5 轮真机、442 项、报告音频修复、视频", AMBER),
        ("朱慧婷", "题库迁移", "9615 道 / 9 岗位、测试、文档", RGBColor(0x7C, 0x3A, 0xED)),
    ]
    positions = [(0.72, 1.95), (6.72, 1.95), (0.72, 3.55), (6.72, 3.55)]
    for (name, role, deliver, color), (x, y) in zip(members, positions):
        add_rect(s, x, y, 5.75, 1.35, fill=WHITE, line=LINE, line_w=1.0)
        add_rect(s, x, y, 0.12, 1.35, fill=color, radius=0.2)
        add_text(s, x + 0.35, y + 0.16, 1.6, 0.35, name, size=17, color=NAVY, bold=True)
        add_text(s, x + 0.35, y + 0.58, 5.1, 0.3, role, size=11.5, color=MUTED)
        add_text(s, x + 0.35, y + 0.92, 5.1, 0.3, "交付：" + deliver, size=10.5, color=color)

    add_rect(s, 0.72, 5.25, 11.91, 1.05, fill=SOFT_BLUE, radius=0.12)
    add_text(s, 0.95, 5.33, 11.45, 0.85,
             "协作方式：每人一条分支（midterm/姓名）→ 刘宇童 review → 合并；"
             "提交作者必须是本人账号；不代写、不代提交。",
             size=12, color=NAVY, line_spacing=1.25)
    add_text(s, 0.95, 6.35, 11.45, 0.3,
             "贡献占比：刘宇童 40% · 杨灿 20% · 陈希 20% · 朱慧婷 20%。",
             size=9.5, color=MUTED)
    add_text(s, 0.72, 6.65, 11.9, 0.35, "谢谢，欢迎提问。", size=14, color=MUTED)
    notes(s, "分工上，我负责总体和核心技术，陈希做 Web 前端，杨灿做测试和视频，"
             "朱慧婷做题库迁移；每人都独立提交，报告里有各自的记录。")
    add_text(s, 9.5, 6.65, 3.1, 0.35,
             "github.com/xunzhekafei/contest2026_151_mianbao",
             size=8.5, color=RGBColor(0x9A, 0xA5, 0xB5), align=PP_ALIGN.RIGHT)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)

    slide_cover(prs)
    slide_goals(prs)
    slide_arch(prs)
    slide_device(prs)
    slide_cloud(prs)
    slide_metrics(prs)
    slide_problems(prs)
    slide_left(prs)
    slide_team(prs)

    prs.save(OUT)
    print("✅ 生成", OUT, "（9 页）")


if __name__ == "__main__":
    main()
