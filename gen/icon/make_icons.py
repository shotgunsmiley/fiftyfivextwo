"""Build the Android launcher icons and the Godot project icon from icon_source.png.

Run from the repo root:  python3 gen/icon/make_icons.py

Adaptive icons (Android 8+) are 108dp layers, of which launchers show only the
middle 72dp, masked to a circle, squircle or rounded square. The whole scene is
painted into the background layer, shrunk so the "55X2 OS" lettering stays inside
even the smallest (circle) mask, with the spare bleed filled by mirroring the
picture's own edges. The foreground layer is left empty, so nothing is drawn twice.
The monochrome layer (Android 13+ themed icons) is a silhouette of the crystal and
the lettering, cut from the artwork by colour.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(__file__).with_name("icon_source.png")
OUT = ROOT / "app" / "icons" / "launcher"

LAYER = 432          # Godot's adaptive layer size (108dp at xxxhdpi)
ART = 332            # size of the full picture inside the layer
PAD = (LAYER - ART) // 2
MONO_BOX = 196       # themed-icon silhouette size


def reflect_pad(im: Image.Image, pad: int) -> Image.Image:
    w, h = im.size
    out = Image.new("RGB", (w + 2 * pad, h + 2 * pad))
    out.paste(im, (pad, pad))
    flip_h = im.transpose(Image.FLIP_LEFT_RIGHT)
    flip_v = im.transpose(Image.FLIP_TOP_BOTTOM)
    flip_hv = flip_h.transpose(Image.FLIP_TOP_BOTTOM)
    out.paste(flip_h.crop((w - pad, 0, w, h)), (0, pad))
    out.paste(flip_h.crop((0, 0, pad, h)), (w + pad, pad))
    out.paste(flip_v.crop((0, h - pad, w, h)), (pad, 0))
    out.paste(flip_v.crop((0, 0, w, pad)), (pad, h + pad))
    out.paste(flip_hv.crop((w - pad, h - pad, w, h)), (0, 0))
    out.paste(flip_hv.crop((0, h - pad, pad, h)), (w + pad, 0))
    out.paste(flip_hv.crop((w - pad, 0, w, pad)), (0, h + pad))
    out.paste(flip_hv.crop((0, 0, pad, pad)), (w + pad, h + pad))
    # soften only the mirrored bleed so the seam never reads as a reflection
    blurred = out.filter(ImageFilter.GaussianBlur(6))
    mask = Image.new("L", out.size, 255)
    ImageDraw.Draw(mask).rectangle((pad, pad, pad + w - 1, pad + h - 1), fill=0)
    return Image.composite(blurred, out, mask)


def rounded(im: Image.Image, radius_frac: float) -> Image.Image:
    s = im.size[0]
    big = 4 * s
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, big - 1, big - 1), int(big * radius_frac), fill=255)
    out = im.convert("RGBA")
    out.putalpha(m.resize((s, s), Image.LANCZOS))
    return out


def monochrome(src: Image.Image) -> Image.Image:
    """White crystal + lettering on transparent, laid out like the background art."""
    w, h = src.size
    r, g, b = [c.load() for c in src.split()]
    m = Image.new("L", src.size, 0)
    px = m.load()
    for y in range(h):
        for x in range(w):
            R, G, B = r[x, y], g[x, y], b[x, y]
            gold = 0.17 * w < x < 0.83 * w and 0.375 * h < y < 0.74 * h and R > 120 and G > 80 and R > B + 45
            crystal = 0.32 * w < x < 0.68 * w and y < 0.385 * h and G > 140 and G > R + 45 and G > B + 15
            if gold or crystal:
                px[x, y] = 255
    # close the speckle holes left by the stone texture, then clean stray dots
    m = m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    m = m.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    # themed icons want the glyph inside the central 48dp (192 px of 432)
    m = m.crop(m.getbbox())
    k = MONO_BOX / max(m.size)
    m = m.resize((round(m.size[0] * k), round(m.size[1] * k)), Image.LANCZOS)
    out = Image.new("RGBA", (LAYER, LAYER), (255, 255, 255, 0))
    alpha = Image.new("L", (LAYER, LAYER), 0)
    alpha.paste(m, ((LAYER - m.size[0]) // 2, (LAYER - m.size[1]) // 2))
    out.putalpha(alpha)
    return out


def main() -> None:
    src = Image.open(SRC).convert("RGB")
    OUT.mkdir(parents=True, exist_ok=True)

    art = src.resize((ART, ART), Image.LANCZOS)
    reflect_pad(art, PAD).convert("RGBA").save(OUT / "adaptive_bg_432.png", optimize=True)
    Image.new("RGBA", (LAYER, LAYER), (0, 0, 0, 0)).save(OUT / "adaptive_fg_432.png", optimize=True)
    monochrome(src).save(OUT / "adaptive_mono_432.png", optimize=True)

    # legacy (pre-Android 8) launcher icon and the Godot project icon
    rounded(src.resize((192, 192), Image.LANCZOS), 0.18).save(OUT / "main_192.png", optimize=True)
    rounded(src.resize((512, 512), Image.LANCZOS), 0.18).save(ROOT / "app" / "icon.png", optimize=True)


if __name__ == "__main__":
    main()
