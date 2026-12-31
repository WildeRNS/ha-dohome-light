"""Generate the DoHome Light brand images.

Writes icon, icon@2x, logo, logo@2x and their dark variants into
custom_components/dohome_light/brand/.
"""
from __future__ import annotations

import os

from PIL import Image, ImageChops, ImageDraw, ImageFont

OUT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "custom_components",
    "dohome_light",
    "brand",
)
S = 2048  # supersampled canvas

LIGHT = {
    "glass": (11, 140, 233, 255),
    "base": (55, 71, 79, 255),
    "text": (38, 50, 56, 255),
}
DARK = {
    "glass": (79, 195, 247, 255),
    "base": (176, 190, 197, 255),
    "text": (236, 239, 241, 255),
}


def draw_bulb(size: int, colour: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    """Draw the bulb glyph on a transparent square canvas."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = size // 2
    # glass dome
    r = int(size * 0.315)
    top = int(size * 0.10)
    draw.ellipse(
        (cx - r, top, cx + r, top + 2 * r),
        fill=colour["glass"],
    )
    # neck + base
    neck_w = int(size * 0.155)
    neck_top = top + int(r * 1.72)
    neck_bottom = neck_top + int(size * 0.055)
    draw.rectangle(
        (cx - neck_w, neck_top, cx + neck_w, neck_bottom), fill=colour["base"]
    )
    base_w = int(size * 0.135)
    base_top = neck_bottom - int(size * 0.005)
    base_bottom = base_top + int(size * 0.165)
    draw.rounded_rectangle(
        (cx - base_w, base_top, cx + base_w, base_bottom),
        radius=int(size * 0.022),
        fill=colour["base"],
    )

    # transparent cut-outs: filament, base grooves
    cut = Image.new("L", (size, size), 0)
    cdraw = ImageDraw.Draw(cut)

    filament = [
        (cx - int(size * 0.115), top + int(r * 1.05)),
        (cx - int(size * 0.055), top + int(r * 1.62)),
        (cx, top + int(r * 1.08)),
        (cx + int(size * 0.055), top + int(r * 1.62)),
        (cx + int(size * 0.115), top + int(r * 1.05)),
    ]
    cdraw.line(filament, fill=255, width=int(size * 0.026), joint="curve")
    for y in (base_top + int(size * 0.052), base_top + int(size * 0.104)):
        cdraw.line(
            [(cx - base_w, y), (cx + base_w, y)], fill=255, width=int(size * 0.016)
        )

    alpha = ImageChops.subtract(img.getchannel("A"), cut)
    img.putalpha(alpha)
    return img


def trimmed(img: Image.Image) -> Image.Image:
    """Crop transparent borders."""
    bbox = img.getchannel("A").getbbox()
    return img.crop(bbox) if bbox else img


def save_icon(colour: dict, name: str) -> None:
    icon = trimmed(draw_bulb(S, colour))
    for suffix, canvas in (("", 256), ("@2x", 512)):
        inner = int(canvas * 0.94)
        ratio = inner / max(icon.size)
        resized = icon.resize(
            (max(1, round(icon.width * ratio)), max(1, round(icon.height * ratio))),
            Image.LANCZOS,
        )
        out = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
        out.paste(
            resized,
            ((canvas - resized.width) // 2, (canvas - resized.height) // 2),
            resized,
        )
        out.save(os.path.join(OUT, f"{name}{suffix}.png"))


def save_logo(colour: dict, name: str) -> None:
    width, height = 1024, 512
    logo = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    icon = trimmed(draw_bulb(S, colour))
    target_h = int(height * 0.80)
    ratio = target_h / icon.height
    icon = icon.resize((round(icon.width * ratio), target_h), Image.LANCZOS)
    logo.paste(icon, (int(width * 0.03), (height - icon.height) // 2), icon)

    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    draw = ImageDraw.Draw(logo)
    text = "DoHome"
    left = icon.width + int(width * 0.07)
    max_text = width - left - int(width * 0.05)
    size = 1
    while size < 400:
        font = ImageFont.truetype(font_path, size + 1)
        if draw.textlength(text, font=font) > max_text:
            break
        size += 1
    font = ImageFont.truetype(font_path, size)
    ascent, descent = font.getmetrics()
    draw.text(
        (left, (height - (ascent + descent)) // 2),
        text,
        font=font,
        fill=colour["text"],
    )

    for suffix, factor in (("", 2), ("@2x", 1)):
        logo.resize((width // factor, height // factor), Image.LANCZOS).save(
            os.path.join(OUT, f"{name}{suffix}.png")
        )


os.makedirs(OUT, exist_ok=True)
save_icon(LIGHT, "icon")
save_icon(DARK, "dark_icon")
save_logo(LIGHT, "logo")
save_logo(DARK, "dark_logo")

for file in sorted(os.listdir(OUT)):
    path = os.path.join(OUT, file)
    with Image.open(path) as im:
        bbox = im.getchannel("A").getbbox()
        size = f"{im.size[0]}x{im.size[1]}"
        print(f"{file:20} {size:9} {im.mode} bbox={bbox} {os.path.getsize(path)}b")
