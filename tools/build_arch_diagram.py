#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「预面 Preview」系统架构图（浅色 / 深色两版，16:9）。

用法：
    python tools/build_arch_diagram.py [输出目录]
默认输出到 D:\\面包包\\demo\\中期材料\\系统架构图_可编辑.pptx。
再用 PowerPoint 导出 系统架构图_浅色.png / 系统架构图_深色.png。
"""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.dml import MSO_LINE
from pptx.oxml.ns import qn
from lxml import etree

FONT = "Microsoft YaHei"
W, H = 13.333, 7.5
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else r"D:\面包包\demo\中期材料"
OUT = os.path.join(OUT_DIR, "系统架构图_可编辑.pptx")


def set_font(run, size, bold=False, color=None, name=FONT):
    f = run.font
    f.name = name
    f.size = Pt(size)
    f.bold = bold
    if color is not None:
        f.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rPr, qn("a:ea"))
    ea.set("typeface", name)


def add_text(slide, x, y, w, h, text, size=10, color=None, bold=False,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.05):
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
        r = p.add_run()
        r.text = line
        set_font(r, size, bold, color)
    return tb


def add_rect(slide, x, y, w, h, fill, line=None, line_w=1.0, radius=0.08,
             dash=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x),
                                 Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
        if dash is not None:
            shp.line.dash_style = dash
    try:
        shp.adjustments[0] = radius
    except Exception:
        pass
    spPr = shp._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))
    return shp


def add_arrow(slide, x, y, w, h, color, direction="right"):
    shape_type = {
        "right": MSO_SHAPE.RIGHT_ARROW,
        "left": MSO_SHAPE.LEFT_ARROW,
        "down": MSO_SHAPE.DOWN_ARROW,
    }[direction]
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y),
                                 Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = color
    shp.line.fill.background()
    spPr = shp._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))
    return shp


def add_dashed(slide, x1, y1, x2, y2, color):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1),
                                      Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(1.0)
    line.line.dash_style = MSO_LINE.DASH


# ---------------------------------------------------------------------------
# 两套主题
# ---------------------------------------------------------------------------
LIGHT = dict(
    bg=RGBColor(0xFF, 0xFF, 0xFF),
    ink=RGBColor(0x1F, 0x2A, 0x44),
    muted=RGBColor(0x5B, 0x65, 0x77),
    device_line=RGBColor(0x3B, 0x6E, 0xF6),
    device_fill=RGBColor(0xEE, 0xF4, 0xFF),
    cloud_line=RGBColor(0x0F, 0x9D, 0x8A),
    cloud_fill=RGBColor(0xE8, 0xF7, 0xF4),
    web_line=RGBColor(0x7C, 0x3A, 0xED),
    web_fill=RGBColor(0xF3, 0xEE, 0xFF),
    chip_fill=RGBColor(0xFF, 0xFF, 0xFF),
    chip_line=RGBColor(0xD9, 0xE1, 0xEF),
    up=RGBColor(0x3B, 0x6E, 0xF6),
    down=RGBColor(0xD9, 0x77, 0x06),
    fallback=RGBColor(0x9A, 0xA5, 0xB5),
    strip_fill=RGBColor(0xF6, 0xF8, 0xFC),
    strip_line=RGBColor(0xD9, 0xE1, 0xEF),
)
DARK = dict(
    bg=RGBColor(0x1F, 0x2A, 0x44),
    ink=RGBColor(0xEA, 0xF0, 0xFF),
    muted=RGBColor(0xA9, 0xB6, 0xD0),
    device_line=RGBColor(0x4F, 0x8B, 0xFF),
    device_fill=RGBColor(0x26, 0x32, 0x4D),
    cloud_line=RGBColor(0x2D, 0xD4, 0xBF),
    cloud_fill=RGBColor(0x23, 0x3A, 0x46),
    web_line=RGBColor(0xA7, 0x8B, 0xFA),
    web_fill=RGBColor(0x2E, 0x2A, 0x4A),
    chip_fill=RGBColor(0x2B, 0x38, 0x55),
    chip_line=RGBColor(0x3C, 0x4C, 0x6E),
    up=RGBColor(0x4F, 0x8B, 0xFF),
    down=RGBColor(0xF5, 0x9E, 0x0B),
    fallback=RGBColor(0x6B, 0x7A, 0x99),
    strip_fill=RGBColor(0x26, 0x32, 0x4D),
    strip_line=RGBColor(0x3A, 0x4A, 0x6B),
)


def build_slide(prs, t):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    # 背景
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(W), Inches(H))
    bg.fill.solid()
    bg.fill.fore_color.rgb = t["bg"]
    bg.line.fill.background()
    spPr = bg._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))

    # 标题
    add_text(s, 0.45, 0.34, 9.6, 0.5, "预面 Preview · 端云协同系统架构",
             size=24, color=t["ink"], bold=True)
    add_text(s, 0.45, 0.78, 9.6, 0.3,
             "手感在端 · 智能在云 · 数据可回看",
             size=12, color=t["up"], bold=True)
    add_text(s, 10.8, 0.34, 2.1, 0.3, "中期检查 · 2026-11",
             size=9, color=t["muted"], align=PP_ALIGN.RIGHT)
    add_rect(s, 0.45, 1.1, 0.7, 0.05, t["up"], radius=0.2)

    # ---------------- 端侧 ----------------
    dx, dy, dw, dh = 0.45, 1.3, 3.45, 5.0
    add_rect(s, dx, dy, dw, dh, t["device_fill"], t["device_line"], 1.4, 0.04)
    add_text(s, dx + 0.18, dy + 0.12, dw - 0.3, 0.35,
             "端侧 · openvela / NuttX", size=13.5, color=t["ink"], bold=True)
    add_text(s, dx + 0.18, dy + 0.46, dw - 0.3, 0.25,
             "DshanPI openvela Devkit（R528 / T113S3）",
             size=8.2, color=t["muted"])

    add_text(s, dx + 0.18, 2.06, dw - 0.3, 0.24, "物理交互层",
             size=9.2, color=t["device_line"], bold=True)
    chips = ["DMIC 录音", "扬声器播放", "K1–K3 按键",
             "LED1/2 状态", "8 寸 LVGL 屏", "3D 打印外壳"]
    for i, text in enumerate(chips):
        cx = dx + 0.18 + (i % 2) * 1.48
        cy = 2.32 + (i // 2) * 0.33
        add_rect(s, cx, cy, 1.42, 0.27, t["chip_fill"], t["chip_line"], 0.7, 0.15)
        add_text(s, cx + 0.06, cy, 1.3, 0.27, text, size=7.6, color=t["ink"],
                 anchor=MSO_ANCHOR.MIDDLE)

    add_text(s, dx + 0.18, 3.42, dw - 0.3, 0.24, "应用层",
             size=9.2, color=t["device_line"], bold=True)
    add_text(s, dx + 0.18, 3.68, dw - 0.3, 0.2, "五态状态机",
             size=7.6, color=t["muted"])
    states = ["IDLE", "REC", "UPLOAD", "PLAY", "ERR"]
    sx = dx + 0.18
    for i, st in enumerate(states):
        add_rect(s, sx, 3.9, 0.55, 0.27, t["chip_fill"], t["chip_line"], 0.7, 0.18)
        add_text(s, sx, 3.9, 0.55, 0.27, st, size=6.4, color=t["ink"],
                 bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < len(states) - 1:
            add_text(s, sx + 0.55, 3.9, 0.13, 0.27, "›", size=9,
                     color=t["device_line"], bold=True,
                     align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        sx += 0.68

    app_lines = [
        ("音频", "DMIC 16 kHz/16 bit/单声道，RMS 900，最长 60 s"),
        ("网络", "chunked 上传 + SSE 解析 + 本地 TTS 缓存"),
        ("UI / 配网", "四页界面、轮数/音量、屏上 Wi-Fi"),
    ]
    y = 4.32
    for label, text in app_lines:
        add_rect(s, dx + 0.18, y, dw - 0.36, 0.36, t["chip_fill"],
                 t["chip_line"], 0.7, 0.12)
        add_text(s, dx + 0.27, y, 0.55, 0.36, label, size=7.2,
                 color=t["device_line"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, dx + 0.84, y, dw - 1.05, 0.36, text, size=6.9,
                 color=t["ink"], anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.0)
        y += 0.43

    add_text(s, dx + 0.18, 5.68, dw - 0.3, 0.5,
             "配置：app_config.h / Kconfig\nCLOUD_URL、ROLE、SILENCE_THRESHOLD 可运行期覆盖",
             size=6.6, color=t["muted"], line_spacing=1.15)

    # ---------------- 云端 ----------------
    cx0, cy0, cw, ch = 4.85, 1.3, 3.75, 5.0
    add_rect(s, cx0, cy0, cw, ch, t["cloud_fill"], t["cloud_line"], 1.4, 0.04)
    add_text(s, cx0 + 0.18, cy0 + 0.12, cw - 0.3, 0.35,
             "云端 · Flask + 小米 MIMO", size=13.5, color=t["ink"], bold=True)
    add_text(s, cx0 + 0.18, cy0 + 0.46, cw - 0.3, 0.25,
             "单进程 · HTTP / SSE · 会话落盘",
             size=8.2, color=t["muted"])

    add_text(s, cx0 + 0.18, 1.98, cw - 0.3, 0.2, "HTTP 入口",
             size=8.8, color=t["cloud_line"], bold=True)
    add_rect(s, cx0 + 0.18, 2.18, cw - 0.36, 0.55, t["chip_fill"],
             t["chip_line"], 0.7, 0.1)
    add_text(s, cx0 + 0.26, 2.18, cw - 0.5, 0.55,
             "/api/interview/stream（chunked + SSE）\n/live · /interview（回退）· /sessions · /growth · /export · /bind",
             size=6.5, color=t["ink"], anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.1)

    # 核心链路（纵向）
    px, pw = cx0 + 0.18, cw - 0.36
    add_rect(s, px, 2.86, pw, 0.36, t["chip_fill"], t["chip_line"], 0.8, 0.12)
    add_text(s, px, 2.86, pw, 0.36, "ASR 语音识别", size=9.5, color=t["ink"],
             bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    add_arrow(s, px + pw / 2 - 0.09, 3.24, 0.18, 0.12, t["cloud_line"], "down")
    add_rect(s, px, 3.38, pw, 0.68, t["chip_fill"], t["chip_line"], 0.8, 0.1)
    add_text(s, px + 0.08, 3.38, pw - 0.16, 0.68,
             "LLM：五段式 + 导演环\n题库 9615 道 / 9 岗位",
             size=8.8, color=t["ink"], bold=True, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.1)
    add_arrow(s, px + pw / 2 - 0.09, 4.08, 0.18, 0.12, t["cloud_line"], "down")
    add_rect(s, px, 4.22, pw, 0.34, t["chip_fill"], t["chip_line"], 0.8, 0.12)
    add_text(s, px, 4.22, pw, 0.34, "回复闸门 reply_guard", size=8.8,
             color=t["ink"], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    add_arrow(s, px + pw / 2 - 0.09, 4.58, 0.18, 0.12, t["cloud_line"], "down")
    add_rect(s, px, 4.72, pw, 0.36, t["chip_fill"], t["chip_line"], 0.8, 0.12)
    add_text(s, px, 4.72, pw, 0.36, "TTS 合成（冰糖音色）", size=9.5,
             color=t["ink"], bold=True, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)

    add_text(s, cx0 + 0.18, 5.22, cw - 0.3, 0.2, "支撑模块",
             size=8.8, color=t["cloud_line"], bold=True)
    support = ["会话落盘", "评分 30/30/25/15", "报告 MD/JSON/PDF",
               "成长 / 弱点", "账号 / 绑定", "异步笔记 / 逐题复盘"]
    for i, text in enumerate(support):
        sx2 = cx0 + 0.18 + (i % 2) * 1.7
        sy2 = 5.44 + (i // 2) * 0.29
        add_rect(s, sx2, sy2, 1.64, 0.24, t["chip_fill"], t["chip_line"], 0.7, 0.14)
        add_text(s, sx2 + 0.05, sy2, 1.54, 0.24, text, size=6.6, color=t["ink"],
                 anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)

    # ---------------- Web ----------------
    wx, wy, ww, wh = 9.45, 1.3, 3.45, 5.0
    add_rect(s, wx, wy, ww, wh, t["web_fill"], t["web_line"], 1.4, 0.04)
    add_text(s, wx + 0.18, wy + 0.12, ww - 0.3, 0.35,
             "Web / 手机 H5", size=13.5, color=t["ink"], bold=True)
    add_text(s, wx + 0.18, wy + 0.46, ww - 0.3, 0.25,
             "只读展示 + 文字演练 · HTTP / SSE",
             size=8.2, color=t["muted"])

    web_items = [
        ("对话", "面试官 / 候选人气泡，流式逐句"),
        ("历史", "检索 / 岗位筛选 / 排序"),
        ("成长", "总分趋势、四维对比、薄弱点"),
        ("报告", "四维评分、逐题复盘、MD/JSON/PDF"),
        ("账号", "扫码绑定、记录归属、多账号切换"),
    ]
    y = 2.08
    for title, desc in web_items:
        add_rect(s, wx + 0.18, y, ww - 0.36, 0.68, t["chip_fill"],
                 t["chip_line"], 0.8, 0.1)
        add_text(s, wx + 0.28, y + 0.06, 0.55, 0.58, title, size=8.2,
                 color=t["web_line"], bold=True, anchor=MSO_ANCHOR.MIDDLE)
        add_text(s, wx + 0.86, y + 0.06, ww - 1.1, 0.58, desc, size=7.2,
                 color=t["ink"], anchor=MSO_ANCHOR.MIDDLE, line_spacing=1.05)
        y += 0.76

    add_text(s, wx + 0.18, 5.92, ww - 0.3, 0.4,
             "网页不参与评分；评分与报告由云端后台生成",
             size=6.8, color=t["muted"], line_spacing=1.1)

    # ---------------- 协议箭头 ----------------
    # 上行：端 → 云
    add_arrow(s, 3.92, 2.42, 0.9, 0.25, t["up"], "right")
    add_text(s, 3.9, 2.72, 0.95, 0.34,
             "chunked PCM\n边录边传", size=6.6, color=t["up"],
             align=PP_ALIGN.CENTER, line_spacing=1.0)
    add_dashed(s, 3.92, 3.12, 4.85, 3.12, t["fallback"])
    add_text(s, 3.9, 3.18, 0.95, 0.3, "整段 WAV（回退）", size=6.2,
             color=t["fallback"], align=PP_ALIGN.CENTER, line_spacing=1.0)

    # 下行：云 → 端
    add_arrow(s, 3.92, 4.52, 0.9, 0.25, t["down"], "left")
    add_text(s, 3.9, 4.82, 0.95, 0.34,
             "SSE 逐句音频\nsentence / done", size=6.6, color=t["down"],
             align=PP_ALIGN.CENTER, line_spacing=1.0)
    add_dashed(s, 4.85, 5.22, 3.92, 5.22, t["fallback"])
    add_text(s, 3.9, 5.28, 0.95, 0.3, "JSON（回退）", size=6.2,
             color=t["fallback"], align=PP_ALIGN.CENTER, line_spacing=1.0)

    # 云 ↔ Web
    add_arrow(s, 8.62, 2.95, 0.8, 0.25, t["cloud_line"], "right")
    add_text(s, 8.58, 3.25, 0.9, 0.28, "HTTP / SSE", size=6.8,
             color=t["cloud_line"], align=PP_ALIGN.CENTER)
    add_arrow(s, 8.62, 4.25, 0.8, 0.25, t["web_line"], "left")
    add_text(s, 8.58, 4.55, 0.9, 0.28, "查询 / 绑定", size=6.8,
             color=t["web_line"], align=PP_ALIGN.CENTER)

    # ---------------- 底部信息条 ----------------
    add_rect(s, 0.45, 6.45, 12.45, 0.48, t["strip_fill"], t["strip_line"],
             0.8, 0.1)
    add_text(s, 0.62, 6.45, 12.1, 0.48,
             "硬件：DshanPI openvela Devkit（R528/T113S3）· DMIC · 扬声器 · 8 寸屏 · K1–K3 · LED1/2 · 3D 打印外壳 95×82.5×24.2 mm",
             size=7.4, color=t["ink"], anchor=MSO_ANCHOR.MIDDLE)
    add_text(s, 0.45, 7.02, 12.45, 0.3,
             "数据：会话快照 cloud/data/sessions · 题库 9615 道 / 9 岗位 · Skills 8 个（热加载）　｜　图例：实线=主链路，虚线=回退/可选",
             size=6.8, color=t["muted"])
    return s


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    build_slide(prs, LIGHT)
    build_slide(prs, DARK)
    prs.save(OUT)
    print("✅ 生成", OUT, "（2 页：浅色 / 深色）")


if __name__ == "__main__":
    main()
