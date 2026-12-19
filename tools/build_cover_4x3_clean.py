#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4:3 封面（1440x1080）：只保留精修 16:9 终版里的元素。

元素：整机、标题/副标题/一句话、右下角图标架构、顶部 openvela 标识、底部落款。
不添加功能标签、三块架构框和网页截图。

输出：D:\\面包包\\demo\\视频封面_4x3_精修版.png
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

from build_video_cover import (
    F, WHITE, MUTED, BLUE, CYAN, LIGHT_BLUE,
    gradient, grid, glow, card, text, OUT_DIR,
)

SRC = os.path.join(OUT_DIR, "视频封面_横版_终版.png")
DST = os.path.join(OUT_DIR, "视频封面_4x3_精修版.png")
W, H = 1440, 1080
GOLD = (251, 191, 36)


def badge(d, x, y):
    size = 20
    f = F(size)
    parts = [("2026 首届 ", WHITE), ("openvela", CYAN),
             (" AI 硬件开发者大赛", WHITE), (" · 参赛作品", GOLD)]
    total = sum(d.textlength(t, font=f) for t, _ in parts) + 70
    d.rounded_rectangle((x, y, x + total, y + 56), radius=28,
                        fill=(9, 18, 34, 225), outline=(34, 211, 238, 130),
                        width=2)
    d.ellipse((x + 22, y + 21, x + 34, y + 33), fill=CYAN)
    tx = x + 46
    for t, c in parts:
        d.text((tx, y + 28), t, font=f, fill=c, anchor="lm")
        tx += d.textlength(t, font=f)


def footer(im):
    w, h = im.size
    layer = Image.new("RGBA", (w, 64), (7, 13, 24, 230))
    d = ImageDraw.Draw(layer)
    d.text((45, 32), "面包队 · 北京邮电大学", font=F(20), fill=WHITE, anchor="lm")
    d.text((w - 45, 32), "2026 · openvela", font=F(15), fill=MUTED, anchor="rm")
    im.alpha_composite(layer, (0, h - 64))


def soft_paste(base, img, xy, radius=24, feather=18):
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(feather))
    base.paste(img, xy, mask)


def draw_diagram(base):
    """在 4:3 背景上重画 16:9 里的三端图标架构。"""
    line_c = (96, 165, 250)
    c_left = (96, 165, 250)
    c_mid = (34, 211, 238)
    c_right = (167, 139, 250)

    def paint(dr, ghost):
        w = 9 if ghost else 2
        def c(col):
            return col + (80,) if ghost else col

        # 连线
        dr.line([(1010, 752), (760, 795)], fill=c(line_c), width=w)
        dr.line([(1010, 752), (1260, 795)], fill=c(line_c), width=w)
        dr.line([(810, 830), (1210, 830)], fill=c(line_c), width=w)
        dr.ellipse((1005, 747, 1015, 757), fill=c(c_mid))
        # 顶部小节点
        dr.rounded_rectangle((994, 728, 1026, 750), radius=7,
                             outline=c(c_mid), width=w)
        dr.line([(1003, 739), (1017, 739)], fill=c(c_mid), width=w)

        # 左：显示器
        dr.rounded_rectangle((717, 803, 803, 857), radius=6,
                             outline=c(c_left), width=w)
        dr.rounded_rectangle((727, 812, 793, 845), radius=3,
                             outline=c(c_left), width=w)
        dr.line([(760, 857), (760, 870)], fill=c(c_left), width=w)
        dr.line([(740, 870), (780, 870)], fill=c(c_left), width=w)
        dr.ellipse((748, 823, 754, 829), fill=c(c_left))
        dr.ellipse((766, 823, 772, 829), fill=c(c_left))

        # 中：云（单条外轮廓）
        cloud = [(976, 846), (976, 832), (984, 824), (996, 822),
                 (1000, 810), (1012, 804), (1024, 808), (1032, 818),
                 (1040, 822), (1044, 832), (1044, 846), (976, 846)]
        dr.line(cloud, fill=c(c_mid), width=w, joint="curve")
        dr.line([(1006, 826), (1006, 838)], fill=c(c_mid), width=w)

        # 右：网络/地球
        dr.ellipse((1230, 800, 1290, 860), outline=c(c_right), width=w)
        dr.ellipse((1249, 800, 1271, 860), outline=c(c_right), width=w)
        dr.line([(1230, 830), (1290, 830)], fill=c(c_right), width=w)
        dr.ellipse((1284, 806, 1296, 818), fill=c(c_right))

    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    paint(ImageDraw.Draw(glow), True)
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(base, "RGBA")
    paint(d, False)
    d.text((760, 902), "端侧设备", font=F(23), fill=WHITE, anchor="mm")
    d.text((1010, 902), "云端智能", font=F(23), fill=WHITE, anchor="mm")
    d.text((1260, 902), "网络协同", font=F(23), fill=WHITE, anchor="mm")


def main():
    src = Image.open(SRC).convert("RGB")

    base = gradient(W, H)
    base = grid(base, 56)
    base = glow(base, (780, 160, 1500, 760), (37, 99, 235, 55), 110)
    base = glow(base, (20, 400, 620, 960), (14, 165, 233, 35), 100)

    d = ImageDraw.Draw(base, "RGBA")
    badge(d, 45, 30)

    # 左侧整机（精修 16:9 里的银色设备）
    device = src.crop((40, 140, 820, 1060))
    base = card(base, (45, 120), (560, 780), device, radius=28,
                border=(96, 165, 250, 160))
    d = ImageDraw.Draw(base, "RGBA")

    # 标题：在右侧栏水平居中，并在上方空间垂直居中
    cx = 1045
    w1 = d.textlength("预面 ", font=F(96))
    w2 = d.textlength("Preview", font=F(96))
    tx = cx - (w1 + w2) / 2
    d.rounded_rectangle((cx - 44, 250, cx + 44, 258), radius=4, fill=BLUE)
    text(d, (tx, 289), "预面 ", 96, WHITE)
    text(d, (tx + w1, 289), "Preview", 96, LIGHT_BLUE)
    text(d, (cx, 441), "AI 模拟面试官", 48, CYAN, anchor="ma")
    text(d, (cx, 533), "按下开始，完成一整场语音面试", 26, (199, 210, 254), anchor="ma")

    # 右下角图标架构：按 16:9 的元素重画，避免贴块
    draw_diagram(base)

    footer(base)
    base.convert("RGB").save(DST, quality=95)
    print("OK", DST)


if __name__ == "__main__":
    main()
