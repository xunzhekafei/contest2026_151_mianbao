#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成作品视频封面：16:9（1920x1080）与 9:16（1080x1920）。

素材：
- 整机：documents/evidence/midterm/device_overview_2026-11-03.jpg
- 网页：D:\\面包包\\demo\\对话过程.png / 面试报告.png / 成长曲线.png
输出：D:\\面包包\\demo\\视频封面_16x9.png / 视频封面_9x16.png
"""
import os

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter

OUT_DIR = r"D:\面包包\demo"
DEVICE = r"d:\面包包\contest2026_151_mianbao\documents\evidence\midterm\device_overview_2026-11-03.jpg"
WEB1 = os.path.join(OUT_DIR, "对话过程.png")
WEB2 = os.path.join(OUT_DIR, "面试报告.png")
WEB3 = os.path.join(OUT_DIR, "成长曲线.png")

BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
REG = r"C:\Windows\Fonts\msyh.ttc"

WHITE = (248, 250, 252)
MUTED = (148, 163, 184)
BLUE = (59, 130, 246)
LIGHT_BLUE = (147, 197, 253)
CYAN = (34, 211, 238)
ORANGE = (245, 158, 11)
GREEN = (52, 211, 153)
CARD = (17, 26, 45, 255)
CARD_LINE = (45, 64, 100, 255)


def F(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, size)


def gradient(w, h, top=(10, 16, 30), bottom=(16, 27, 48)):
    img = Image.new("RGB", (1, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return img.resize((w, h)).convert("RGBA")


def glow(canvas, box, color, blur=90):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse(box, fill=color)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(canvas, layer)


def grid(canvas, step=64, color=(59, 130, 246, 14)):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = canvas.size
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=color, width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=color, width=1)
    return Image.alpha_composite(canvas, layer)


def rounded(img, size, radius):
    img = ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.42))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0], size[1]),
                                           radius=radius, fill=255)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(img, (0, 0))
    out.putalpha(mask)
    return out


def card(base, xy, size, image=None, radius=28, border=(70, 110, 170, 180),
         fill=(13, 22, 39, 235), pad=10):
    x, y = xy
    w, h = size
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((x - 8, y + 10, x + w + 8, y + h + 18),
                         radius=radius + 6, fill=(0, 0, 0, 110))
    base = Image.alpha_composite(base, shadow.filter(ImageFilter.GaussianBlur(18)))
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill,
                        outline=border, width=2)
    base = Image.alpha_composite(base, layer)
    if image is not None:
        pic = rounded(image, (w - pad * 2, h - pad * 2), max(8, radius - 8))
        base.alpha_composite(pic, (x + pad, y + pad))
    return base


def text(d, xy, s, size, fill=WHITE, bold=True, anchor="la"):
    d.text(xy, s, font=F(size, bold), fill=fill, anchor=anchor)


def pill(d, x, y, s, size=24, fill=(37, 99, 235, 230), fg=WHITE):
    f = F(size)
    bbox = d.textbbox((0, 0), s, font=f)
    w = bbox[2] - bbox[0] + 44
    h = size + 22
    d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=fill)
    d.text((x + 22, y + h / 2), s, font=f, fill=fg, anchor="lm")
    return w, h


def chip(d, x, y, w, h, label, dot):
    d.rounded_rectangle((x, y, x + w, y + h), radius=14,
                        fill=(17, 28, 48, 235), outline=(44, 64, 100, 255), width=2)
    d.ellipse((x + 20, y + h / 2 - 6, x + 32, y + h / 2 + 6), fill=dot)
    d.text((x + 46, y + h / 2), label, font=F(25), fill=WHITE, anchor="lm")


def box(d, x, y, w, h, title, sub, color):
    d.rounded_rectangle((x, y, x + w, y + h), radius=16,
                        fill=(17, 28, 48, 240), outline=color + (160,), width=2)
    d.text((x + w / 2, y + 28), title, font=F(21), fill=WHITE, anchor="mm")
    d.text((x + w / 2, y + h - 30), sub, font=F(14, False), fill=MUTED, anchor="mm")


def arrow(d, x1, y, x2, color=(96, 165, 250, 220)):
    d.line([(x1, y), (x2 - 12, y)], fill=color, width=3)
    d.polygon([(x2 - 12, y - 7), (x2, y), (x2 - 12, y + 7)], fill=color)


def load_device():
    im = Image.open(DEVICE)
    im = ImageOps.exif_transpose(im).convert("RGB")
    w, h = im.size
    # 只取左侧整机区域，避开右侧空白
    im = im.crop((int(w * 0.01), int(h * 0.02), int(w * 0.50), int(h * 0.98)))
    im = ImageEnhance.Contrast(im).enhance(1.06)
    im = ImageEnhance.Brightness(im).enhance(1.02)
    return im


def load_web(path):
    im = Image.open(path)
    return ImageOps.exif_transpose(im).convert("RGB")


def cover_16x9():
    W, H = 1920, 1080
    base = gradient(W, H)
    base = grid(base)
    base = glow(base, (1150, 220, 2050, 820), (37, 99, 235, 55), 120)
    base = glow(base, (60, 380, 720, 980), (14, 165, 233, 38), 110)

    d = ImageDraw.Draw(base, "RGBA")
    # 顶部徽章
    pill(d, 70, 60, "2026 首届 openvela AI 硬件开发者大赛 · 参赛作品", 22,
         fill=(30, 64, 175, 230))

    # 左侧整机
    base = card(base, (70, 150), (560, 760), load_device(), radius=30,
                border=(96, 165, 250, 160))
    d = ImageDraw.Draw(base, "RGBA")

    # 标题
    x = 690
    d.rounded_rectangle((x, 168, x + 90, 176), radius=4, fill=BLUE)
    text(d, (x, 190), "预面", 116, WHITE)
    w1 = d.textlength("预面 ", font=F(116))
    text(d, (x + w1, 190), "Preview", 116, LIGHT_BLUE)
    text(d, (x, 330), "AI 模拟面试官", 56, CYAN)
    text(d, (x, 408), "按一下键，完成一整场语音面试", 30, (199, 210, 254))

    # 功能标签
    cy = 470
    chip(d, x, cy, 270, 74, "按键即面试", BLUE)
    chip(d, x + 290, cy, 300, 74, "多轮语音追问", CYAN)
    chip(d, x, cy + 92, 300, 74, "四维评分报告", ORANGE)
    chip(d, x + 320, cy + 92, 250, 74, "成长曲线", GREEN)

    # 迷你架构
    text(d, (x, 668), "端云协同架构", 21, MUTED)
    by, bh, bw = 700, 104, 268
    box(d, x, by, bw, bh, "端侧 R528", "录音 · 播放 · 按键", (96, 165, 250))
    arrow(d, x + bw + 8, by + bh / 2, x + bw + 44)
    box(d, x + bw + 52, by, bw, bh, "云端 ASR·LLM·TTS", "题库 · 评分 · 报告", (34, 211, 238))
    arrow(d, x + 2 * bw + 60, by + bh / 2, x + 2 * bw + 96)
    box(d, x + 2 * bw + 104, by, bw - 8, bh, "Web / 手机", "对话 · 历史 · 成长", (167, 139, 250))

    # 网页界面
    text(d, (x, 838), "作品界面", 21, MUTED)
    works = [(WEB1, 330, 170), (WEB2, 330, 170), (WEB3, 330, 170)]
    wx = x
    for path, ww, hh in works:
        if os.path.exists(path):
            base = card(base, (wx, 872), (ww, hh), load_web(path), radius=14,
                        border=(70, 110, 170, 150), pad=6)
            d = ImageDraw.Draw(base, "RGBA")
        wx += ww + 22

    # 底部
    text(d, (70, 980), "面包队 · 北京邮电大学", 24, WHITE)
    text(d, (70, 1022), "github.com/xunzhekafei/contest2026_151_mianbao",
         14, MUTED, bold=False)

    out = os.path.join(OUT_DIR, "视频封面_16x9.png")
    base.convert("RGB").save(out, quality=95)
    print("OK", out)


def cover_9x16():
    W, H = 1080, 1920
    base = gradient(W, H)
    base = grid(base, 56)
    base = glow(base, (520, 300, 1250, 1050), (37, 99, 235, 55), 120)
    base = glow(base, (0, 700, 600, 1500), (14, 165, 233, 35), 110)

    d = ImageDraw.Draw(base, "RGBA")
    pill(d, 60, 70, "2026 首届 openvela AI 硬件开发者大赛 · 参赛作品", 22)

    text(d, (60, 150), "预面", 92, WHITE)
    w1 = d.textlength("预面 ", font=F(92))
    text(d, (60 + w1, 150), "Preview", 92, LIGHT_BLUE)
    text(d, (60, 280), "AI 模拟面试官", 46, CYAN)
    text(d, (60, 350), "按一下键，完成一整场语音面试", 25, (199, 210, 254))

    base = card(base, (110, 420), (860, 760), load_device(), radius=30,
                border=(96, 165, 250, 160))
    d = ImageDraw.Draw(base, "RGBA")

    cy = 1240
    chip(d, 60, cy, 460, 84, "按键即面试", BLUE)
    chip(d, 550, cy, 460, 84, "多轮语音追问", CYAN)
    chip(d, 60, cy + 104, 460, 84, "四维评分报告", ORANGE)
    chip(d, 550, cy + 104, 460, 84, "成长曲线", GREEN)

    text(d, (60, 1490), "端云协同架构", 21, MUTED)
    by, bh, bw = 1522, 112, 280
    box(d, 60, by, bw, bh, "端侧 R528", "录音 · 播放 · 按键", (96, 165, 250))
    arrow(d, 60 + bw + 8, by + bh / 2, 60 + bw + 44)
    box(d, 388, by, bw, bh, "云端 ASR·LLM·TTS", "题库 · 评分", (34, 211, 238))
    arrow(d, 388 + bw + 8, by + bh / 2, 388 + bw + 44)
    box(d, 716, by, bw - 8, bh, "Web / 手机", "对话 · 成长", (167, 139, 250))

    text(d, (60, 1780), "面包队 · 北京邮电大学", 24, WHITE)
    text(d, (60, 1826), "github.com/xunzhekafei/contest2026_151_mianbao",
         14, MUTED, bold=False)

    out = os.path.join(OUT_DIR, "视频封面_9x16.png")
    base.convert("RGB").save(out, quality=95)
    print("OK", out)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    cover_16x9()
    cover_9x16()
