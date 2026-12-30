#!/usr/bin/env python3
"""生成应用图标 assets/icon.ico 与 assets/icon.png（需 pillow）。"""
from __future__ import annotations

import os
import sys


def main():
    from PIL import Image, ImageDraw

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(root, "assets")
    os.makedirs(assets, exist_ok=True)

    S = 512
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    # 圆角渐变底
    grad = Image.new("RGBA", (S, S))
    gd = grad.load()
    c1 = (47, 129, 247)     # #2f81f7
    c2 = (88, 66, 214)      # 蓝紫
    for y in range(S):
        t = y / (S - 1)
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        for x in range(S):
            gd[x, y] = (r, g, b, 255)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    # 白色下载箭头（向下）
    cx = S // 2
    d.rounded_rectangle((cx - 34, 96, cx + 34, 300), radius=14, fill=(255, 255, 255, 255))
    d.polygon([(cx - 118, 282), (cx + 118, 282), (cx, 412)], fill=(255, 255, 255, 255))
    # 底部托盘线
    d.rounded_rectangle((150, 432, 362, 458), radius=13, fill=(255, 255, 255, 235))

    png_path = os.path.join(assets, "icon.png")
    img.save(png_path)
    ico_path = os.path.join(assets, "icon.ico")
    img.save(ico_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print("icon generated:", ico_path, png_path)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("icon generation failed:", e, file=sys.stderr)
        sys.exit(0)  # 图标失败不阻断构建
