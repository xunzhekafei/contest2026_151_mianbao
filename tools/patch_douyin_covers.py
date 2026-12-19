#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给抖音 4:3 / 3:4 封面补 openvela 标识与团队落款，并盖掉豆包水印。

输入：
  D:\\面包包\\demo\\抖音封面_4x3_原.png（1792x1344）
  D:\\面包包\\demo\\抖音封面_3x4_原.png（1344x1792）
输出：
  D:\\面包包\\demo\\视频封面_抖音_4x3.png
  D:\\面包包\\demo\\视频封面_抖音_3x4.png
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = r"D:\面包包\demo"
SRC4 = os.path.join(OUT, "抖音封面_4x3_原.png")
SRC3 = os.path.join(OUT, "抖音封面_3x4_原.png")
DST4 = os.path.join(OUT, "视频封面_抖音_4x3.png")
DST3 = os.path.join(OUT, "视频封面_抖音_3x4.png")

BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
REG = r"C:\Windows\Fonts\msyh.ttc"
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
CYAN = (34, 211, 238)
GOLD = (251, 191, 36)


def F(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, size)


def badge(d, x, y):
    size = 24
    f = F(size)
    parts = [("2026 首届 ", WHITE), ("openvela", CYAN),
             (" AI 硬件开发者大赛", WHITE), (" · 参赛作品", GOLD)]
    total = sum(d.textlength(t, font=f) for t, _ in parts) + 80
    d.rounded_rectangle((x, y, x + total, y + 64), radius=32,
                        fill=(9, 18, 34, 228), outline=(34, 211, 238, 130),
                        width=2)
    d.ellipse((x + 22, y + 25, x + 36, y + 39), fill=CYAN)
    tx = x + 48
    for t, c in parts:
        d.text((tx, y + 32), t, font=f, fill=c, anchor="lm")
        tx += d.textlength(t, font=f)


def footer(im):
    w, h = im.size
    bar_h = 74
    layer = Image.new("RGBA", (w, bar_h), (7, 13, 24, 246))
    d = ImageDraw.Draw(layer)
    d.line([(0, 0), (w, 0)], fill=(34, 211, 238, 60), width=2)
    d.text((45, bar_h - 30), "面包队 · 北京邮电大学", font=F(22), fill=WHITE,
           anchor="lm")
    d.text((w - 45, bar_h - 30), "github.com/xunzhekafei/contest2026_151_mianbao",
           font=F(12, False), fill=MUTED, anchor="rm")
    im.alpha_composite(layer, (0, h - bar_h))


def patch(src, dst):
    im = Image.open(src).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    badge(d, 42, 32)
    footer(im)
    im.convert("RGB").save(dst, quality=95)
    print("OK", dst)


if __name__ == "__main__":
    patch(SRC4, DST4)
    patch(SRC3, DST3)
