"""Developer tool: regenerate assets/icon.png, icon-64.png and icon.ico.

Needs Pillow (dev only — the app itself has no dependencies):  pip install pillow
"""

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets")
os.makedirs(OUT, exist_ok=True)

C1, C2 = (99, 102, 241), (20, 184, 166)  # indigo -> teal


def render(size=1024):
    s = size
    # diagonal gradient
    grad = Image.new("RGB", (s, s))
    px = grad.load()
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2 * (s - 1))
            px[x, y] = tuple(int(C1[i] + (C2[i] - C1[i]) * t) for i in range(3))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.23), fill=255)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    w = max(2, int(s * 0.055))
    # monitor
    m = [int(s * 0.19), int(s * 0.22), int(s * 0.81), int(s * 0.66)]
    d.rounded_rectangle(m, radius=int(s * 0.06), outline=(255, 255, 255, 255), width=w)
    # stand
    d.line([int(s * 0.5), m[3], int(s * 0.5), int(s * 0.76)], fill=(255, 255, 255, 255), width=w)
    d.rounded_rectangle([int(s * 0.36), int(s * 0.75), int(s * 0.64), int(s * 0.75) + w], radius=w // 2,
                        fill=(255, 255, 255, 255))
    # prompt  >_
    cx, cy = int(s * 0.36), int(s * 0.44)
    a = int(s * 0.075)
    d.line([cx - a // 2, cy - a, cx + a // 2, cy, cx - a // 2, cy + a], fill=(255, 255, 255, 255), width=w,
           joint="curve")
    d.rounded_rectangle([int(s * 0.47), cy + a - w // 2, int(s * 0.64), cy + a + w // 2], radius=w // 2,
                        fill=(255, 255, 255, 255))
    # spark (the AI) — small 4-point star top right of the screen
    sx, sy, r = int(s * 0.70), int(s * 0.33), int(s * 0.07)
    star = [(sx, sy - r), (sx + r * 0.28, sy - r * 0.28), (sx + r, sy), (sx + r * 0.28, sy + r * 0.28),
            (sx, sy + r), (sx - r * 0.28, sy + r * 0.28), (sx - r, sy), (sx - r * 0.28, sy - r * 0.28)]
    d.polygon(star, fill=(255, 255, 255, 255))
    return img


def main():
    big = render(1024)
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "icon.png"))
    big.resize((64, 64), Image.LANCZOS).save(os.path.join(OUT, "icon-64.png"))
    big.save(os.path.join(OUT, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
                                                     (256, 256)])
    print("written to", OUT)


if __name__ == "__main__":
    main()
