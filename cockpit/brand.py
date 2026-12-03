"""The app icon: the mobiCockpit wordmark colours ("m" white, "C" ice blue) on the splash's void background.

One drawing feeds the window icon, the tray icon and the exe's file icon (tools/build.ps1 calls write_ico).
"""
import pathlib

from PIL import Image, ImageDraw, ImageFont

BG, EDGE, WHITE, BLUE = "#04080d", "#6ec8ff", "#e4e9f5", "#6ec8ff"
FONT = pathlib.Path(__file__).with_name("assets") / "fonts" / "Orbitron-Bold.ttf"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def icon_image(size=256):
    """The icon as an RGBA square of `size` pixels, drawn large and scaled down for clean edges."""
    big = 512
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 8, big - 9, big - 9), radius=96, fill=BG, outline=EDGE, width=14)
    try:
        font = ImageFont.truetype(str(FONT), 250)
    except OSError:
        font = ImageFont.load_default()
    m, c = "m", "C"
    mw, cw = d.textlength(m, font=font), d.textlength(c, font=font)
    x = (big - (mw + cw)) / 2
    d.text((x, big / 2 + 6), m, font=font, fill=WHITE, anchor="lm")
    d.text((x + mw, big / 2 + 6), c, font=font, fill=BLUE, anchor="lm")
    return im.resize((size, size), Image.LANCZOS) if size != big else im


def write_ico(path):
    """Write a multi-size .ico (window title bar, taskbar, Explorer)."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    icon_image(256).save(path, format="ICO", sizes=[(s, s) for s in SIZES])
    return path
