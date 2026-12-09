"""Builds every Tally logo file from exact geometry.  Run:  python design/logo/build.py

Symbol (256 grid): four tally marks struck through by a fifth, the way you count by hand.
The marks are mint, the strike is white, on an ink rounded square.  The small variant (for
16-24 px) keeps three marks and thicker strokes so it stays readable in the tray and taskbar.

Writes SVGs next to this file, PNG/ICO exports to design/logo/exports and the app assets to
src/assets.  Needs Pillow.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
EXPORTS = HERE / "exports"
ASSETS = HERE.parents[1] / "src" / "assets"

INK = "#111318"
MINT = "#3DDC97"
WHITE = "#F2F4F7"
GRID = 256
SUPERSAMPLE = 4
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
SMALL_MAX = 24  # sizes up to this use the simplified symbol
WORDMARK_FONT = "C:/Windows/Fonts/segoeuib.ttf"

FULL = {"radius": 60, "marks": (74, 106, 138, 170), "mark_w": 18, "mark_top": 62, "mark_bottom": 194,
        "strike": ((50, 170), (206, 86)), "strike_w": 18}
SMALL = {"radius": 56, "marks": (80, 128, 176), "mark_w": 30, "mark_top": 56, "mark_bottom": 200,
         "strike": ((46, 172), (210, 84)), "strike_w": 28}


# ------------------------------------------------------------------ SVG

def svg_symbol(g, background=True):
    parts = []
    if background:
        parts.append(f'<rect width="{GRID}" height="{GRID}" rx="{g["radius"]}" fill="{INK}"/>')
    for x in g["marks"]:
        parts.append(f'<line x1="{x}" y1="{g["mark_top"]}" x2="{x}" y2="{g["mark_bottom"]}" '
                     f'stroke="{MINT}" stroke-width="{g["mark_w"]}" stroke-linecap="round"/>')
    (x1, y1), (x2, y2) = g["strike"]
    parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{WHITE}" '
                 f'stroke-width="{g["strike_w"]}" stroke-linecap="round"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {GRID} {GRID}">'
            + "".join(parts) + "</svg>\n")


def svg_lockup():
    symbol = svg_symbol(FULL).replace('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">', "")
    symbol = symbol.replace("</svg>\n", "")
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 256">'
            f"<g>{symbol}</g>"
            f'<text x="300" y="182" font-family="Segoe UI, Inter, Arial, sans-serif" font-weight="700" '
            f'font-size="168" letter-spacing="-4" fill="{WHITE}">Tally</text></svg>\n')


# ------------------------------------------------------------------ raster

def draw_symbol(size, g, background=True):
    big = size * SUPERSAMPLE
    k = big / GRID
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if background:
        d.rounded_rectangle((0, 0, big - 1, big - 1), radius=g["radius"] * k, fill=INK)

    def stroke(p1, p2, width, color):
        w = width * k
        d.line((p1[0] * k, p1[1] * k, p2[0] * k, p2[1] * k), fill=color, width=round(w))
        for x, y in (p1, p2):  # round caps
            d.ellipse((x * k - w / 2, y * k - w / 2, x * k + w / 2, y * k + w / 2), fill=color)

    for x in g["marks"]:
        stroke((x, g["mark_top"]), (x, g["mark_bottom"]), g["mark_w"], MINT)
    stroke(*g["strike"], g["strike_w"], WHITE)
    return img.resize((size, size), Image.LANCZOS)


def icon(size):
    return draw_symbol(size, SMALL if size <= SMALL_MAX else FULL)


def lockup_png(width):
    height = width * 256 // 760
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    img.alpha_composite(draw_symbol(height, FULL))
    font = ImageFont.truetype(WORDMARK_FONT, int(height * 0.66))
    ImageDraw.Draw(img).text((int(height * 1.17), height // 2), "Tally", font=font, fill=WHITE, anchor="lm")
    return img


def main():
    EXPORTS.mkdir(exist_ok=True)
    (EXPORTS / "icon").mkdir(exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (HERE / "icon.svg").write_text(svg_symbol(FULL), encoding="utf-8")
    (HERE / "icon-small.svg").write_text(svg_symbol(SMALL), encoding="utf-8")
    (HERE / "symbol.svg").write_text(svg_symbol(FULL, background=False), encoding="utf-8")
    (HERE / "lockup.svg").write_text(svg_lockup(), encoding="utf-8")

    icons = {size: icon(size) for size in ICON_SIZES}
    for size, img in icons.items():
        img.save(EXPORTS / "icon" / f"icon-{size}.png")
    icons[256].save(EXPORTS / "Tally.ico", sizes=[(s, s) for s in ICON_SIZES if s in (16, 20, 24, 32, 40, 48, 64, 256)],
                    append_images=[icons[s] for s in (16, 20, 24, 32, 40, 48, 64)])
    draw_symbol(1024, FULL).save(EXPORTS / "icon-1024.png")
    lockup_png(1800).save(EXPORTS / "lockup-1800.png")

    for size in (20, 32, 64):
        icons[size].save(ASSETS / f"tally-{size}.png")
    (ASSETS / "Tally.ico").write_bytes((EXPORTS / "Tally.ico").read_bytes())
    print("logo files written")


if __name__ == "__main__":
    main()
