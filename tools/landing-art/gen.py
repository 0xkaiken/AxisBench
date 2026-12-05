import numpy as np
from PIL import Image
import os

OUT = os.path.join(os.path.dirname(__file__), "img")
rng = np.random.default_rng(7)


def hx(h):
    h = h.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], np.uint8)


PAPER, PAPER3, SHEET = hx("f4f1ea"), hx("e2ddd0"), hx("fbfaf6")
INK, INK2 = hx("12161c"), hx("2a3550")
THERM, SPEC, DIFF, OCHRE = hx("c9401a"), hx("1f4fd3"), hx("17786b"), hx("d9a441")
SPEC_D = hx("173a9c")
PEACH = hx("eab79a")


def bayer(n):
    m = np.array([[0]])
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return (m + 0.5) / (n * n)


B8 = bayer(8)


def bmat(h, w):
    return np.tile(B8, (h // 8 + 1, w // 8 + 1))[:h, :w]


def ramp(t, cols, h, w):
    """t in [0,1] -> ordered dither across colour ramp."""
    n = len(cols) - 1
    v = np.clip(t, 0, 1) * n
    idx = np.clip(np.floor(v + bmat(h, w)), 0, n).astype(int)
    pal = np.stack(cols)
    return pal[idx]


def save(arr, name, px):
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    im = im.resize((arr.shape[1] * px, arr.shape[0] * px), Image.NEAREST)
    im.save(os.path.join(OUT, name), optimize=True)


def peaks_curve(xs, n, rng, amp=1.0, wmin=0.01, wmax=0.06):
    y = np.zeros_like(xs)
    for _ in range(n):
        c = rng.uniform(-0.05, 1.05)
        w = rng.uniform(wmin, wmax)
        a = rng.uniform(0.2, 1.0)
        y += a * np.exp(-0.5 * ((xs - c) / w) ** 2)
    y += 0.15 * np.exp(-0.5 * ((xs - rng.uniform(0, 1)) / 0.3) ** 2)
    return amp * y / (y.max() + 1e-9)


def smooth_noise(h, w, scale, rng, octaves=3):
    out = np.zeros((h, w))
    for o in range(octaves):
        s = max(2, int(scale / (2**o)))
        gh, gw = h // s + 3, w // s + 3
        g = rng.random((gh, gw))
        img = Image.fromarray((g * 255).astype(np.uint8)).resize((gw * s, gh * s), Image.BICUBIC)
        out += np.asarray(img, float)[:h, :w] / 255 / (2**o)
    out -= out.min()
    out /= out.max()
    return out


# ---------------------------------------------------------------- A: ridgeline range
def ridges(h, w, sky, layers_cols, line_col, base_top, seed, sun=None):
    r = np.random.default_rng(seed)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = sky
    yy, xx = np.mgrid[0:h, 0:w]
    xs = np.linspace(0, 1, w)
    L = 9
    for k in range(L):
        f = k / (L - 1)  # 0 back, 1 front
        base = base_top + (h - base_top) * (0.12 + 0.88 * f**1.3)
        amp = (h - base_top) * (0.55 - 0.25 * f) * r.uniform(0.7, 1.1)
        curve = base - peaks_curve(xs, r.integers(3, 8), r, amp, 0.008 + 0.01 * f, 0.05 + 0.04 * f)
        top = curve[None, :]
        inside = yy >= top
        depth = np.clip((yy - top) / (amp * 0.9 + 1), 0, 1)
        # engraved hatching: horizontal lines whose density grows with depth + distance
        hatch = np.sin(yy * np.pi / (2.0 + 1.2 * (1 - f))) * 0.5 + 0.5
        shade = np.clip(0.18 + 0.55 * depth + 0.35 * (1 - f) * 0.4, 0, 1) * (0.65 + 0.35 * hatch)
        col = ramp(shade, layers_cols, h, w)
        img[inside] = col[inside]
        edge = (yy >= top) & (yy <= top + 1 + (f > 0.5))
        img[edge] = line_col
    # foreground grass tufts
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
                    img[y, x] = line_col
    return img


def concept_a():
    W = 480
    # hero: paper sky, blue engraving range along bottom
    h = 274
    img = ridges(h, W, PAPER, [PAPER, hx("c9d3ee"), SPEC, SPEC_D], SPEC_D, int(h * 0.72), 11)
    save(img, "a_hero.png", 3)
    # footer: deep spectral sky, cream range
    h = 200
    img = ridges(h, W, SPEC_D, [PAPER, PAPER3, hx("8fa3dc"), SPEC], SPEC_D, int(h * 0.62), 23)
    save(img, "a_footer.png", 3)


# ---------------------------------------------------------------- B: debye rings
def rings_field(h, w, cx, cy, scale, seed):
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    rr = np.hypot(xx - cx, (yy - cy)) / scale
    th = np.arctan2(yy - cy, xx - cx)
    v = np.zeros((h, w))
    radii = np.sort(r.uniform(0.12, 1.25, 16))
    for rad in radii:
        amp = r.uniform(0.25, 1.0)
        wd = r.uniform(0.004, 0.012)
        # texture along ring: spotty (coarse grains) vs smooth
        spot = 1.0 if r.random() < 0.5 else (0.55 + 0.45 * np.sin(th * r.integers(20, 80) + r.uniform(0, 6)) ** 8)
        v += amp * np.exp(-0.5 * ((rr - rad) / wd) ** 2) * spot
    v += 0.25 * np.exp(-rr * 3.2)  # direct-beam glow
    v += 0.06 * r.random((h, w))  # detector noise
    return np.clip(v, 0, 1), rr


def concept_b():
    W = 480
    h = 274
    v, rr = rings_field(h, W, W * 0.80, h * 1.08, W * 0.62, 5)
    fade = np.clip(1.25 - rr * 0.85, 0, 1)  # keep left/top quiet for copy
    img = ramp(v * fade, [PAPER, hx("bcd9d3"), DIFF, SPEC_D, INK], h, W)
    save(img, "b_hero.png", 3)
    h = 200
    v, rr = rings_field(h, W, W * 0.5, h * 1.18, W * 0.55, 9)
    yy = np.mgrid[0:h, 0:W][0]
    vf = np.clip((yy / h - 0.30) * 1.8, 0.08, 1)
    img = ramp(np.clip(v * 1.1 * vf, 0, 1), [INK, INK2, DIFF, THERM, OCHRE, PAPER], h, W)
    save(img, "b_footer.png", 3)


# ---------------------------------------------------------------- C: EBSD micrograph
def ebsd(h, w, n, palette, seed, mask=None, bg=None):
    r = np.random.default_rng(seed)
    pts = np.c_[r.uniform(0, w, n), r.uniform(0, h, n)]
    yy, xx = np.mgrid[0:h, 0:w]
    d1 = np.full((h, w), 1e9)
    d2 = np.full((h, w), 1e9)
    lab = np.zeros((h, w), int)
    for i, (px, py) in enumerate(pts):
        d = (xx - px) ** 2 + ((yy - py) * 1.0) ** 2
        m = d < d1
        d2 = np.where(m, d1, np.minimum(d2, d))
        lab = np.where(m, i, lab)
        d1 = np.where(m, d, d1)
    bound = (np.sqrt(d2) - np.sqrt(d1)) < 1.3
    # per-grain colour = dithered mix of two palette entries + mild intragrain gradient
    ca = r.integers(0, len(palette), n)
    cb = r.integers(0, len(palette), n)
    mix = r.uniform(0, 1, n)
    gdir = r.uniform(0, 2 * np.pi, n)
    grad = (np.cos(gdir[lab]) * (xx - pts[lab, 0]) + np.sin(gdir[lab]) * (yy - pts[lab, 1])) / 40
    t = np.clip(mix[lab] + 0.25 * grad, 0, 1)
    pal = np.stack(palette)
    pick = np.where(t > bmat(h, w), cb[lab], ca[lab])
    img = pal[pick]
    # annealing twins: parallel bands in some grains
    twin = r.random(n) < 0.28
    ang = r.uniform(0, np.pi, n)
    per = r.uniform(6, 14, n)
    s = np.sin((np.cos(ang[lab]) * xx + np.sin(ang[lab]) * yy) * np.pi / per[lab])
    tb = twin[lab] & (s > 0.55)
    img[tb] = pal[(ca[lab] + 2) % len(palette)][tb]
    img[bound] = INK
    if mask is not None:
        img[mask] = bg
    return img


def concept_c():
    W = 480
    pal = [THERM, SPEC, DIFF, OCHRE, hx("8fa3dc"), PEACH]
    h = 274
    yy, xx = np.mgrid[0:h, 0:W]
    # grains rise from bottom-right, dissolving into paper through the dither
    t = np.clip((xx / W - 0.30) * 1.1 + (yy / h - 0.35) * 1.3, 0, 1)
    t = t * (0.85 + 0.3 * smooth_noise(h, W, 40, rng))
    mask = t < bmat(h, W) * 0.9 + 0.25
    img = ebsd(h, W, 260, pal, 3, mask, PAPER)
    save(img, "c_hero.png", 3)
    h = 200
    yy, xx = np.mgrid[0:h, 0:W]
    t = np.clip((yy / h - 0.30) * 2.2, 0, 1) * (0.8 + 0.4 * smooth_noise(h, W, 30, rng))
    mask = t < bmat(h, W) * 0.8 + 0.2
    img = ebsd(h, W, 230, pal, 8, mask, INK)
    save(img, "c_footer.png", 3)


# ---------------------------------------------------------------- D: spectral dusk
def dusk(h, w, sky_cols, mtn_cols, horizon, seed, sun_cols, invert=False, ascale=1.0):
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    t = np.clip(yy / horizon, 0, 1)
    t = t**1.6
    img = ramp(t, sky_cols, h, w)
    # sun with diffraction halo
    cx, cy, R = w * 0.66, horizon * 0.98, h * (0.17 if ascale == 1.0 else 0.13)
    d = np.hypot(xx - cx, yy - cy)
    halo = np.clip(1 - (d - R) / (h * 0.5), 0, 1) ** 2 * (0.55 + 0.45 * np.cos((d - R) * 0.55) ** 2)
    sky_t = np.clip(t + 0.35 * halo * (d > R), 0, 1)
    img = ramp(sky_t, sky_cols, h, w)
    sun = d <= R
    img[sun] = ramp(np.clip(1 - (yy - (cy - R)) / (2 * R) * 0.6, 0, 1), sun_cols, h, w)[sun]
    xs = np.linspace(0, 1, w)
    L = 5
    for k in range(L):
        f = k / (L - 1)
        base = horizon + (h - horizon) * 0.25 * f + 6
        amp = (h * 0.42 * ascale) * (1 - 0.55 * f) * r.uniform(0.6, 1.0)
        curve = base - peaks_curve(xs, r.integers(3, 7), r, amp, 0.006 + 0.01 * f, 0.05)
        inside = yy >= curve[None, :]
        depth = np.clip((yy - curve[None, :]) / (h * 0.6), 0, 1)
        shade = np.clip(0.1 + f * 0.75 + depth * 0.25, 0, 1)
        img[inside] = ramp(shade, mtn_cols, h, w)[inside]
    return img


def concept_d():
    W = 480
    h = 274
    img = dusk(
        h,
        W,
        [PAPER, PAPER, PEACH, THERM],
        [hx("eab79a"), hx("8fa3dc"), SPEC, SPEC_D, INK],
        int(h * 0.86),
        4,
        [THERM, OCHRE, PAPER],
        ascale=0.5,
    )
    save(img, "d_hero.png", 3)
    h = 200
    img = dusk(
        h,
        W,
        [INK, INK2, SPEC_D, SPEC, PEACH],
        [THERM, hx("7a2a17"), INK2, INK],
        int(h * 0.78),
        12,
        [THERM, OCHRE, PAPER],
    )
    save(img, "d_footer.png", 3)


if __name__ == "__main__":
    concept_a()
    concept_b()
    concept_c()
    concept_d()
    print(sorted(os.listdir(OUT)))
