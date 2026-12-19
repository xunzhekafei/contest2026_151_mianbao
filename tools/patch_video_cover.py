#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在其它工具生成的封面上补 openvela 标识、团队落款和竖版端云架构。

输入：
  D:\\面包包\\demo\\视频封面_横版_原.png
  D:\\面包包\\demo\\视频封面_竖版_原.png
输出：
  D:\\面包包\\demo\\视频封面_横版_终版.png
  D:\\面包包\\demo\\视频封面_竖版_终版.png
"""
import os

from PIL import Image, ImageDraw, ImageFont

OUT = r"D:\面包包\demo"
H_IMG = os.path.join(OUT, "视频封面_横版_原.png")
V_IMG = os.path.join(OUT, "视频封面_竖版_原.png")
H_OUT = os.path.join(OUT, "视频封面_横版_终版.png")
V_OUT = os.path.join(OUT, "视频封面_竖版_终版.png")

BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
REG = r"C:\Windows\Fonts\msyh.ttc"
WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
CYAN = (34, 211, 238)
BLUE = (96, 165, 250)
PURPLE = (167, 139, 250)
GOLD = (251, 191, 36)


def F(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, size)


def badge(draw, x, y, height=64):
    size = 24
    f = F(size)
    parts = [("2026 首届 ", WHITE), ("openvela", CYAN),
             (" AI 硬件开发者大赛", WHITE), (" · 参赛作品", GOLD)]
    total = sum(draw.textlength(t, font=f) for t, _ in parts) + 82
    draw.rounded_rectangle((x, y, x + total, y + height), radius=height // 2,
                           fill=(9, 18, 34, 225), outline=(34, 211, 238, 130),
                           width=2)
    # 小标识点
    draw.ellipse((x + 22, y + height / 2 - 7, x + 36, y + height / 2 + 7),
                 fill=CYAN)
    tx = x + 48
    for text, color in parts:
        draw.text((tx, y + height / 2), text, font=f, fill=color, anchor="lm")
        tx += draw.textlength(text, font=f)


def cover_watermark(im, x, y, w, h):
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 0, w, h), radius=18, fill=(7, 13, 24, 255))
    im.alpha_composite(layer, (x, y))


def fix_vertical_typo(im):
    # 用屏幕左侧的同高背景覆盖「压前岗位」那一行，再重写正确文字
    patch = im.crop((180, 1026, 350, 1074)).resize((560, 48), Image.LANCZOS)
    im.paste(patch, (376, 1026))
    d = ImageDraw.Draw(im, "RGBA")
    d.text((655, 1050), "压力档位：标准（按 K2 切换）", font=F(26),
           fill=(255, 255, 255), anchor="mm")


def bottom_bar(im):
    w, h = im.size
    layer = Image.new("RGBA", (w, 64), (7, 13, 24, 220))
    d = ImageDraw.Draw(layer)
    d.text((60, 32), "面包队 · 北京邮电大学", font=F(20), fill=WHITE, anchor="lm")
    d.text((w - 60, 32), "2026 · openvela", font=F(16), fill=MUTED, anchor="rm")
    im.alpha_composite(layer, (0, h - 64))


def arch_box(d, x, y, w, h, title, sub, color):
    d.rounded_rectangle((x, y, x + w, y + h), radius=16,
                        fill=(10, 20, 36, 225), outline=color + (150,), width=2)
    d.text((x + w / 2, y + 38), title, font=F(21), fill=WHITE, anchor="mm")
    d.text((x + w / 2, y + h - 26), sub, font=F(13, False), fill=MUTED,
           anchor="mm")


def arrow(d, x1, y, x2, color=(96, 165, 250, 230)):
    d.line([(x1, y), (x2 - 12, y)], fill=color, width=3)
    d.polygon([(x2 - 12, y - 7), (x2, y), (x2 - 12, y + 7)], fill=color)


def patch_vertical(im):
    d = ImageDraw.Draw(im, "RGBA")
    # 顶部 openvela 标识
    badge(d, 60, 50)
    # 端云协同架构
    d.text((60, 1442), "端云协同架构", font=F(21), fill=MUTED)
    by, bh, bw = 1480, 112, 310
    arch_box(d, 60, by, bw, bh, "端侧 R528", "录音 · 播放 · 按键", BLUE)
    arrow(d, 60 + bw + 6, by + bh / 2, 60 + bw + 34)
    arch_box(d, 390, by, bw, bh, "云端 ASR·LLM·TTS", "题库 · 评分 · 报告", CYAN)
    arrow(d, 390 + bw + 6, by + bh / 2, 390 + bw + 34)
    arch_box(d, 720, by, bw - 10, bh, "Web / 手机", "对话 · 历史 · 成长", PURPLE)
    cover_watermark(im, im.size[0] - 270, im.size[1] - 104, 260, 92)
    bottom_bar(im)


def patch_horizontal(im):
    d = ImageDraw.Draw(im, "RGBA")
    badge(d, 60, 42)
    cover_watermark(im, im.size[0] - 330, im.size[1] - 142, 320, 88)
    bottom_bar(im)


def main():
    h = Image.open(H_IMG).convert("RGBA")
    v = Image.open(V_IMG).convert("RGBA")
    patch_horizontal(h)
    patch_vertical(v)
    h.convert("RGB").save(H_OUT, quality=95)
    v.convert("RGB").save(V_OUT, quality=95)
    print("OK", H_OUT)
    print("OK", V_OUT)


if __name__ == "__main__":
    main()
