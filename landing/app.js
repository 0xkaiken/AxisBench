/* AxisBench landing interactions. No dependencies.
   Every trace on this page is synthetic and deterministic: shaped like
   DSC / TGA / DTA / FTIR / Raman / XRD data, never measured data. */
(() => {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  /* ================================================================== */
  /* Signals                                                             */
  /* ================================================================== */
  const rng = (seed) => {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };
  const gauss = (x, mu, s, a) => a * Math.exp(-0.5 * ((x - mu) / s) ** 2);
  const lorentz = (x, mu, g, a) => (a * g * g) / ((x - mu) ** 2 + g * g);
  const sigmoid = (x, mu, w) => 1 / (1 + Math.exp(-(x - mu) / w));
  const linspace = (a, b, n) => Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1));

  const dsc = (n = 240, seed = 11, v = 0) => {
    const r = rng(seed);
    const s = v * 6;
    return linspace(25, 400, n).map((x) => ({
      x,
      y: -0.4 - 0.0022 * (x - 25) - 0.9 * sigmoid(x, 82 + s * 0.4, 4) + gauss(x, 132 + s, 9, 3.1) - gauss(x, 246 + s * 0.5, 5.5, 6.4) + (r() - 0.5) * 0.08,
    }));
  };
  const dscBase = (n = 240) => linspace(25, 400, n).map((x) => ({ x, y: -0.4 - 0.0022 * (x - 25) - 0.9 * sigmoid(x, 82, 4) }));
  const tga = (n = 260, seed = 23, v = 0) => {
    const r = rng(seed);
    const s = v * 14;
    return linspace(25, 800, n).map((x) => ({
      x,
      y: 100 - 3.2 * sigmoid(x, 118 + s * 0.3, 12) - 44 * sigmoid(x, 332 + s, 16) - 21 * sigmoid(x, 482 + s * 0.8, 18) + (r() - 0.5) * 0.12,
    }));
  };
  const dta = (n = 240, seed = 37) => {
    const r = rng(seed);
    return linspace(25, 700, n).map((x) => ({
      x,
      y: 1.2 + 0.0012 * (x - 25) - gauss(x, 112, 9, 4.2) - gauss(x, 288, 12, 2.6) + gauss(x, 452, 14, 7.8) + (r() - 0.5) * 0.25,
    }));
  };
  const FTIR_BANDS = [[3330, 160, 38], [2925, 22, 42], [2855, 18, 26], [1728, 16, 70], [1610, 14, 18], [1455, 14, 30], [1372, 12, 22], [1240, 20, 46], [1160, 16, 36], [1095, 22, 52], [1020, 14, 24], [842, 12, 18], [722, 10, 16]];
  const ftir = (n = 340, seed = 41) => {
    const r = rng(seed);
    return linspace(4000, 400, n).map((x) => {
      let t = 96 - 0.0012 * (4000 - x);
      for (const [mu, g, a] of FTIR_BANDS) t -= lorentz(x, mu, g, a);
      return { x, y: Math.max(4, t + (r() - 0.5) * 0.7) };
    });
  };
  const raman = (n = 340, seed = 53) => {
    const r = rng(seed);
    return linspace(200, 2000, n).map((x) => ({
      x,
      y: 120 + 0.09 * (x - 200) - 0.00003 * (x - 200) ** 2 + lorentz(x, 521, 6, 480) + lorentz(x, 302, 10, 70) + lorentz(x, 960, 24, 90) + lorentz(x, 1352, 32, 260) + lorentz(x, 1585, 20, 420) + (r() - 0.5) * 9,
    }));
  };
  const XRD_PEAKS = [[20.86, 22], [26.64, 100], [36.54, 8], [39.47, 8], [42.45, 6], [45.79, 4], [50.14, 14], [54.87, 4], [59.96, 9], [68.14, 7], [73.47, 2]];
  const xrd = (n = 560, seed = 67) => {
    const r = rng(seed);
    return linspace(10, 80, n).map((x) => {
      let i = 38 + 31 * Math.exp(-(((x - 10) / 22) ** 2));
      for (const [p, rel] of XRD_PEAKS) i += 0.6 * lorentz(x, p, 0.11, rel * 9) + 0.4 * gauss(x, p, 0.14, rel * 9);
      return { x, y: Math.max(0, i + (r() - 0.5) * 9) };
    });
  };

  const TECH = [
    { id: "DSC", family: "thermal", name: "Differential scanning calorimetry", x: "Temperature / °C", y: "Heat flow / mW", unit: "mW", range: [25, 400], data: dsc,
      what: "Heat-flow events: glass transitions, crystallisation and melting.",
      bullets: ["baseline correction", "onset, peak, endset", "enthalpy and FWHM", "peak deconvolution"],
      marks: [[82, "Tg 82 °C"], [132, "cold cryst. 132 °C"], [246, "melt 246.1 °C"]], feature: [246, "endotherm, peak 246.1 °C"] },
    { id: "TGA", family: "thermal", name: "Thermogravimetric analysis", x: "Temperature / °C", y: "Mass / %", unit: "%", range: [25, 800], data: tga,
      what: "Mass change with temperature, resolved into steps.",
      bullets: ["mass-loss steps and residue", "DTG derivative", "tangent onset and endset", "multi-rate kinetics"],
      marks: [[332, "step 1, -44.0 %"], [482, "step 2, -21.0 %"]], feature: [332, "mass-loss step, -44.0 %"] },
    { id: "DTA", family: "thermal", name: "Differential thermal analysis", x: "Temperature / °C", y: "ΔT / µV", unit: "µV", range: [25, 700], data: dta,
      what: "Temperature difference against a reference: endo and exo events.",
      bullets: ["baseline correction", "endo and exo detection", "onset and area", "shared thermal toolkit"],
      marks: [[112, "endo 112 °C"], [452, "exo 452 °C"]], feature: [452, "exotherm, 452 °C"] },
    { id: "FTIR", family: "spectral", name: "Fourier-transform infrared", x: "Wavenumber / cm⁻¹", y: "Transmittance / %", unit: "%T", range: [4000, 400], reversed: true, data: ftir, invert: true,
      what: "Vibrational bands, with library matching and cited assignments.",
      bullets: ["ALS and rubberband baselines", "band table", "open library matching", "OpenAlex citations"],
      marks: [[3330, "O-H 3330"], [1728, "C=O 1728"], [1240, "C-O 1240"]], feature: [1728, "band, 1728 cm⁻¹"] },
    { id: "Raman", family: "spectral", name: "Raman spectroscopy", x: "Raman shift / cm⁻¹", y: "Intensity / a.u.", unit: "a.u.", range: [200, 2000], data: raman,
      what: "Scattering bands on a fluorescence background.",
      bullets: ["background removal", "band positions and widths", "spectral overlays", "OpenAlex citations"],
      marks: [[521, "Si 521"], [1352, "D 1352"], [1585, "G 1585"]], feature: [1585, "band, 1585 cm⁻¹"] },
    { id: "XRD", family: "diffraction", name: "X-ray diffraction", x: "2θ / °", y: "Intensity / counts", unit: "cts", range: [10, 80], data: xrd,
      what: "Reflections against 2θ for phase identification.",
      bullets: ["peak detection and labels", "reference candidates", "770k open reference patterns", "validation flags"],
      marks: [[26.64, "26.64°"], [50.14, "50.14°"], [20.86, "20.86°"]], feature: [26.64, "reflection, 26.64° 2θ"] },
  ];
  const COLOR = { thermal: "var(--thermal)", spectral: "var(--spectral)", diffraction: "var(--diffraction)" };

  // Map points into a W x H box. Returns path plus scale functions.
  const fit = (pts, W, H, o = {}) => {
    const pad = o.pad ?? 0;
    const xs = pts.map((p) => p.x);
    const ys = pts.map((p) => p.y);
    const xMin = o.xMin ?? Math.min(...xs), xMax = o.xMax ?? Math.max(...xs);
    const yMin = o.yMin ?? Math.min(...ys), yMax = o.yMax ?? Math.max(...ys);
    const sx = (x) => { const t = (x - xMin) / (xMax - xMin || 1); return (o.padX ?? pad) + (o.reversed ? 1 - t : t) * (W - 2 * (o.padX ?? pad)); };
    const sy = (y) => pad + (1 - (y - yMin) / (yMax - yMin || 1)) * (H - 2 * pad);
    const d = pts.map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)} ${sy(p.y).toFixed(1)}`).join("");
    return { d, sx, sy };
  };
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");

  /* ================================================================== */
  /* Nav and menu                                                        */
  /* ================================================================== */
  const nav = $("[data-nav]");
  const sentinel = document.createElement("div");
  sentinel.style.cssText = "position:absolute;top:0;left:0;width:1px;height:24px;pointer-events:none";
  sentinel.setAttribute("aria-hidden", "true");
  document.body.prepend(sentinel);
  new IntersectionObserver(([e]) => nav.classList.toggle("is-scrolled", !e.isIntersecting)).observe(sentinel);

  const toggle = $("[data-menu-toggle]");
  const menu = $("#mobile-menu");
  const setMenu = (open) => {
    toggle.setAttribute("aria-expanded", String(open));
    menu.hidden = !open;
    nav.classList.toggle("is-scrolled", open || window.scrollY > 24);
  };
  toggle.addEventListener("click", () => setMenu(menu.hidden));
  $$("a", menu).forEach((a) => a.addEventListener("click", () => setMenu(false)));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) setMenu(false); });

  /* ================================================================== */
  /* Theme switch: light by default, choice persisted                    */
  /* ================================================================== */
  const themeBtn = $("[data-theme-switch]");
  const themeMeta = $('meta[name="theme-color"]');
  const syncTheme = () => {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    themeBtn.setAttribute("aria-checked", String(dark));
    themeMeta.setAttribute("content", dark ? "#0f1216" : "#f4f1ea");
  };
  syncTheme();
  themeBtn.addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    const root = document.documentElement;
    if (!reduceMotion) {
      root.classList.add("theme-anim");
      setTimeout(() => root.classList.remove("theme-anim"), 450);
    }
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("ms-theme", next); } catch (e) { /* storage unavailable: theme still switches */ }
    syncTheme();
  });

  /* ================================================================== */
  /* Hero recorder                                                       */
  /* ================================================================== */
  const recBody = $("[data-rec-body]");
  if (recBody) {
    const W = 1000, H = 100;
    const lanes = TECH.map((t) => {
      const pts = t.data();
      const { d } = fit(pts, W, H, { pad: 8, reversed: t.reversed });
      const [a, b] = t.range;
      let f = (t.feature[0] - Math.min(a, b)) / Math.abs(b - a);
      if (t.reversed) f = 1 - f;
      return { t, pts, d, f };
    });

    const labels = document.createElement("div");
    labels.className = "rec__labels";
    const plots = document.createElement("div");
    plots.className = "rec__plots";
    const reads = document.createElement("div");
    reads.className = "rec__reads";
    lanes.forEach((l, i) => {
      const c = COLOR[l.t.family];
      labels.insertAdjacentHTML("beforeend", `<div class="rec__label" data-lane="${i}"><b style="color:${c}">${l.t.id}</b><small>${esc(l.t.unitLabel || l.t.y.split(" / ")[1])}</small></div>`);
      plots.insertAdjacentHTML("beforeend",
        `<div class="rec__lane" data-lane="${i}" style="--c:${c}">
          <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">
            <defs><clipPath id="rc${i}"><rect x="0" y="0" width="0" height="${H}"/></clipPath></defs>
            <path class="ghost" d="${l.d}" style="stroke:${c}"/>
            <path class="live" d="${l.d}" style="stroke:${c}" clip-path="url(#rc${i})"/>
          </svg>
          <div class="rec__tag${l.f > 0.6 ? " flip" : ""}" style="left:${(l.f * 100).toFixed(2)}%"><span>${esc(l.t.feature[1])}</span></div>
        </div>`);
      reads.insertAdjacentHTML("beforeend", `<div class="rec__read tnum" data-lane="${i}"><span></span><span></span></div>`);
    });
    const cursor = document.createElement("div");
    cursor.className = "rec__cursor";
    plots.appendChild(cursor);
    recBody.append(labels, plots, reads);

    const clips = $$("clipPath rect", plots);
    const readEls = $$(".rec__read", reads);
    const tags = $$(".rec__tag", plots);
    const acq = $("[data-acq]");
    const unitX = (t) => (t.id === "XRD" ? "°" : t.family === "spectral" ? " cm⁻¹" : " °C");
    const fmtY = (t, y) => (t.id === "XRD" || t.id === "Raman" ? Math.round(y) : y.toFixed(2));

    let progress = 0, cur = 0, hover = null, t0 = null;
    const DRAW = 5200;
    const paint = () => {
      clips.forEach((r) => r.setAttribute("width", String(W * progress)));
      lanes.forEach((l, i) => {
        const idx = Math.min(l.pts.length - 1, Math.max(0, Math.round(cur * (l.pts.length - 1))));
        const p = l.pts[idx];
        const [xs, ys] = readEls[i].children;
        xs.textContent = (l.t.id === "XRD" ? p.x.toFixed(2) : Math.round(p.x)) + unitX(l.t);
        ys.textContent = `${fmtY(l.t, p.y)} ${l.t.unit}`;
      });
      cursor.style.left = `${cur * 100}%`;
      acq.textContent = progress < 1 ? `Acquiring ${Math.round(progress * 100)}%` : "Acquisition complete";
    };

    if (reduceMotion) {
      progress = 1; cur = 0.62; tags.forEach((t) => t.classList.add("is-ready")); paint();
    } else {
      let visible = true;
      new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(recBody);
      const tick = (now) => {
        if (t0 === null) t0 = now;
        const el = now - t0;
        if (el < DRAW) {
          progress = 1 - Math.pow(1 - el / DRAW, 1.6);
          cur = hover ?? progress;
        } else {
          if (progress < 1) tags.forEach((t) => t.classList.add("is-ready"));
          progress = 1;
          cur = hover ?? 0.5 + 0.42 * Math.sin((el - DRAW) / 5200);
        }
        if (visible) paint();
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }

    plots.addEventListener("pointermove", (e) => {
      const box = plots.getBoundingClientRect();
      hover = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
      if (reduceMotion) { cur = hover; paint(); }
    });
    const setActive = (i) => {
      recBody.classList.toggle("has-active", i !== null);
      $$("[data-lane]", recBody).forEach((n) => {
        const on = i !== null && Number(n.dataset.lane) === i;
        n.classList.toggle("is-active", on);
        n.classList.toggle("is-dim", i !== null && !on);
      });
    };
    $$(".rec__lane", plots).forEach((lane) => lane.addEventListener("pointerenter", () => setActive(Number(lane.dataset.lane))));
    plots.addEventListener("pointerleave", () => { hover = null; setActive(null); });
  }

  /* ================================================================== */
  /* Problem: broken chain vs connected chain                            */
  /* ================================================================== */
  const chain = $("[data-chain-svg]");
  if (chain) {
    // One synthetic DSC-like trace: drifting baseline, a small step, one peak.
    const sig = (t) => 0.16 + 0.1 * t + 0.07 / (1 + Math.exp(-(t - 0.28) * 40)) + 0.62 * Math.exp(-(((t - 0.6) / 0.075) ** 2));
    const wob = (t) => Math.sin(t * 91.7) * 0.5 + Math.sin(t * 37.3 + 1.3) * 0.5;
    // Path of sig() inside a box. `skip` drops samples, `clip` flattens the top, `noise` adds jitter.
    const tracePath = (x, y, w, h, { skip = null, clip = 1, noise = 0, vertical = false } = {}) => {
      let d = "";
      let pen = false;
      for (let i = 0; i <= 90; i++) {
        const t = i / 90;
        if (skip && skip(t)) { pen = false; continue; }
        const v = Math.min(clip, sig(t) + noise * wob(t));
        const px = vertical ? x + v * w : x + t * w;
        const py = vertical ? y + t * h : y + h - v * h;
        d += `${pen ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`;
        pen = true;
      }
      return d;
    };
    const top = [
      ["Instrument", ".csv export"],
      ["Spreadsheet", "manual baseline"],
      ["Plotting tool", "figure_v3_final"],
      ["Report", "numbers retyped"],
    ];
    const lost = ["Which rows were dropped?", "Which baseline, which window?", "Which run is this figure?"];
    const bottom = [
      ["Import", "raw file kept"],
      ["Process", "ALS baseline, λ 1e5"],
      ["Analyse", "onset 235.0 °C"],
      ["Compare", "3 runs overlaid"],
      ["Cite", "2 DOIs attached"],
      ["Export", "DOCX, PDF, zip"],
    ];
    // Mini plot for each hand-off card: the same trace, a little worse each time.
    const mini = (i, x, y, w, h) => {
      if (i === 0) return `<path d="${tracePath(x, y, w, h)}" class="mini"/>`;
      if (i === 1) {
        const gaps = (t) => (t > 0.18 && t < 0.24) || (t > 0.47 && t < 0.53) || (t > 0.8 && t < 0.86);
        return `<path d="${tracePath(x, y, w, h, { skip: gaps })}" class="mini"/>`
          + `<path d="M${x} ${(y + h - 0.13 * h).toFixed(1)} L${x + w} ${(y + h - 0.36 * h).toFixed(1)}" class="mini mini--hand"/>`;
      }
      if (i === 2) {
        const cut = (y + h - 0.55 * h).toFixed(1);
        return `<path d="${tracePath(x, y, w, h, { clip: 0.55, noise: 0.025 })}" class="mini mini--worn"/>`
          + `<line x1="${x}" x2="${x + w}" y1="${cut}" y2="${cut}" class="mini mini--cut"/>`;
      }
      return `<text class="retyped" x="${x}" y="${y + 18}">peak 264.1 °C</text>`
        + `<path d="M${x + 38} ${y + 24} q3 3 6 0 t6 0 t6 0 t6 0 t6 0" class="squiggle"/>`
        + `<text class="was" x="${x}" y="${y + 40}">measured 246.1</text>`;
    };
    const horizontal = () => {
      chain.setAttribute("viewBox", "0 0 780 430");
      const cw = 150, gap = 60, cy = 82, ch = 112;
      const cx = (i) => i * (cw + gap);
      let s = `<text class="row-label" x="0" y="16">The usual hand-off</text><text class="row-note" x="780" y="16" text-anchor="end">4 tools, 3 gaps</text>`;
      top.forEach(([a, b], i) => {
        const x = cx(i);
        s += `<g class="fx" style="--d:${i * 140}ms"><rect class="card" x="${x}" y="${cy}" width="${cw}" height="${ch}" rx="10"/>`
          + mini(i, x + 14, cy + 14, cw - 28, 42)
          + `<text class="n-label" x="${x + 14}" y="${cy + 84}">${a}</text><text class="n-sub" x="${x + 14}" y="${cy + 101}">${b}</text></g>`;
        if (i < top.length - 1) {
          const gx = x + cw + gap / 2, ly = cy + 46;
          s += `<line class="stub" x1="${x + cw}" x2="${gx - 9}" y1="${ly}" y2="${ly}"/><line class="stub" x1="${gx + 9}" x2="${x + cw + gap}" y1="${ly}" y2="${ly}"/>`
            + `<g class="fx" style="--d:${520 + i * 180}ms"><path class="break" d="M${gx - 5} ${ly - 7} l10 14 M${gx + 5} ${ly - 7} l-10 14"/>`
            + `<line class="leader" x1="${gx}" x2="${gx}" y1="54" y2="${ly - 12}"/>`
            + `<rect class="q-pill" x="${gx - 99}" y="28" width="198" height="26" rx="13"/>`
            + `<text class="q" x="${gx}" y="45.5" text-anchor="middle">${lost[i]}</text></g>`;
        }
      });
      s += `<text class="row-label" x="0" y="246">One AxisBench project</text><text class="row-note" x="780" y="246" text-anchor="end">1 file, 1 record, every step</text>`;
      const by = 262, bh = 166, px = 24, pw = 732, ty = by + 18, th = 70;
      s += `<rect class="card card--project fx" style="--d:600ms" x="0" y="${by}" width="780" height="${bh}" rx="12"/>`;
      const line = tracePath(px, ty, pw, th);
      s += `<path class="area fx" style="--d:1500ms" d="${line}L${px + pw} ${ty + th}L${px} ${ty + th}Z"/>`;
      s += `<path class="draw trace" d="${line}" pathLength="1" style="--len:1;--dd:700ms"/>`;
      const sx = (i) => 66 + i * 129.6;
      bottom.forEach(([a, b], i) => {
        const x = sx(i), t = (x - px) / pw, y = ty + th - sig(t) * th, hot = i === 4;
        s += `<g class="fx" style="--d:${900 + i * 150}ms"><line class="tick" x1="${x}" x2="${x}" y1="${(y + 8).toFixed(1)}" y2="${by + 112}"/>`
          + `<circle cx="${x}" cy="${y.toFixed(1)}" r="${hot ? 6.5 : 5}" class="${hot ? "dot dot--hot" : "dot"}"/>`
          + `<text class="n-label" x="${x}" y="${by + 132}" text-anchor="middle">${a}</text>`
          + `<text class="${hot ? "n-sub n-sub--hot" : "n-sub"}" x="${x}" y="${by + 150}" text-anchor="middle">${b}</text></g>`;
      });
      return s;
    };
    const vertical = () => {
      chain.setAttribute("viewBox", "0 0 360 1010");
      const ch = 92, step = 150;
      let s = `<text class="row-label" x="0" y="16">The usual hand-off</text>`;
      top.forEach(([a, b], i) => {
        const y = 32 + i * step;
        s += `<g class="fx" style="--d:${i * 140}ms"><rect class="card" x="0" y="${y}" width="360" height="${ch}" rx="10"/>`
          + `<text class="n-label" x="16" y="${y + 40}">${a}</text><text class="n-sub" x="16" y="${y + 58}">${b}</text>`
          + mini(i, 196, y + 22, 148, 48) + `</g>`;
        if (i < top.length - 1) {
          const gy = y + ch + (step - ch) / 2;
          s += `<line class="stub" x1="40" x2="40" y1="${y + ch}" y2="${gy - 8}"/><line class="stub" x1="40" x2="40" y1="${gy + 8}" y2="${y + step}"/>`
            + `<g class="fx" style="--d:${520 + i * 180}ms"><path class="break" d="M33 ${gy - 5} l14 10 M33 ${gy + 5} l14 -10"/>`
            + `<rect class="q-pill" x="62" y="${gy - 13}" width="232" height="26" rx="13"/>`
            + `<text class="q" x="178" y="${gy + 4.5}" text-anchor="middle">${lost[i]}</text></g>`;
        }
      });
      const oy = 32 + 3 * step + ch + 52;
      s += `<text class="row-label" x="0" y="${oy}">One AxisBench project</text>`;
      const by = oy + 16, bh = 1010 - by - 2, tx = 26, tw = 90, ty = by + 26, th = bh - 52;
      s += `<rect class="card card--project fx" style="--d:600ms" x="0" y="${by}" width="360" height="${bh}" rx="12"/>`;
      const line = tracePath(tx, ty, tw, th, { vertical: true });
      s += `<path class="area fx" style="--d:1500ms" d="${line}L${tx} ${ty + th}L${tx} ${ty}Z"/>`;
      s += `<path class="draw trace" d="${line}" pathLength="1" style="--len:1;--dd:700ms"/>`;
      bottom.forEach(([a, b], i) => {
        const y = ty + 14 + i * ((th - 28) / 5), t = (y - ty) / th, x = tx + sig(t) * tw, hot = i === 4;
        s += `<g class="fx" style="--d:${900 + i * 150}ms"><line class="tick" x1="${(x + 8).toFixed(1)}" x2="150" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}"/>`
          + `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${hot ? 6.5 : 5}" class="${hot ? "dot dot--hot" : "dot"}"/>`
          + `<text class="n-label" x="160" y="${(y + 1).toFixed(1)}">${a}</text>`
          + `<text class="${hot ? "n-sub n-sub--hot" : "n-sub"}" x="160" y="${(y + 18).toFixed(1)}">${b}</text></g>`;
      });
      return s;
    };
    let mode = "";
    const drawChain = () => {
      const next = chain.clientWidth < 520 ? "v" : "h";
      if (next === mode) return;
      mode = next;
      chain.innerHTML = next === "v" ? vertical() : horizontal();
    };
    drawChain();
    new ResizeObserver(drawChain).observe(chain);
  }

  /* ================================================================== */
  /* Workflow stage figures                                              */
  /* ================================================================== */
  const frame = (title, meta, body, c = "var(--ink)") =>
    `<div class="frame" style="--c:${c}"><div class="frame__head"><b><i></i>${title}</b><span>${meta}</span></div><div class="frame__body">${body}</div></div>`;
  const axes = (W, H) => `<path class="axis" d="M1 0V${H - 1}H${W}"/>` +
    [0.2, 0.4, 0.6, 0.8].map((t) => `<path class="axis" d="M${W * t} ${H - 1}v-5M1 ${H * t}h5"/>`).join("");
  const D = (ms) => `style="--d:${ms}ms"`;

  const FIGS = {
    import: () => {
      const cols = [["Temp./°C", "x, temperature", true], ["Heat Flow/mW", "y, heat flow", true], ["Time/min", "metadata", false], ["Sensit./µV/mW", "unmapped", false]];
      const rows = [["25.03", "-0.412", "0.00", "1.00"], ["25.51", "-0.409", "0.05", "1.00"], ["25.99", "n/a", "0.10", "1.00"], ["26.47", "-0.415", "0.15", "1.00"], ["26.99", "-0.418", "0.20", "1.00"]];
      return frame("Import and review", "<code>sample_A_dsc.csv</code>",
        `<div class="file fx" ${D(0)}><div><div class="file__name">sample_A_dsc.csv</div><div class="file__meta">92 KB, UTF-8, 2,431 rows</div></div><span class="chip chip--ok">detected</span></div>
        <div class="table"><div class="tr th">${cols.map(([h, r, ok], i) => `<div class="fx" ${D(120 + i * 70)}><div>${h}</div><small class="${ok ? "ok" : ""}">to ${r}</small></div>`).join("")}</div>
        ${rows.map((r, ri) => `<div class="tr td fx" ${D(400 + ri * 60)}>${r.map((v) => `<div class="${v === "n/a" ? "bad" : ""}">${v}</div>`).join("")}</div>`).join("")}</div>
        <ul class="warns">
          <li class="fx" ${D(760)}><b class="w">!</b>1 non-numeric value in Heat Flow/mW (row 3) will be skipped</li>
          <li class="fx" ${D(870)}><b class="w">!</b>Header units differ from the selected axis units, check °C vs K</li>
          <li class="fx" ${D(980)}><b class="i">i</b>Delimiter ";" and decimal "." detected</li>
        </ul>`);
    },
    process: () => {
      const W = 600, H = 220;
      const raw = dsc(240, 11), base = dscBase(240);
      const corr = raw.map((p, i) => ({ x: p.x, y: p.y - base[i].y }));
      const o = { pad: 10, yMin: -9.6, yMax: 3.6 };
      const R = fit(raw, W, H, o), B = fit(base, W, H, o), C = fit(corr, W, H, o);
      return frame("DSC processing", "Parameters stored with the result", `
        <svg class="plot" viewBox="0 0 ${W} ${H}" aria-hidden="true">${axes(W, H)}
          <line class="zero" x1="10" x2="${W - 10}" y1="${C.sy(0)}" y2="${C.sy(0)}"/>
          <path class="curve draw" d="${R.d}" pathLength="1" style="--len:1;stroke:var(--ink-3)" stroke-width="1.2"/>
          <path class="curve draw" d="${B.d}" pathLength="1" style="--len:1;--dd:900ms;stroke:var(--thermal)" stroke-width="1.2" stroke-dasharray="5 4"/>
          <path class="curve fx" d="${C.d}" style="stroke:var(--thermal);--d:2200ms" stroke-width="1.9"/>
          <text class="fx" ${D(500)} x="${R.sx(40)}" y="${R.sy(0.9)}" fill="var(--ink-3)">raw</text>
          <text class="fx" ${D(1500)} x="${B.sx(300)}" y="${B.sy(-1.6) + 34}" fill="var(--ink-2)">baseline, ALS</text>
          <text class="fx" ${D(2400)} x="${C.sx(254)}" y="${C.sy(-6)}" fill="var(--thermal)">corrected</text>
        </svg>
        <dl class="kv">${[["Smoothing", "savgol, window 11, order 3"], ["Baseline", "ALS, λ 1e5, p 0.01"], ["Normalise", "by mass, 8.40 mg"], ["Preset", "PET film, DSC"]].map(([k, v], i) => `<div class="fx" ${D(900 + i * 300)}><dt>${k}</dt><dd class="v" style="margin:0">${v}</dd></div>`).join("")}</dl>`, "var(--thermal)");
    },
    analyse: () => {
      const W = 600, H = 230, mu = 246.1, sig = 5.5, amp = 6.4;
      const pts = [];
      for (let x = 205; x <= 290; x += 0.5) pts.push({ x, y: -amp * Math.exp(-0.5 * ((x - mu) / sig) ** 2) });
      const o = { pad: 16, yMin: -7.6, yMax: 1.6, xMin: 205, xMax: 290 };
      const F = fit(pts, W, H, o);
      const yi = -amp * Math.exp(-0.5), slope = (amp * Math.exp(-0.5)) / sig;
      const on = mu - sig - Math.abs(yi) / slope, off = mu + sig + Math.abs(yi) / slope, fw = 2.3548 * sig, half = -amp / 2;
      const area = `M${F.sx(on)} ${F.sy(0)} ` + pts.filter((p) => p.x >= on && p.x <= off).map((p) => `L${F.sx(p.x)} ${F.sy(p.y)}`).join(" ") + ` L${F.sx(off)} ${F.sy(0)}Z`;
      const res = [["Onset", `${on.toFixed(1)} °C`], ["Peak", `${mu.toFixed(1)} °C`], ["Endset", `${off.toFixed(1)} °C`], ["FWHM", `${fw.toFixed(1)} °C`], ["Area", "-42.3 J/g"]];
      return frame("DSC endotherm analysis", "Onset, endset, FWHM and area", `
        <svg class="plot" viewBox="0 0 ${W} ${H}" aria-hidden="true">${axes(W, H)}
          <line x1="16" x2="${W - 16}" y1="${F.sy(0)}" y2="${F.sy(0)}" stroke="var(--rule-2)"/>
          <path class="fx" ${D(1400)} d="${area}" fill="var(--thermal)" fill-opacity="0.12"/>
          <path class="curve draw" d="${F.d}" pathLength="1" style="--len:1;stroke:var(--thermal)" stroke-width="1.9"/>
          <g class="fx" ${D(900)} stroke="var(--ink)" stroke-width="1">
            <line x1="${F.sx(on - 4)}" y1="${F.sy(4 * slope)}" x2="${F.sx(mu - sig + 4)}" y2="${F.sy(yi - 4 * slope)}"/>
            <line x1="${F.sx(mu + sig - 4)}" y1="${F.sy(yi - 4 * slope)}" x2="${F.sx(off + 4)}" y2="${F.sy(4 * slope)}"/>
            <circle cx="${F.sx(on)}" cy="${F.sy(0)}" r="3" fill="var(--sheet)"/><circle cx="${F.sx(off)}" cy="${F.sy(0)}" r="3" fill="var(--sheet)"/>
          </g>
          <text class="fx" ${D(1000)} x="${F.sx(on) - 10}" y="${F.sy(0) + 20}" text-anchor="end" fill="var(--ink)">onset ${on.toFixed(1)}</text>
          <text class="fx" ${D(1000)} x="${F.sx(off) + 10}" y="${F.sy(0) + 20}" fill="var(--ink)">endset ${off.toFixed(1)}</text>
          <g class="fx" ${D(1200)} stroke="var(--spectral)"><line x1="${F.sx(mu - fw / 2)}" x2="${F.sx(mu + fw / 2)}" y1="${F.sy(half)}" y2="${F.sy(half)}"/></g>
          <text class="fx" ${D(1200)} x="${F.sx(mu + fw / 2) + 6}" y="${F.sy(half) + 4}" fill="var(--spectral)">fwhm ${fw.toFixed(1)}</text>
          <text class="fx" ${D(700)} x="${F.sx(mu) - 30}" y="${F.sy(-amp) + 22}" fill="var(--thermal)">peak ${mu.toFixed(1)}</text>
        </svg>
        <div class="results">${res.map(([k, v], i) => `<div class="fx" ${D(1000 + i * 120)}><div class="k">${k}</div><div class="v tnum">${v}</div></div>`).join("")}</div>
        <p class="note fx" ${D(1700)}>Also available: deconvolution, TGA steps with DTG, and Kissinger, Ozawa-Flynn-Wall and Friedman kinetics.</p>`, "var(--thermal)");
    },
    compare: () => {
      const W = 600, H = 220;
      const runs = [["batch_A_10Kmin.xlsx", "var(--thermal)", 318.4, 44.1], ["batch_B_10Kmin.xlsx", "var(--spectral)", 331.9, 43.8], ["batch_C_10Kmin.csv", "var(--diffraction)", 346.2, 44.6]];
      const o = { pad: 10, yMin: 25, yMax: 102 };
      return frame("TGA comparison", "Three runs on shared axes", `
        <svg class="plot" viewBox="0 0 ${W} ${H}" aria-hidden="true">${axes(W, H)}
          ${runs.map(([, c], i) => `<path class="curve draw" d="${fit(tga(260, 23 + i, i), W, H, o).d}" pathLength="1" style="--len:1;--dd:${i * 350}ms;stroke:${c}" stroke-width="1.7"/>`).join("")}
        </svg>
        <div class="runs"><div class="tr th"><span>Run</span><span>Step onset</span><span>Mass loss</span></div>
          ${runs.map(([n, c, on, l], i) => `<div class="tr fx" ${D(600 + i * 200)}><span class="name"><i style="background:${c}"></i><span>${n}</span></span><span class="tnum">${on.toFixed(1)} °C</span><span class="tnum">-${l.toFixed(1)} %</span></div>`).join("")}
        </div>`, "var(--thermal)");
    },
    context: () => {
      const W = 600, H = 200;
      const pts = xrd(560, 67);
      const F = fit(pts, W, H, { pad: 10, yMin: 0, yMax: 1150 });
      const lab = [];
      for (const p of [...XRD_PEAKS].sort((a, b) => b[1] - a[1])) {
        if (lab.length >= 6) break;
        if (lab.every((q) => Math.abs(q[0] - p[0]) > 5)) lab.push(p);
      }
      return frame("XRD context", "References and literature", `
        <svg class="plot" viewBox="0 0 ${W} ${H}" aria-hidden="true">${axes(W, H)}
          <path class="curve draw" d="${F.d}" pathLength="1" style="--len:1;stroke:var(--diffraction)" stroke-width="1.4"/>
          ${lab.map(([p, rel], i) => { const x = F.sx(p), y = Math.max(34, F.sy(rel * 9 + 40)); return `<g class="fx" ${D(1000 + i * 110)}><line x1="${x}" x2="${x}" y1="${y - 4}" y2="${y - 16}" stroke="var(--ink-3)"/><text x="${x}" y="${y - 20}" text-anchor="middle" fill="var(--ink-2)">${p.toFixed(2)}°</text></g>`; }).join("")}
        </svg>
        <div class="split">
          <div class="fx" ${D(1300)}><h4>Reference candidate</h4><p class="big">SiO<sub>2</sub>, α-quartz type</p><p>COD entry, explains 6 of 6 observed reflections</p><div class="chips"><span class="chip chip--ok">reference checked</span><span class="chip chip--warn">review</span></div></div>
          <div class="fx" ${D(1500)}><h4>Literature via OpenAlex</h4><ul class="cites"><li><b>[1]</b>Quartz reflections and lattice parameters</li><li><b>[2]</b>Phase quantification in silica mixtures</li><li><b>[3]</b><span>Reference patterns for α-SiO<sub>2</sub></span></li></ul></div>
        </div>
        <p class="note fx" ${D(1800)}>Outputs support expert interpretation; they do not replace it.</p>`, "var(--diffraction)");
    },
    export: () => {
      const files = [["results.csv", "processed data", "12 KB"], ["results.xlsx", "data and issues sheet", "31 KB"], ["dsc_sample_A.png", "figure", "148 KB"], ["report.docx", "cited report", "412 KB"], ["report.pdf", "cited report", "396 KB"]];
      return frame("Project export", "Report-ready and reopenable", `
        <ul class="files">${files.map(([n, k, s], i) => `<li class="fx" ${D(i * 150)}><span class="check"><svg viewBox="0 0 12 12"><path class="draw" pathLength="1" style="--len:1;--dd:${i * 150 + 300}ms" d="M2 6.2 4.8 9 10 3.4"/></svg></span><span>${n}</span><span class="kind">${k}</span><span class="size tnum">${s}</span></li>`).join("")}</ul>
        <div class="tree fx" ${D(950)}>project_PET-film.zip
├── manifest.json   <em>datasets, mappings, metadata</em>
├── results.json    <em>processing, results, provenance</em>
└── history.json    <em>session steps in order</em></div>`);
    },
  };
  const FIG_KEYS = ["import", "process", "analyse", "compare", "context", "export"];

  // Mobile: inline figures, animated when they scroll into view.
  $$("[data-inline-fig]").forEach((slot) => { slot.innerHTML = FIGS[slot.dataset.inlineFig](); });

  // Desktop: one sticky figure driven by the active stage.
  const stages = $$("[data-stage]");
  const sticky = $("[data-sticky-fig]");
  const dots = $("[data-dots]");
  const figN = $("[data-fig-n]");
  const stageList = $("[data-stages]");
  if (stages.length && sticky) {
    dots.innerHTML = stages.map(() => "<i></i>").join("");
    let current = -1;
    const show = (i) => {
      if (i === current) return;
      current = i;
      stages.forEach((s, k) => {
        s.classList.toggle("is-active", k === i);
        const b = $("[data-stage-btn]", s);
        if (b) b.setAttribute("aria-expanded", String(k === i));
      });
      $$("i", dots).forEach((d, k) => d.classList.toggle("on", k === i));
      figN.textContent = `Fig. 2.${i + 1}`;
      stageList.style.setProperty("--progress", `${((i + 0.5) / stages.length) * 100}%`);
      sticky.innerHTML = `<div class="is-live">${FIGS[FIG_KEYS[i]]()}</div>`;
    };
    show(0);
    // Stages are a compact list: pick one to swap the figure beside it.
    stages.forEach((s, k) => {
      const b = $("[data-stage-btn]", s);
      if (b) b.addEventListener("click", () => show(k));
    });
  }

  /* ================================================================== */
  /* Technique switcher                                                  */
  /* ================================================================== */
  const techList = $("[data-tech-list]");
  if (techList) {
    const svg = $("[data-tech-svg]");
    const axis = $("[data-tech-axis]");
    const what = $("[data-tech-what]");
    const bullets = $("[data-tech-bullets]");
    const plot = $(".tech__plot");
    const labels = document.createElement("div");
    labels.className = "tech__labels";
    plot.appendChild(labels);
    const W = 800, H = 320;

    techList.innerHTML = TECH.map((t, i) =>
      `<button class="tech__tab" role="tab" type="button" id="tab-${t.id}" aria-selected="${i === 0}" tabindex="${i === 0 ? 0 : -1}" style="--c:${COLOR[t.family]}">
        <b>${t.id}</b><small>${t.family[0].toUpperCase() + t.family.slice(1)}</small><span>${esc(t.name)}</span></button>`).join("");
    const tabs = $$(".tech__tab", techList);

    const render = (i) => {
      const t = TECH[i];
      const c = COLOR[t.family];
      const pts = t.data();
      const F = fit(pts, W, H, { pad: 18, reversed: t.reversed });
      const baseY = t.invert ? 18 : H - 18;
      const area = `${F.d}L${F.sx(pts[pts.length - 1].x)} ${baseY}L${F.sx(pts[0].x)} ${baseY}Z`;
      const marks = t.marks.map(([x, label], k) => {
        let best = pts[0];
        for (const p of pts) if (Math.abs(p.x - x) < Math.abs(best.x - x)) best = p;
        const px = F.sx(best.x), py = F.sy(best.y);
        return { px, py, label, k };
      });
      svg.innerHTML =
        `<defs><linearGradient id="techFill" x1="0" y1="${t.invert ? 1 : 0}" x2="0" y2="${t.invert ? 0 : 1}"><stop offset="0" style="stop-color:${c};stop-opacity:0.16"/><stop offset="1" style="stop-color:${c};stop-opacity:0"/></linearGradient></defs>` +
        `<path class="axis" d="M1 0V${H - 1}H${W}" style="stroke:var(--rule-2)" fill="none"/>` +
        `<path class="area fx" style="--d:900ms" d="${area}" fill="url(#techFill)"/>` +
        `<path class="ghost" d="${F.d}" style="stroke:${c}"/>` +
        `<path class="line draw" d="${F.d}" pathLength="1" style="--len:1;stroke:${c}"/>` +
        marks.map((m) => `<g class="mark fx" style="--d:${1100 + m.k * 150}ms"><line x1="${m.px}" x2="${m.px}" y1="${m.py}" y2="${t.invert ? m.py + 24 : m.py - 24}" style="stroke:${c}"/><circle cx="${m.px}" cy="${m.py}" r="4" style="stroke:${c}"/></g>`).join("");
      svg.classList.remove("is-in");
      void svg.getBoundingClientRect();
      svg.classList.add("is-in");
      labels.innerHTML = marks.map((m) => {
        const top = ((t.invert ? m.py + 24 : m.py - 24) / H) * 100;
        return `<span style="left:${(m.px / W) * 100}%;top:${t.invert ? top + 9 : top}%;color:${c};--d:${1150 + m.k * 150}ms">${esc(m.label)}</span>`;
      }).join("");
      const [a, b] = t.range;
      axis.innerHTML = `<span>${a}</span><span>${esc(t.x)}</span><span>${b}</span>`;
      what.textContent = t.what;
      bullets.innerHTML = t.bullets.map((x) => `<li>${esc(x)}</li>`).join("");
      $("[data-tech-panel]").setAttribute("aria-labelledby", `tab-${t.id}`);
    };
    const select = (i, focus) => {
      tabs.forEach((tab, k) => { tab.setAttribute("aria-selected", String(k === i)); tab.tabIndex = k === i ? 0 : -1; });
      if (focus) tabs[i].focus();
      render(i);
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(i));
      tab.addEventListener("keydown", (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowRight") { e.preventDefault(); select((i + 1) % tabs.length, true); }
        if (e.key === "ArrowUp" || e.key === "ArrowLeft") { e.preventDefault(); select((i - 1 + tabs.length) % tabs.length, true); }
      });
    });
    render(0);
  }

  /* ================================================================== */
  /* Report sheet: claims to margin sources                              */
  /* ================================================================== */
  const sheet = $("[data-sheet]");
  if (sheet) {
    const marks = $$("mark", sheet);
    const notes = $$("[data-note-for]", sheet);
    const on = (id) => {
      marks.forEach((m) => m.classList.toggle("is-on", m.dataset.note === id));
      notes.forEach((n) => n.classList.toggle("is-on", n.dataset.noteFor === id));
    };
    marks.forEach((m) => {
      ["mouseenter", "focus", "click"].forEach((ev) => m.addEventListener(ev, () => on(m.dataset.note)));
    });
    notes.forEach((n) => n.addEventListener("mouseenter", () => on(n.dataset.noteFor)));
    sheet.addEventListener("mouseleave", () => on(null));
  }

  /* ================================================================== */
  /* Ledger                                                              */
  /* ================================================================== */
  const ledgerRows = $("[data-ledger-rows]");
  if (ledgerRows) {
    const groups = [
      ["Input", [
        ["dataset", "sample_A_dsc.csv, x: Temp./°C, y: Heat Flow/mW"],
        ["metadata", "mass 8.40 mg, rate 10 K/min"],
      ]],
      ["Processing", [
        ["smoothing", "savgol, window 11, polyorder 3"],
        ["baseline", "als, lambda 1e5, p 0.01, quality 0.93"],
        ["normalise", "by_mass, 8.40 mg"],
      ]],
      ["Result", [
        ["peaks", "1 endotherm, onset 235.0, peak 246.1, endset 257.2 °C"],
        ["area", "-42.3 J/g, window 235.0 to 257.2 °C"],
      ]],
      ["Checks", [
        ["validation", "0 issues, 1 warning, 1 review flag, status: review", "warn"],
        ["calibration", "state: missing_calibration", "warn"],
        ["reference", "indium check, ±15 °C, state: reference_checked", "ok"],
      ]],
      ["Sources and trail", [
        ["literature", "2 papers via OpenAlex, DOIs attached", "ok"],
        ["history", "import, review, process, analyse, export (7 steps)", "dim"],
      ]],
    ];
    let n = 0;
    ledgerRows.innerHTML = groups.map(([name, rows]) => `<li class="ledger__group"><h4>${name}</h4><dl>${rows.map(([k, v, tone]) => `<div class="row" style="--d:${150 + n++ * 80}ms"><dt>${k}</dt><dd class="${tone || ""}">${esc(v)}</dd></div>`).join("")}</dl></li>`).join("");
  }

  /* ================================================================== */
  /* Reference library: live counts and match figure                     */
  /* ================================================================== */
  // The HTML carries a dated snapshot; /health replaces it with the counts the
  // production catalog can search right now. Any failure keeps the snapshot.
  const catalog = $("[data-catalog]");
  if (catalog) {
    fetch("/health", { cache: "no-store", headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        const lib = data && data.reference_library;
        const keys = ["FTIR", "RAMAN", "XRD"];
        if (!lib || !keys.every((k) => Number.isFinite(lib[k]) && lib[k] > 0)) return;
        const fmt = (n) => n.toLocaleString("en-US");
        keys.forEach((k) => { const node = $(`[data-lib-count="${k}"]`, catalog); if (node) node.textContent = fmt(lib[k]); });
        const total = keys.reduce((s, k) => s + lib[k], 0);
        $("[data-lib-total]", catalog).textContent = fmt(total);
        $$("[data-lib-total-short]").forEach((n) => { n.textContent = total >= 1000 ? `${Math.floor(total / 1000)}k` : fmt(total); });
        $("[data-catalog-status]", catalog).textContent = "Live from the production catalog";
        $("[data-catalog-pulse]", catalog).hidden = false;
      })
      .catch(() => {});
  }

  // Synthetic quartz-like pattern (Cu Kα1 line positions, rounded intensities)
  // against quartz and graphite stick references. Tolerance is illustrative.
  const matchSvg = $("[data-match-svg]");
  if (matchSvg) {
    const TOL = 0.3;
    const observed = [[20.86, 22], [26.64, 100], [36.54, 8], [39.46, 8], [40.29, 4], [42.45, 6], [45.79, 4], [50.14, 13], [54.87, 4], [59.96, 9], [64.03, 2], [68.14, 7]];
    const candidates = [
      { name: "Quartz", src: "COD", peaks: observed.map(([x, i]) => [x + 0.02, i]) },
      { name: "Graphite", src: "COD", peaks: [[26.54, 100], [42.36, 4], [44.55, 10], [54.66, 5]] },
    ];
    const X0 = 90, X1 = 548, T0 = 15, T1 = 72;
    const sx = (t) => X0 + ((t - T0) / (T1 - T0)) * (X1 - X0);
    const near = (x, list) => list.some(([p]) => Math.abs(p - x) <= TOL);
    const obsTotal = observed.reduce((s, [, i]) => s + i, 0);
    const stick = (x, base, h, cls, delay) => `<line class="${cls} grow" style="--gd:${delay}ms" x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${base}" y2="${(base - h).toFixed(1)}"/>`;

    let svg = "";
    svg += `<text class="lane" x="0" y="98">Observed</text>`;
    observed.forEach(([x, i], k) => { svg += stick(sx(x), 100, Math.max(5, i * 0.8), "obs", k * 40); });
    svg += `<line class="axis" x1="${X0}" x2="${X1}" y1="100.5" y2="100.5"/>`;

    const rows = [];
    candidates.forEach((c, ci) => {
      const base = 176 + ci * 76;
      svg += `<text class="lane" x="0" y="${base - 2}">${c.name}</text>`;
      observed.forEach(([x]) => {
        if (near(x, c.peaks)) svg += `<rect class="hit" x="${(sx(x) - 5).toFixed(1)}" y="${base - 56}" width="10" height="56" rx="2"/>`;
        else svg += `<line class="obs miss" x1="${sx(x).toFixed(1)}" x2="${sx(x).toFixed(1)}" y1="${base + 1}" y2="${base + 7}"/>`;
      });
      c.peaks.forEach(([x, i], k) => { svg += stick(sx(x), base, Math.max(5, i * 0.52), near(x, observed) ? "ref" : "ref off", 500 + ci * 300 + k * 40); });
      svg += `<line class="axis" x1="${X0}" x2="${X1}" y1="${base + 0.5}" y2="${base + 0.5}"/>`;
      const hits = observed.filter(([x]) => near(x, c.peaks));
      const share = Math.round((hits.reduce((s, [, i]) => s + i, 0) / obsTotal) * 100);
      rows.push({ c, hits: hits.length, share });
    });
    [20, 30, 40, 50, 60, 70].forEach((t) => { svg += `<text x="${sx(t).toFixed(1)}" y="${260 + 26}" text-anchor="middle">${t}</text>`; });
    svg += `<text x="${X1}" y="310" text-anchor="end">2θ / °, Cu Kα1</text>`;
    matchSvg.innerHTML = svg;

    const cls = (ok) => (ok ? "good" : "bad");
    $("[data-match-rows]").innerHTML =
      `<div class="match__row match__row--head"><span>Candidate</span><span>Observed peaks explained</span><span>Observed intensity explained</span></div>` +
      rows.map(({ c, hits, share }) => `<div class="match__row"><span><b>${c.name}</b> · ${c.src}</span><span class="tnum ${cls(hits === observed.length)}">${hits} of ${observed.length}</span><span class="tnum ${cls(share >= 95)}">${share} %</span></div>`).join("");
  }

  /* ================================================================== */
  /* Reveals                                                             */
  /* ================================================================== */
  const revealIO = new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      e.target.classList.add("is-in");
      revealIO.unobserve(e.target);
    });
  }, { rootMargin: "0px 0px -12% 0px", threshold: 0.12 });
  const revealTargets = [...$$(".reveal"), ...$$(".stage__fig"), $("[data-ledger]")].filter(Boolean);
  revealTargets.forEach((n) => (reduceMotion ? n.classList.add("is-in") : revealIO.observe(n)));

  const year = $("[data-year]");
  if (year) year.textContent = String(new Date().getFullYear());
})();
