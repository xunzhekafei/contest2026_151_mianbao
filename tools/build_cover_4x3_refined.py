#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 4:3 视频封面（1440x1080），用于 B 站首页推荐。

素材与配色复用 tools/build_video_cover.py：
- 真实整机照片（白色 3D 打印外壳）
- 三张网页截图
输出：D:\\面包包\\demo\\视频封面_4x3_精修版.png
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageDraw

from build_video_cover import (
    F, WHITE, MUTED, BLUE, CYAN, ORANGE, GREEN, LIGHT_BLUE,
    gradient, grid, glow, card, text, chip, box, arrow,
    load_web, OUT_DIR, WEB1, WEB2, WEB3,
)


def load_device():
    """从精修 16:9 终版里裁出银色整机，保持同一套视觉。"""
    im = Image.open(os.path.join(OUT_DIR, "视频封面_横版_终版.png")).convert("RGB")
    return im.crop((40, 140, 820, 1060))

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


def main():
    base = gradient(W, H)
    base = grid(base, 56)
    base = glow(base, (850, 180, 1550, 760), (37, 99, 235, 55), 110)
    base = glow(base, (30, 380, 620, 900), (14, 165, 233, 35), 100)

    d = ImageDraw.Draw(base, "RGBA")
    badge(d, 45, 30)

    # 左侧整机
    base = card(base, (45, 120), (500, 700), load_device(), radius=28,
                border=(96, 165, 250, 160))
    d = ImageDraw.Draw(base, "RGBA")

    # 右侧标题
    x = 585
    d.rounded_rectangle((x, 138, x + 70, 145), radius=4, fill=BLUE)
    text(d, (x, 160), "预面", 86, WHITE)
    w1 = d.textlength("预面 ", font=F(86))
    text(d, (x + w1, 160), "Preview", 86, LIGHT_BLUE)
    text(d, (x, 268), "AI 模拟面试官", 42, CYAN)
    text(d, (x, 328), "按一下键，完成一整场语音面试", 24, (199, 210, 254))

    # 功能标签
    cy = 380
    chip(d, x, cy, 300, 64, "按键即面试", BLUE)
    chip(d, x + 320, cy, 300, 64, "多轮语音追问", CYAN)
    chip(d, x, cy + 78, 300, 64, "四维评分报告", ORANGE)
    chip(d, x + 320, cy + 78, 300, 64, "成长曲线", GREEN)

    # 迷你架构
    text(d, (x, 548), "端云协同架构", 20, MUTED)
    by, bh, bw = 578, 100, 240
    box(d, x, by, bw, bh, "端侧 R528", "录音 · 播放 · 按键", (96, 165, 250))
    arrow(d, x + bw + 6, by + bh / 2, x + bw + 30)
    box(d, x + bw + 38, by, bw, bh, "云端 ASR·LLM·TTS", "题库 · 评分 · 报告", (34, 211, 238))
    arrow(d, x + 2 * bw + 44, by + bh / 2, x + 2 * bw + 68)
    box(d, x + 2 * bw + 76, by, bw - 6, bh, "Web / 手机", "对话 · 历史 · 成长", (167, 139, 250))

    # 网页界面
    text(d, (x, 710), "作品界面", 20, MUTED)
    wx = x
    for path in (WEB1, WEB2, WEB3):
        if os.path.exists(path):
            base = card(base, (wx, 742), (250, 148), load_web(path), radius=12,
                        border=(70, 110, 170, 150), pad=5)
            d = ImageDraw.Draw(base, "RGBA")
        wx += 275

    footer(base)
    out = os.path.join(OUT_DIR, "视频封面_4x3_精修版.png")
    base.convert("RGB").save(out, quality=95)
    print("OK", out)


if __name__ == "__main__":
    main()
