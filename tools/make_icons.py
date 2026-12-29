#!/usr/bin/env python3
"""가족 시간표 앱 아이콘 생성기 (웹 PWA용 icon-192/512 + 안드로이드 런처 아이콘 세트).

외부 이미지 없이 PIL 로 직접 그린다.
  - 배경: 인디고 그라데이션 둥근 사각형
  - 글리프: 흰색 시간표 보드 + 알록달록한 과목 블록
"""
from PIL import Image, ImageDraw
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ANDROID_RES = os.path.join(ROOT, "android", "app", "src", "main", "res")

S = 1024  # 작업 해상도 (마지막에 축소해서 안티앨리어싱)


def rounded_mask(size, radius, mode="L"):
    m = Image.new(mode, (S, S), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=radius, fill=255)
    return m


def circle_mask():
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    d.ellipse([0, 0, S - 1, S - 1], fill=255)
    return m


def draw_vertical_gradient(size, top, bottom):
    grad = Image.new("RGBA", (size, size))
    px = grad.load()
    for y in range(size):
        t = y / (size - 1) if size > 1 else 0
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        for x in range(size):
            px[x, y] = (r, g, b, 255)
    return grad


def draw_glyph(d, scale=1.0, cx=S // 2, cy=S // 2):
    """시간표 보드 글리프를 (cx, cy) 중심으로 그린다. 좌표계는 1024 기준."""
    def P(x, y):
        return (cx + (x - S / 2) * scale, cy + (y - S / 2) * scale)

    def RR(x0, y0, x1, y1, r, fill):
        a = P(x0, y0)
        b = P(x1, y1)
        d.rounded_rectangle([a[0], a[1], b[0], b[1]], radius=r * scale, fill=fill)

    # 바인더 고리 (보드 뒤에 살짝 보이게)
    RR(318, 196, 372, 306, 27, (199, 210, 254, 255))
    RR(652, 196, 706, 306, 27, (199, 210, 254, 255))

    # 흰색 보드
    RR(206, 246, 818, 812, 70, (255, 255, 255, 255))

    # 격자 (4열 x 3행)
    gx0, gy0, gx1, gy1 = 250, 300, 774, 766
    gap = 16
    cols, rows = 4, 3
    cw = (gx1 - gx0 - gap * (cols - 1)) / cols
    rh = (gy1 - gy0 - gap * (rows - 1)) / rows

    def cell(c, r):
        x0 = gx0 + c * (cw + gap)
        y0 = gy0 + r * (rh + gap)
        return x0, y0, x0 + cw, y0 + rh

    for c in range(cols):
        for r in range(rows):
            RR(*cell(c, r), 20, (238, 242, 255, 255))

    # 과목 블록 (열, 시작행, 끝행, 색)
    blocks = [
        (0, 0, 1, (244, 114, 182, 255)),   # 분홍
        (1, 0, 0, (96, 165, 250, 255)),    # 파랑
        (1, 1, 2, (251, 191, 36, 255)),    # 노랑
        (2, 0, 2, (52, 211, 153, 255)),    # 초록
        (3, 0, 0, (167, 139, 250, 255)),   # 보라
        (3, 1, 1, (45, 212, 191, 255)),    # 청록
    ]
    for c, r0, r1, color in blocks:
        x0 = gx0 + c * (cw + gap)
        y0 = gy0 + r0 * (rh + gap)
        y1 = gy0 + r1 * (rh + gap) + rh
        RR(x0, y0, x0 + cw, y1, 20, color)


def render_main():
    """배경 그라데이션 + 글리프, 정사각형 마스터."""
    bg = draw_vertical_gradient(S, (99, 102, 241), (67, 56, 202))
    d = ImageDraw.Draw(bg)
    draw_glyph(d, 1.0)
    return bg


def render_glyph_only():
    """배경 없는 글리프 (적응형 아이콘 전경용)."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_glyph(d, 1.0)
    return img


def save_resized(img, size, path, mask=None):
    out = img.resize((size, size), Image.LANCZOS)
    if mask is not None:
        m = mask.resize((size, size), Image.LANCZOS)
        out.putalpha(m)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.save(path)
    print("saved", path, size)


def main():
    master = render_main()

    # 웹 PWA 아이콘 (둥근 모서리는 PNG 자체에 포함 — iOS/안드로이드가 알아서 마스킹)
    save_resized(master, 512, os.path.join(ROOT, "icon-512.png"), rounded_mask(S, 180))
    save_resized(master, 192, os.path.join(ROOT, "icon-192.png"), rounded_mask(S, 180))

    # 안드로이드 레거시 런처 아이콘
    densities = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for name, size in densities.items():
        d = os.path.join(ANDROID_RES, "mipmap-" + name)
        save_resized(master, size, os.path.join(d, "ic_launcher.png"), rounded_mask(S, 180))
        save_resized(master, size, os.path.join(d, "ic_launcher_round.png"), circle_mask())

    # 적응형 아이콘 전경 (432x432, 투명 배경, 안전 영역 안에 글리프)
    fg = render_glyph_only()
    bbox = fg.getbbox()
    glyph = fg.crop(bbox)  # 약 208..816 영역
    canvas = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
    target = int(432 * 0.62)
    scale = target / max(glyph.size)
    gw, gh = int(glyph.width * scale), int(glyph.height * scale)
    glyph = glyph.resize((gw, gh), Image.LANCZOS)
    canvas.alpha_composite(glyph, ((432 - gw) // 2, (432 - gh) // 2))
    path = os.path.join(ANDROID_RES, "drawable", "ic_launcher_foreground.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    canvas.save(path)
    print("saved", path, 432)


if __name__ == "__main__":
    main()
