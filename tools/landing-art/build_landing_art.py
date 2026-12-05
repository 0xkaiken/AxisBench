"""Production art for landing/: transparent where the page shows through."""

import numpy as np
from PIL import Image
from gen import hx, bmat, PAPER, THERM, SPEC, DIFF
from gen3 import ridge_fields, by_x, THERM_M, THERM_D, SPEC_M, SPEC_D, DIFF_M, DIFF_D, NAVY
from gen4 import RAMPS, LINES, EMBER, NIGHT_T, zones, sky
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
OUT = os.path.join(ROOT, "landing", "art")
APP_OUT = os.path.join(ROOT, "dash_app", "assets")
os.makedirs(OUT, exist_ok=True)


def save_rgba(rgb, alpha, name, px=3, out=OUT):
    a = np.dstack([rgb, (alpha * 255).astype(np.uint8)])
    im = Image.fromarray(a, "RGBA")
    im = im.resize((rgb.shape[1] * px, rgb.shape[0] * px), Image.NEAREST)
    im.save(os.path.join(out, name), optimize=True)


def hero():
    W, h = 480, 274
    img = np.empty((h, W, 3), np.uint8)
    img[:] = PAPER
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.765), 11)
    fam = by_x(img, layer, shade, edge, RAMPS, LINES)
    for k in range(3):
        img[g & (fam == k)] = LINES[k]
    yy = np.mgrid[0:h, 0:W][0]
    t = np.clip((yy - (h - 14)) / 14, 0, 1)
    m = t > bmat(h, W)
    img[m] = NAVY
    alpha = np.ones((h, W))
    alpha[(layer < 0) & ~m] = 0
    top = max(0, int(np.argmax(alpha.any(axis=1))) - 2)
    save_rgba(img[top:], alpha[top:], "hero-range.png")
    print("hero rows", h - top)


def footer():
    W, h = 480, 260
    z = zones(h, W)
    ye = int(h * 0.86)
    skies = [
        sky(h, W, [NAVY, NAVY, NAVY, EMBER, THERM_D, THERM, THERM_M], ye, 2.0),
        sky(h, W, [NAVY, NAVY, NAVY, hx("14286a"), SPEC_D, SPEC, SPEC_M], ye, 2.0),
        sky(h, W, [NAVY, NAVY, NAVY, NIGHT_T, DIFF_D, DIFF, DIFF_M], ye, 2.0),
    ]
    img = np.empty((h, W, 3), np.uint8)
    for k in range(3):
        img[z == k] = skies[k][z == k]
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.74), 23)
    fam = by_x(img, layer, shade, edge, RAMPS, LINES)
    for k in range(3):
        img[g & (fam == k)] = LINES[k]
    save_rgba(img, np.ones((h, W)), "footer-range.png")


def seams():
    from gen3 import THERM_M as TM, SPEC_M as SM, DIFF_M as DM

    W, h = 480, 12
    yy, xx = np.mgrid[0:h, 0:W]
    bm = bmat(h, W)
    zone = np.clip(np.floor(xx / W * 3 + (bm - 0.5) * 0.9), 0, 2).astype(int)
    fams = np.stack([TM, SM, DM])
    for name, down in (("seam-down.png", True), ("seam-up.png", False)):
        t = (yy + 0.5) / h if down else 1 - (yy + 0.5) / h
        img = np.empty((h, W, 3), np.uint8)
        img[:] = PAPER
        alpha = np.zeros((h, W))
        nav = t > bm
        img[nav] = NAVY
        alpha[nav] = 1
        mid = np.exp(-(((t - 0.5) / 0.18) ** 2)) * 0.55
        m = (mid > np.roll(bm, 3, 1)) & (np.abs(t - bm) < 0.35)
        img[m] = fams[zone][m]
        alpha[m] = 1
        save_rgba(img, alpha, name)
        if not down:
            # The app's navy sidebar meets the page on its right edge: the same
            # seam turned on its side, navy on the left.
            save_rgba(img.transpose(1, 0, 2), alpha.T, "seam-side.png", out=APP_OUT)


def word():
    """Fill for the hero's "source." word: the hero range's left-to-right family order,
    solid thermal, spectral and diffraction with ordered-dither hand-offs between them.
    Saved at 1x and 8 rows (one Bayer period) so CSS can stretch it to the word's width
    and repeat it down; one variant per theme."""
    W, h = 84, 8
    xx = (np.mgrid[0:h, 0:W][1] + 0.5) / W
    v = np.interp(xx, [0, 0.1, 0.44, 0.56, 0.9, 1], [0, 0, 1, 1, 2, 2])
    idx = np.clip(np.floor(v + bmat(h, W)), 0, 2).astype(int)
    for name, cols in (
        ("word-range.png", ("c9401a", "1f4fd3", "17786b")),
        ("word-range-dark.png", ("ff7a4d", "7ea4ff", "4fc9b4")),
    ):
        img = np.stack([hx(c) for c in cols])[idx]
        Image.fromarray(img, "RGB").save(os.path.join(OUT, name), optimize=True)


hero()
footer()
seams()
word()
