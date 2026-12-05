"""Final A2 · Families across — tuned for legibility."""

import numpy as np
from gen import hx, bmat, ramp, save, PAPER
from gen3 import ridge_fields, by_x, THERM_L, THERM_M, THERM_D, SPEC_L, SPEC_M, SPEC_D, DIFF_L, DIFF_M, DIFF_D, NAVY
from gen import THERM, SPEC, DIFF

EMBER, NIGHT_T = hx("2a0f07"), hx("06201c")
RAMPS = [[PAPER, THERM_L, THERM_M, THERM], [PAPER, SPEC_L, SPEC_M, SPEC], [PAPER, DIFF_L, DIFF_M, DIFF]]
LINES = [THERM_D, SPEC_D, DIFF_D]


def zones(h, w, soft=0.9):
    xx = np.mgrid[0:h, 0:w][1]
    return np.clip(np.floor(xx / w * 3 + (bmat(h, w) - 0.5) * soft), 0, 2).astype(int)


def sky(h, w, stops, y_end, power):
    yy = np.mgrid[0:h, 0:w][0]
    return ramp(np.clip(yy / y_end, 0, 1) ** power, stops, h, w)


def hero():
    W, h = 480, 274
    img = np.empty((h, W, 3), np.uint8)
    img[:] = PAPER
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.765), 11)
    fam = by_x(img, layer, shade, edge, RAMPS, LINES)
    for k in range(3):
        img[g & (fam == k)] = LINES[k]
    # bottom seam: dither into the navy spec band that follows the hero
    yy = np.mgrid[0:h, 0:W][0]
    t = np.clip((yy - (h - 14)) / 14, 0, 1)
    m = t > bmat(h, W)
    img[m] = NAVY
    save(img, "a2f_hero.png", 3)
    return img


def footer():
    W, h = 480, 200
    z = zones(h, W)
    skies = [
        sky(h, W, [EMBER, EMBER, hx("4a170a"), THERM_D, THERM, THERM_M], int(h * 0.80), 2.4),
        sky(h, W, [NAVY, NAVY, hx("14286a"), SPEC_D, SPEC, SPEC_M], int(h * 0.80), 2.4),
        sky(h, W, [NIGHT_T, NIGHT_T, hx("0a332d"), DIFF_D, DIFF, DIFF_M], int(h * 0.80), 2.4),
    ]
    img = np.empty((h, W, 3), np.uint8)
    for k in range(3):
        img[z == k] = skies[k][z == k]
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.66), 23)
    fam = by_x(img, layer, shade, edge, RAMPS, LINES)
    for k in range(3):
        img[g & (fam == k)] = LINES[k]
    # top seam: paper dissolves into the night sky
    yy = np.mgrid[0:h, 0:W][0]
    t = 1 - np.clip(yy / 8, 0, 1)
    img[t > bmat(h, W)] = PAPER
    save(img, "a2f_footer.png", 3)
    return img


def lum(c):
    c = np.asarray(c, float) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


if __name__ == "__main__":
    hero()
    f = footer().astype(float)
    # worst-case contrast of paper text over the text block (y 54..250 css px → 18..84 base)
    region = f[20:84].reshape(-1, 3)
    L1 = lum(PAPER)
    L2 = lum(region)
    cr = (L1 + 0.05) / (L2 + 0.05)
    print("footer text-zone contrast min %.1f  p5 %.1f" % (cr.min(), np.percentile(cr, 5)))
