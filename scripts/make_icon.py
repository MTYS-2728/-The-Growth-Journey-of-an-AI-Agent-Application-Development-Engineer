"""生成应用图标 build/icon.ico（开发期一次性脚本）。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def rounded_gradient(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    grad = Image.new("RGB", (size, size))
    px = grad.load()
    c1 = (91, 124, 255)
    c2 = (139, 108, 240)
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2)
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1),
                                           radius=int(size * 0.28), fill=255)
    img.paste(grad, (0, 0), mask)
    return img


def draw_mark(img: Image.Image) -> None:
    size = img.size[0]
    d = ImageDraw.Draw(img)
    s = size / 32.0
    w = max(2, int(2.1 * s))
    # 屋顶折线
    d.line([(10 * s, 21.5 * s), (16 * s, 9.6 * s), (22 * s, 21.5 * s)],
           fill=(255, 255, 255, 255), width=w, joint="curve")
    # 底座横线
    d.line([(10 * s, 21.5 * s), (22 * s, 21.5 * s)],
           fill=(255, 255, 255, 235), width=w)
    # 中心点
    r = 2.3 * s
    cx, cy = 16 * s, 17.6 * s
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 255))


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "build" / "icon.ico"
    out.parent.mkdir(parents=True, exist_ok=True)
    base = rounded_gradient(256)
    draw_mark(base)
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    base.save(out, format="ICO", sizes=sizes)
    base.save(out.with_suffix(".png"))
    print("icon →", out)


if __name__ == "__main__":
    main()
