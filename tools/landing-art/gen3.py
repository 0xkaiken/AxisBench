"""Round 3: Spectral Range, multi-colour variants (A1-A3)."""

import numpy as np
from gen import hx, bmat, ramp, save, peaks_curve, PAPER, THERM, SPEC, DIFF, SPEC_D

PAPER3 = hx("e2ddd0")
SPEC_L, SPEC_M = hx("c9d3ee"), hx("6f8fe6")
THERM_L, THERM_M, THERM_D = hx("f0c4ae"), hx("e07a55"), hx("8a2a10")
DIFF_L, DIFF_M, DIFF_D = hx("bfdcd5"), hx("5fae9f"), hx("0f5249")
OCHRE_L = hx("efd9a6")
NAVY = hx("10204f")
VIOLET = hx("4a3a9c")


def ridge_fields(h, w, base_top, seed, L=9, grass=True):
    """Returns layer id (-1 sky), shade 0..1, edge mask, grass mask."""
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    xs = np.linspace(0, 1, w)
    layer = np.full((h, w), -1)
    shade = np.zeros((h, w))
    edge = np.zeros((h, w), bool)
    for k in range(L):
        f = k / (L - 1)
        base = base_top + (h - base_top) * (0.12 + 0.88 * f**1.3)
        amp = (h - base_top) * (0.55 - 0.25 * f) * r.uniform(0.7, 1.1)
        curve = base - peaks_curve(xs, r.integers(3, 8), r, amp, 0.008 + 0.01 * f, 0.05 + 0.04 * f)
        top = curve[None, :]
        inside = yy >= top
        depth = np.clip((yy - top) / (amp * 0.9 + 1), 0, 1)
        hatch = np.sin(yy * np.pi / (2.0 + 1.2 * (1 - f))) * 0.5 + 0.5
        s = np.clip(0.18 + 0.55 * depth + 0.14 * (1 - f), 0, 1) * (0.65 + 0.35 * hatch)
        layer[inside] = k
        shade[inside] = s[inside]
        e = (yy >= top) & (yy <= top + 1 + (f > 0.5))
        edge[inside] = False
        edge[e] = True
    gmask = np.zeros((h, w), bool)
    if grass:
        for _ in range(int(w * 0.22)):
            x0 = r.integers(0, w)
            y0 = r.integers(int(h * 0.86), h)
            for b in range(r.integers(3, 7)):
                ang = r.uniform(-0.9, 0.9)
                ln = r.integers(3, 9)
                for t in range(ln):
                    x = int(x0 + np.sin(ang) * t)
                    y = int(y0 - np.cos(ang) * t)
                    if 0 <= x < w and 0 <= y < h:
                        gmask[y, x] = True
    return layer, shade, edge, gmask, L


def by_layer(img, layer, shade, edge, L, fam_of, ramps, lines):
    h, w = layer.shape
    for fam in range(len(ramps)):
        col = ramp(shade, ramps[fam], h, w)
        m = (layer >= 0) & (np.vectorize(lambda k: fam_of(k))(np.maximum(layer, 0)) == fam)
        img[m] = col[m]
        img[m & edge] = lines[fam]


def by_x(img, layer, shade, edge, ramps, lines, softness=0.18):
    """Family chosen by x position, dithered boundaries: thermal | spectral | diffraction."""
    h, w = layer.shape
    xx = np.mgrid[0:h, 0:w][1]
    n = len(ramps)
    fam = np.clip(np.floor(xx / w * n + (bmat(h, w) - 0.5) * softness * n * 2), 0, n - 1).astype(int)
    for k in range(n):
        col = ramp(shade, ramps[k], h, w)
        m = (layer >= 0) & (fam == k)
        img[m] = col[m]
        img[m & edge] = lines[k]
    return fam


def sky_gradient(h, w, stops, y_end):
    yy = np.mgrid[0:h, 0:w][0]
    t = np.clip(yy / y_end, 0, 1) ** 1.4
    return ramp(t, stops, h, w)


# ---------------------------------------------------------------- A1 · three families by depth
def a1():
    W = 480

    def fam_of(k):  # back spectral, mid diffraction, front thermal
        return 0 if k < 3 else (1 if k < 6 else 2)

    ramps = [[PAPER, SPEC_L, SPEC_M, SPEC], [PAPER, DIFF_L, DIFF_M, DIFF], [PAPER, THERM_L, THERM_M, THERM]]
    lines = [SPEC_D, DIFF_D, THERM_D]
    h = 274
    img = np.empty((h, W, 3), np.uint8)
    img[:] = PAPER
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.72), 11)
    by_layer(img, layer, shade, edge, L, fam_of, ramps, lines)
    img[g] = THERM_D
    save(img, "a1_hero.png", 3)
    h = 200
    sky = sky_gradient(h, W, [SPEC_D, SPEC_D, VIOLET, THERM_M, OCHRE_L], int(h * 0.70))
    img = sky.copy()
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.62), 23)
    ramps_n = [[PAPER, SPEC_L, SPEC_M, SPEC], [PAPER, DIFF_L, DIFF_M, DIFF], [PAPER, THERM_L, THERM_M, THERM]]
    by_layer(img, layer, shade, edge, L, fam_of, ramps_n, lines)
    img[g] = THERM_D
    save(img, "a1_footer.png", 3)


# ---------------------------------------------------------------- A2 · spectrum across the range (DSC→FTIR→XRD, left→right)
def a2():
    W = 480
    ramps = [[PAPER, THERM_L, THERM_M, THERM], [PAPER, SPEC_L, SPEC_M, SPEC], [PAPER, DIFF_L, DIFF_M, DIFF]]
    lines = [THERM_D, SPEC_D, DIFF_D]
    h = 274
    img = np.empty((h, W, 3), np.uint8)
    img[:] = PAPER
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.72), 11)
    fam = by_x(img, layer, shade, edge, ramps, lines)
    for k in range(3):
        img[g & (fam == k)] = lines[k]
    save(img, "a2_hero.png", 3)
    h = 200
    # sky also shifts hue left→right: ember | deep blue | teal-night
    xx = np.mgrid[0:h, 0:W][1]
    skies = [
        sky_gradient(h, W, [hx("3a1408"), THERM_D, THERM], int(h * 0.75)),
        sky_gradient(h, W, [NAVY, SPEC_D, SPEC], int(h * 0.75)),
        sky_gradient(h, W, [hx("082622"), DIFF_D, DIFF], int(h * 0.75)),
    ]
    sf = np.clip(np.floor(xx / W * 3 + (bmat(h, W) - 0.5) * 0.9), 0, 2).astype(int)
    img = np.empty((h, W, 3), np.uint8)
    for k in range(3):
        img[sf == k] = skies[k][sf == k]
    layer, shade, edge, g, L = ridge_fields(h, W, int(h * 0.62), 23)
    fam = by_x(img, layer, shade, edge, ramps, lines)
    for k in range(3):
        img[g & (fam == k)] = lines[k]
    save(img, "a2_footer.png", 3)


# ---------------------------------------------------------------- A3 · riso three-ink overprint
def a3_render(h, w, base_top, seed, ground):
    layer, shade, edge, g, L = ridge_fields(h, w, base_top, seed)
    bm = bmat(h, w)
    inks = [(SPEC, (0, 0)), (DIFF, (1, -1)), (THERM, (-1, 1))]
    out = np.ones((h, w, 3)) * (ground / 255.0)
    yy = np.mgrid[0:h, 0:w][0]
    for i, (ink, (dx, dy)) in enumerate(inks):
        # each ink prints a band of layers, overlapping its neighbours so colours mix
        lo, hi = [(0, 4), (3, 7), (6, 9)][i]
        sel = (layer >= lo) & (layer < hi)
        cov = sel & (shade * 0.95 > bm)
        cov |= sel & edge
        if i == 2:
            cov |= g
        # sky haze for the blue ink: a dithered glow above the range
        if i == 0:
            haze = np.clip(1 - np.abs(yy - base_top * 0.98) / (h * 0.12), 0, 1) ** 2 * 0.3
            cov |= (layer < 0) & (haze > bm)
        cov = np.roll(np.roll(cov, dy, 0), dx, 1)
        if dy > 0:
            cov[:dy] = False
        if dy < 0:
            cov[dy:] = cov[dy - 1 : -1][:(-dy)] if False else cov[dy:]
        if dx > 0:
            cov[:, :dx] = False
        if dx < 0:
            cov[:, dx:] = False
        m = cov[..., None]
        out = np.where(m, out * (ink / 255.0) * 0.92 + out * 0.08 * (ink / 255.0), out)
        out = np.where(m, np.maximum(out, (ink / 255.0) * 0.35), out)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def a3():
    W = 480
    save(a3_render(274, W, int(274 * 0.72), 11, PAPER), "a3_hero.png", 3)
    save(a3_render(200, W, int(200 * 0.55), 23, PAPER), "a3_footer.png", 3)


if __name__ == "__main__":
    a1()
    a2()
    a3()
    print("ok")
