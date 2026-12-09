"""Captures the README / site screenshots from the widget running on sample data.

    python tools/make_screenshots.py [language]     (default: en)

Writes docs/images/widget.png, history.png and plan.png. Uses Ledger.demo(), so no real usage is shown.
The windows must be visible on screen while it runs (about 5 seconds). Needs Pillow.
"""
import ctypes
import ctypes.wintypes
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["TALLY_LANG"] = sys.argv[1] if len(sys.argv) > 1 else "en"

import tally  # noqa: E402

OUT = ROOT / "docs" / "images"
SUFFIX = "" if os.environ["TALLY_LANG"] == "en" else f"-{os.environ['TALLY_LANG']}"


def window_box(window):
    """Visible bounds of a window, title bar included, without the invisible resize border."""
    rect = ctypes.wintypes.RECT()
    hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect))  # extended frame
    return rect.left, rect.top, rect.right, rect.bottom


def grab(window, name):
    window.update()
    ImageGrab.grab(window_box(window), all_screens=True).save(OUT / f"{name}{SUFFIX}.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tally.enable_dpi_awareness()
    root = tally.tk.Tk()
    widget = tally.Widget(root, tally.Ledger.demo(), demo=True)
    widget.set_status(tally.T("widget.updated", time="10:42"))
    root.geometry("+120+120")

    def shots():
        grab(root, "widget")
        widget.show_months()
        history = root.winfo_children()[-1]
        history.geometry("+120+120")
        root.after(700, lambda: (grab(history, "history"), history.destroy(), plan()))

    def plan():
        widget.edit_plan()
        dialog = root.winfo_children()[-1]
        dialog.geometry("+120+120")
        root.after(700, lambda: (grab(dialog, "plan"), root.destroy()))

    root.after(1200, shots)
    root.mainloop()
    if not SUFFIX:
        compose()
    print("screenshots written to", OUT)


# ---------------------------------------------------------------- composites

INK, INK_2, MINT, WHITE, MUTED = "#0b0d11", "#16202a", "#3ddc97", "#f2f4f7", "#8b93a1"
FONT_BOLD, FONT_TEXT = "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/segoeui.ttf"


def backdrop(width, height):
    """Ink background with a soft mint glow."""
    img = Image.new("RGB", (width, height), INK)
    glow = Image.new("L", (width, height), 0)
    ImageDraw.Draw(glow).ellipse((width * 0.45, -height * 0.4, width * 1.25, height * 0.9), fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(width // 10))
    img.paste(Image.new("RGB", (width, height), "#1d6e52"), mask=glow)
    return img.convert("RGBA")


def place(canvas, shot, xy, scale=1.0):
    """Paste a screenshot with a drop shadow."""
    if scale != 1.0:
        shot = shot.resize((int(shot.width * scale), int(shot.height * scale)), Image.LANCZOS)
    blur = 28
    shadow = Image.new("RGBA", (shot.width + blur * 4, shot.height + blur * 4), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((blur * 2, blur * 2 + 12, blur * 2 + shot.width, blur * 2 + shot.height + 12),
                                             radius=16, fill=(0, 0, 0, 170))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)), (xy[0] - blur * 2, xy[1] - blur * 2))
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width - 1, shot.height - 1), radius=int(10 * scale), fill=255)
    canvas.paste(shot.convert("RGBA"), xy, mask)


def compose():
    widget = Image.open(OUT / "widget.png")
    history = Image.open(OUT / "history.png")
    icon = Image.open(ROOT / "design" / "logo" / "exports" / "icon" / "icon-128.png")

    hero = backdrop(1600, 740)
    place(hero, history, (90, 300), scale=1.45)
    place(hero, widget, (1040, 70), scale=1.75)
    draw = ImageDraw.Draw(hero)
    hero.alpha_composite(icon.resize((96, 96), Image.LANCZOS), (90, 80))
    draw.text((210, 128), "Tally", font=ImageFont.truetype(FONT_BOLD, 84), fill=WHITE, anchor="lm")
    draw.text((92, 226), "What your Claude Code usage would cost on the API", font=ImageFont.truetype(FONT_TEXT, 36),
              fill=MUTED, anchor="lm")
    hero.convert("RGB").save(OUT / "hero.png", optimize=True)

    social = backdrop(1280, 640)
    place(social, widget, (800, 70), scale=1.5)
    draw = ImageDraw.Draw(social)
    social.alpha_composite(icon.resize((112, 112), Image.LANCZOS), (80, 150))
    draw.text((80, 330), "Tally", font=ImageFont.truetype(FONT_BOLD, 104), fill=WHITE, anchor="lm")
    for i, line in enumerate(("What your Claude Code usage", "would cost on the API.")):
        draw.text((82, 420 + i * 52), line, font=ImageFont.truetype(FONT_TEXT, 42), fill=MUTED, anchor="lm")
    draw.text((82, 560), "Free Windows widget · github.com/Yurcek/Tally", font=ImageFont.truetype(FONT_BOLD, 26),
              fill=MINT, anchor="lm")
    social.convert("RGB").save(OUT / "social-preview.png", optimize=True)


if __name__ == "__main__":
    main()
