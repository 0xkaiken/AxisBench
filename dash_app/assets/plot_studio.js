/*
 * MaterialScope plot studio.
 *
 * Attaches the same toolbar to every analysis result graph (.ms-result-graph):
 * zoom / pan / reset view, undo / redo, text, arrow, line and box tools, a
 * format panel (axes, ticks, frame, fonts, traces, legend, background) and an
 * export dialog with journal sizes and DPI.
 *
 * It also re-runs the label layout from core/figure_layout.py at the graph's
 * real size (on first draw, resize, zoom, visibility or font changes), so data
 * labels and guide captions never sit on a curve, a marker, the legend or each
 * other. Every edit goes through one history (Ctrl+Z / Ctrl+Y) and is written
 * back to the Dash figure prop, so "Snapshot" and "Report figure" capture
 * exactly what is on screen.
 */
(function () {
  "use strict";

  var AUTO_LABEL = "ms-auto-label";
  var AUTO_GUIDE = "ms-auto-guide";
  var USER_PREFIX = "ms-user";
  var CELL = 4;
  var HARD = 3;
  var SOFT = 1;
  var HISTORY_LIMIT = 120;
  var SNAPSHOT_KEYS = [
    "annotations", "shapes", "title", "xaxis", "yaxis", "legend", "showlegend",
    "font", "margin", "paper_bgcolor", "plot_bgcolor", "meta", "newshape",
  ];
  var FONTS = [
    ["'Host Grotesk', 'IBM Plex Sans', 'Helvetica Neue', Arial, sans-serif", "Host Grotesk (app)"],
    ["Arial, Helvetica, sans-serif", "Arial"],
    ["Helvetica, Arial, sans-serif", "Helvetica"],
    ["'Times New Roman', Times, serif", "Times New Roman"],
    ["Calibri, Carlito, Arial, sans-serif", "Calibri"],
    ["'Courier New', monospace", "Courier New"],
  ];
  var EXPORT_SIZES = [
    ["view", "Current view"],
    ["col1", "Journal 1 column (8.5 × 6.4 cm)"],
    ["col15", "Journal 1.5 column (12 × 8 cm)"],
    ["col2", "Journal 2 column (17.5 × 10 cm)"],
    ["slide", "Slide 16:9 (1280 × 720)"],
    ["custom", "Custom (px)"],
  ];
  var CM = 96 / 2.54;

  var studios = [];
  var activeStudio = null;
  var measureCtx = null;

  // ------------------------------------------------------------------ utils

  function clone(value) {
    if (value === undefined) {
      return undefined;
    }
    return JSON.parse(JSON.stringify(value));
  }

  // Theme swap for export: prepare_result_graph_figure stores how the figure
  // looks in the other UI theme (meta.ms_theme_variant). Colors are swapped on
  // the export copy only, so studio edits (moved labels, new shapes) stay put.
  function recolor(value, map) {
    if (typeof value === "string") {
      var hit = map[value.trim().toLowerCase()];
      if (hit) {
        return hit;
      }
      if (value.indexOf("color:") < 0) {
        return value;
      }
      return value.replace(/color:\s*(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\))/g, function (whole, c) {
        var swap = map[c.toLowerCase()];
        return swap ? "color:" + swap : whole;
      });
    }
    if (Array.isArray(value)) {
      return value.map(function (v) { return recolor(v, map); });
    }
    if (value && typeof value === "object") {
      var out = {};
      Object.keys(value).forEach(function (k) {
        out[k] = k === "template" || k === "meta" ? value[k] : recolor(value[k], map);
      });
      return out;
    }
    return value;
  }

  function getPath(obj, path) {
    return path.split(".").reduce(function (o, k) { return o == null ? undefined : o[k]; }, obj);
  }

  function setPath(obj, path, value) {
    var parts = path.split(".");
    var node = obj;
    for (var i = 0; i < parts.length - 1; i++) {
      node[parts[i]] = Object.assign({}, node[parts[i]] || {});
      node = node[parts[i]];
    }
    node[parts[parts.length - 1]] = value;
  }

  // Series colors change only where the trace still has the color the server
  // gave it, so a color the user picked in the studio survives the swap.
  function applyThemeVariant(layout, data, variant) {
    var themed = recolor(layout, variant.colors || {});
    themed.template = variant.template;
    var themedData = data.map(function (trace, i) {
      var target = (variant.traces || [])[i] || {};
      var source = (variant.from_traces || [])[i] || {};
      var copy = Object.assign({}, trace);
      Object.keys(target).forEach(function (path) {
        var now = getPath(copy, path);
        if (typeof now === "string" && source[path] && now.toLowerCase() === String(source[path]).toLowerCase()) {
          setPath(copy, path, target[path]);
        }
      });
      return copy;
    });
    return { layout: themed, data: themedData };
  }

  function num(value) {
    var n = typeof value === "number" ? value : parseFloat(value);
    return isFinite(n) ? n : null;
  }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      var val = attrs[key];
      if (key === "className") {
        node.className = val;
      } else if (key === "text") {
        node.textContent = val;
      } else if (key === "html") {
        node.innerHTML = val;
      } else if (key.slice(0, 2) === "on" && typeof val === "function") {
        node.addEventListener(key.slice(2), val);
      } else if (val !== null && val !== undefined && val !== false) {
        node.setAttribute(key, val === true ? "" : val);
      }
    });
    (children || []).forEach(function (child) {
      if (child) {
        node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
      }
    });
    return node;
  }

  function stripMarkup(text) {
    return String(text || "").replace(/<br\s*\/?>/gi, " ").replace(/<[^>]*>/g, "");
  }

  // Axis titles carry <sup>/<sub> markup (core.figure_layout.plotly_rich_scripts). A text
  // box shows them as Unicode scripts and turns them back into markup when saved, so an
  // edited title keeps its W g⁻¹ instead of collapsing to "W g−1".
  var SUP_CHARS = { "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "+": "⁺", "-": "⁻", "−": "⁻", "=": "⁼", "(": "⁽", ")": "⁾", "n": "ⁿ" };
  var SUB_CHARS = { "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄", "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉", "+": "₊", "-": "₋", "−": "₋", "=": "₌", "(": "₍", ")": "₎" };

  function scriptsToUnicode(text) {
    function convert(map) {
      return function (_, inner) {
        return inner.split("").map(function (ch) { return map[ch] || ch; }).join("");
      };
    }
    return String(text || "")
      .replace(/<sup>([^<]*)<\/sup>/gi, convert(SUP_CHARS))
      .replace(/<sub>([^<]*)<\/sub>/gi, convert(SUB_CHARS));
  }

  function unicodeToScripts(text) {
    var sup = {}, sub = {};
    Object.keys(SUP_CHARS).forEach(function (k) { if (k !== "-") { sup[SUP_CHARS[k]] = k; } });
    Object.keys(SUB_CHARS).forEach(function (k) { if (k !== "-") { sub[SUB_CHARS[k]] = k; } });
    return String(text || "")
      .replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ]+/g, function (run) {
        return "<sup>" + run.split("").map(function (ch) { return sup[ch] || ch; }).join("") + "</sup>";
      })
      .replace(/[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎]+/g, function (run) {
        return "<sub>" + run.split("").map(function (ch) { return sub[ch] || ch; }).join("") + "</sub>";
      });
  }

  function textWidth(text, size, family) {
    if (!measureCtx) {
      measureCtx = document.createElement("canvas").getContext("2d");
    }
    measureCtx.font = size + "px " + (family || "sans-serif");
    return measureCtx.measureText(stripMarkup(text)).width + 6;
  }

  function overlaps(a, b, pad) {
    pad = pad || 0;
    return !(a[2] + pad <= b[0] || b[2] + pad <= a[0] || a[3] + pad <= b[1] || b[3] + pad <= a[1]);
  }

  function inside(box, area) {
    return box[0] >= area[0] && box[1] >= area[1] && box[2] <= area[2] && box[3] <= area[3];
  }

  function isTypingTarget(target) {
    if (!target) {
      return false;
    }
    var tag = (target.tagName || "").toLowerCase();
    return tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
  }

  function hexColor(color, fallback) {
    var c = String(color || "").trim();
    if (/^#[0-9a-f]{6}$/i.test(c)) {
      return c;
    }
    if (/^#[0-9a-f]{3}$/i.test(c)) {
      return "#" + c.slice(1).split("").map(function (ch) { return ch + ch; }).join("");
    }
    var m = c.match(/rgba?\(([^)]+)\)/i);
    if (m) {
      var parts = m[1].split(",").map(function (p) { return Math.max(0, Math.min(255, parseInt(p, 10) || 0)); });
      return "#" + parts.slice(0, 3).map(function (p) { return ("0" + p.toString(16)).slice(-2); }).join("");
    }
    return fallback || "#1c1a1a";
  }

  function inkColor(gd) {
    var fl = gd._fullLayout || {};
    return hexColor((fl.font && fl.font.color) || "#1c1a1a");
  }

  // ------------------------------------------------------------- placement

  function Grid(w, h) {
    this.cols = Math.max(1, Math.ceil(w / CELL));
    this.rows = Math.max(1, Math.ceil(h / CELL));
    this.cells = new Uint8Array(this.cols * this.rows);
  }
  Grid.prototype.mark = function (x, y, weight) {
    var c = Math.floor(x / CELL);
    var r = Math.floor(y / CELL);
    if (c >= 0 && c < this.cols && r >= 0 && r < this.rows) {
      var i = r * this.cols + c;
      if (this.cells[i] < weight) {
        this.cells[i] = weight;
      }
    }
  };
  Grid.prototype.segment = function (x0, y0, x1, y1, weight) {
    var steps = Math.min(4000, Math.floor(Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0)) / (CELL * 0.7)) + 1);
    for (var k = 0; k <= steps; k++) {
      var t = k / steps;
      this.mark(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, weight);
    }
  };
  Grid.prototype.cost = function (box) {
    var c0 = Math.max(0, Math.floor(box[0] / CELL));
    var c1 = Math.min(this.cols - 1, Math.floor(box[2] / CELL));
    var r0 = Math.max(0, Math.floor(box[1] / CELL));
    var r1 = Math.min(this.rows - 1, Math.floor(box[3] / CELL));
    var hard = 0;
    var soft = 0;
    for (var r = r0; r <= r1; r++) {
      for (var c = c0; c <= c1; c++) {
        var v = this.cells[r * this.cols + c];
        if (v >= HARD) {
          hard++;
        } else if (v) {
          soft++;
        }
      }
    }
    return [hard, soft];
  };

  function candidates(w, h) {
    var gap = 8;
    var hw = w / 2;
    var hh = h / 2;
    var out = [
      [0, -(hh + gap)], [0, hh + gap],
      [hw + gap, -(hh + 2)], [-(hw + gap), -(hh + 2)],
      [hw + gap, hh + 2], [-(hw + gap), hh + 2],
    ];
    [18, 32, 48, 66].forEach(function (lift) {
      out.push([0, -(hh + gap + lift)]);
      out.push([hw + gap + lift * 0.5, -(hh + gap + lift * 0.6)]);
      out.push([-(hw + gap + lift * 0.5), -(hh + gap + lift * 0.6)]);
      out.push([0, hh + gap + lift]);
    });
    return out;
  }

  function hasExtraAxes(layout) {
    return Object.keys(layout || {}).some(function (key) {
      return /^(x|y)axis\d+$/.test(key);
    });
  }

  function mapper(axis, p0, span, flip) {
    var r = axis.range || [0, 1];
    var lo = num(r[0]);
    var hi = num(r[1]);
    return function (l) {
      if (l === null || lo === null || hi === null || hi === lo) {
        return null;
      }
      var frac = (l - lo) / (hi - lo);
      return p0 + (flip ? 1 - frac : frac) * span;
    };
  }

  function toLinear(axis, value) {
    if (value === null || value === undefined) {
      return null;
    }
    try {
      var l = axis.d2l ? axis.d2l(value) : num(value);
      return isFinite(l) ? l : null;
    } catch (err) {
      return null;
    }
  }

  function domBoxes(gd, selector) {
    var root = gd.getBoundingClientRect();
    var out = [];
    gd.querySelectorAll(selector).forEach(function (node) {
      var r = node.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        out.push({ node: node, box: [r.left - root.left, r.top - root.top, r.right - root.left, r.bottom - root.top] });
      }
    });
    return out;
  }

  function traceLabel(trace) {
    return (trace.meta && trace.meta.ms_run_label) || trace.name;
  }

  // Plotly wraps between legend entries, never within a filename. Keep
  // markup and entities intact, and prefer separators to breaking a word.
  function wrapRunLabel(label, limit, size, family) {
    if (!label || textWidth(label, size, family) <= limit) { return label; }
    var chars = label.match(/<[^>]+>|&[#\w]+;|./gsu);
    var lines = [];
    while (chars.length) {
      var line = "", split = 0, hyphen = 0, end = 0;
      while (end < chars.length) {
        var next = line + chars[end];
        if (end && textWidth(next, size, family) > limit) { break; }
        line = next;
        end++;
        if (/[ _]$/.test(line)) { split = end; }
        if (line.endsWith("-")) { hyphen = end; }
      }
      var count = end === chars.length ? end : (split > end / 2 ? split : (hyphen > end / 2 ? hyphen : end));
      lines.push(chars.splice(0, count).join(""));
    }
    return lines.join("<br>");
  }

  function fitRunLabels(gd) {
    var fl = gd._fullLayout;
    if (!fl || !fl.showlegend || !fl.legend) { return null; }
    if (!gd.data.some(function (t) { return t.meta && t.meta.ms_run_label; })) { return null; }
    var indexes = [], names = [];
    var font = fl.legend.font;
    var label = gd.querySelector(".legendtext");
    var family = label ? getComputedStyle(label).fontFamily : font.family;
    var limit = fl.width - (fl.legend.itemwidth || 30) - (fl.legend.indentation || 0) - 24;
    gd.data.forEach(function (trace, i) {
      if (!trace.meta || !trace.meta.ms_run_label) { return; }
      var name = wrapRunLabel(trace.meta.ms_run_label, limit, font.size, family);
      if (name !== trace.name) {
        names.push(name);
        indexes.push(i);
      }
    });
    return indexes.length ? window.Plotly.restyle(gd, { name: names }, indexes) : null;
  }

  // Export copies have no HTML caption. Make room for the same text in
  // Plotly itself so vector and raster downloads agree at the chosen size.
  function fitExportTitle(layout, width) {
    var meta = layout.meta && layout.meta.ms_layout;
    var title = layout.title;
    if (!meta || !title || !title.text) { return; }
    var pad = title.pad || {};
    var font = title.font || {};
    var size = font.size || 16;
    var lines = title.text.split(/<br\s*\/?>/i).map(function (line) {
      var sub = line.match(/font-size:\s*([\d.]+)px/);
      return wrapRunLabel(line, width - (pad.l || 0) - 8, sub ? Number(sub[1]) : size, font.family);
    });
    if (!lines.some(function (line) { return line.includes("<br>"); })) { return; }
    title.text = lines.join("<br>");
    title.pad = Object.assign({}, pad, { t: Math.max(pad.t || 0, Math.ceil(1.25 * size)) });
    meta.title_h = Math.ceil(16 + title.text.split("<br>").length * 1.3 * size);
  }

  // Compute the relayout update that lays out auto labels and guide captions.
  function computeLayout(gd, options) {
    var fl = gd._fullLayout;
    var layout = gd.layout || {};
    var meta = (layout.meta && layout.meta.ms_layout) || null;
    if (!fl || !fl.xaxis || !fl.yaxis || !meta || hasExtraAxes(layout)) {
      return null;
    }
    var hideLabels = !!(layout.meta && layout.meta.ms_studio && layout.meta.ms_studio.labels_hidden);
    var anns = layout.annotations || [];
    var fullAnns = fl.annotations || [];
    var family = (fl.font && fl.font.family) || "sans-serif";
    var W = fl.width;
    var H = fl.height;
    var margin = fl.margin || { l: 76, r: 28, t: 60, b: 60 };
    var xa = fl.xaxis;
    var ya = fl.yaxis;
    var update = {};

    // Guide captions: staggered rows in the band above the plot area.
    var rowH = meta.guide_row_h || 19;
    var plotW = W - margin.l - margin.r;
    var mapX = mapper(xa, margin.l, plotW, false);
    var guides = [];
    anns.forEach(function (a, i) {
      if (a && a.name === AUTO_GUIDE) {
        var px = mapX(num(a.x));
        guides.push({ i: i, a: a, px: px });
      }
    });
    guides.sort(function (p, q) { return (p.px || 0) - (q.px || 0); });
    var rows = [];
    guides.forEach(function (g) {
      var size = (g.a.font && g.a.font.size) || 11;
      var w = textWidth(g.a.text, size, family);
      if (g.px === null || g.px < margin.l - 1 || g.px > margin.l + plotW + 1) {
        update["annotations[" + g.i + "].visible"] = false;
        return;
      }
      var x0 = Math.min(Math.max(g.px - w / 2, 2), W - w - 2);
      var span = [x0, x0 + w];
      var rowIndex = -1;
      for (var r = 0; r < rows.length; r++) {
        var free = rows[r].every(function (s) { return span[1] + 6 <= s[0] || s[1] + 6 <= span[0]; });
        if (free) {
          rowIndex = r;
          break;
        }
      }
      if (rowIndex < 0) {
        if (rows.length >= 4) {
          update["annotations[" + g.i + "].visible"] = false;
          return;
        }
        rows.push([]);
        rowIndex = rows.length - 1;
      }
      rows[rowIndex].push(span);
      update["annotations[" + g.i + "].visible"] = true;
      update["annotations[" + g.i + "].xshift"] = x0 + w / 2 - g.px;
      update["annotations[" + g.i + "].yshift"] = 3 + rowIndex * rowH;
    });
    var titleH = meta.title_h || 40;
    if (options && options.titleHidden) {
      titleH = 40;
    }
    var top = titleH + (rows.length ? rows.length * rowH + 6 : 0) + 10;
    if (Math.abs(top - margin.t) > 0.5) {
      update["margin.t"] = top;
    }

    // Plot area for a given bottom margin, and the occupancy of everything drawn in it.
    var plotArea = function (bottom) {
      var plotH = H - top - bottom;
      var area = [margin.l, top, margin.l + plotW, top + plotH];
      var mapY = mapper(ya, top, plotH, true);
      var grid = new Grid(W, H);
      (gd._fullData || []).forEach(function (trace) {
        if (trace.visible !== true || (trace.xaxis || "x") !== "x" || (trace.yaxis || "y") !== "y") {
          return;
        }
        var xs = trace.x || [];
        var ys = trace.y || [];
        if (!xs.length || xs.length !== ys.length) {
          return;
        }
        var mode = String(trace.mode || "lines");
        var faint = (num(trace.opacity) !== null && trace.opacity < 0.5);
        var dash = trace.line && trace.line.dash;
        var weight = faint || dash === "dot" || dash === "dash" ? SOFT : HARD;
        var stride = Math.max(1, Math.floor(xs.length / 3000));
        var prev = null;
        for (var i = 0; i < xs.length; i += stride) {
          var px = mapX(toLinear(xa, xs[i]));
          var py = mapY(toLinear(ya, ys[i]));
          if (px === null || py === null || !isFinite(px) || !isFinite(py)) {
            prev = null;
            continue;
          }
          if (mode.indexOf("lines") >= 0 && prev) {
            grid.segment(prev[0], prev[1], px, py, weight);
          }
          if (mode.indexOf("markers") >= 0) {
            for (var dx = -CELL; dx <= CELL; dx += CELL) {
              for (var dy = -CELL; dy <= CELL; dy += CELL) {
                grid.mark(px + dx, py + dy, HARD);
              }
            }
          }
          prev = [px, py];
        }
      });
      (fl.shapes || []).forEach(function (shape) {
        if (shape.type === "line" && shape.xref === "x" && num(shape.x0) !== null && shape.x0 === shape.x1) {
          var px = mapX(toLinear(xa, shape.x0));
          if (px !== null) {
            grid.segment(px, area[1], px, area[3], SOFT);
          }
        }
      });
      return { area: area, mapY: mapY, grid: grid, plotH: plotH };
    };

    var studioMeta = (layout.meta && layout.meta.ms_studio) || {};
    var baseBottom = meta.base_bottom || 60;
    var belowExtra = meta.legend_below_extra || 30;
    // The second layout pass can measure how many rows Plotly actually drew.
    var below = fl.legend && fl.legend.orientation === "h" && fl.legend.yref === "container" && fl.legend.y === 0;
    if (below) {
      var legend = gd.querySelector(".legend");
      if (legend) {
        belowExtra = Math.max(belowExtra, Math.ceil(legend.getBoundingClientRect().height));
      }
    }
    var legendNames = (gd._fullData || []).filter(function (t) {
      return t.showlegend !== false && t.name && t.visible !== false;
    }).map(function (t) { return stripMarkup(t.name); });
    var legendFont = (fl.legend && fl.legend.font && fl.legend.font.size) || 11;
    var taken = [];
    var geo;
    if (!studioMeta.legend_manual && fl.showlegend !== false && legendNames.length >= 2 && meta.legend !== "none") {
      // Legend: the emptiest inside corner at the real size, else a row below the plot.
      geo = plotArea(baseBottom);
      var lw = Math.max.apply(null, legendNames.map(function (n) { return textWidth(n, legendFont, family); })) + 44;
      var lh = legendNames.length * (legendFont + 8) + 10;
      var inset = 8;
      var a0 = geo.area;
      var corners = [
        ["tr", a0[2] - inset - lw, a0[1] + inset],
        ["tl", a0[0] + inset, a0[1] + inset],
        ["br", a0[2] - inset - lw, a0[3] - inset - lh],
        ["bl", a0[0] + inset, a0[3] - inset - lh],
      ];
      var bestCorner = null;
      corners.forEach(function (c) {
        var box = [c[1], c[2], c[1] + lw, c[2] + lh];
        if (!inside(box, a0)) {
          return;
        }
        var cost = geo.grid.cost(box);
        if (cost[0]) {
          return;
        }
        if (!bestCorner || cost[1] < bestCorner.score) {
          bestCorner = { key: c[0], box: box, score: cost[1] };
        }
      });
      if (bestCorner) {
        var right = bestCorner.key.charAt(1) === "r";
        var topSide = bestCorner.key.charAt(0) === "t";
        var pw = a0[2] - a0[0];
        var ph = a0[3] - a0[1];
        Object.assign(update, {
          "legend.orientation": "v",
          "legend.xref": "paper",
          "legend.yref": "paper",
          "legend.x": right ? 1 - inset / pw : inset / pw,
          "legend.xanchor": right ? "right" : "left",
          "legend.y": topSide ? 1 - inset / ph : inset / ph,
          "legend.yanchor": topSide ? "top" : "bottom",
          "legend.borderwidth": 1,
          "margin.b": baseBottom,
        });
        taken.push(bestCorner.box);
      } else {
        // Center below-plot legends on the canvas, not the narrower axes:
        // the y-axis margin otherwise pushes long run names off the right edge.
        Object.assign(update, {
          "legend.orientation": "h",
          "legend.xref": "container",
          "legend.yref": "container",
          "legend.x": 0.5,
          "legend.xanchor": "center",
          "legend.y": 0,
          "legend.yanchor": "bottom",
          "legend.borderwidth": 0,
          "margin.b": baseBottom + belowExtra,
        });
        geo = plotArea(baseBottom + belowExtra);
      }
    } else {
      if (below && studioMeta.legend_manual) {
        update["margin.b"] = baseBottom + belowExtra;
      }
      geo = plotArea(update["margin.b"] || margin.b);
      // A legend the user placed is measured where it is drawn.
      if (fl.showlegend !== false) {
        var lb = domBoxes(gd, ".legend")[0];
        if (lb) {
          var shift = 0;
          var lg = fl.legend || {};
          if (lg.yref !== "container" && lg.yanchor === "top") {
            shift = top - margin.t;
          }
          taken.push([lb.box[0], lb.box[1] + shift, lb.box[2], lb.box[3] + shift]);
        }
      }
    }
    var area = geo.area;
    var mapY = geo.mapY;
    var grid = geo.grid;

    // Annotations the user owns are fixed obstacles.
    domBoxes(gd, ".annotation").forEach(function (item) {
      var idx = parseInt(item.node.getAttribute("data-index"), 10);
      var a = anns[idx];
      if (a && String(a.name || "").indexOf(USER_PREFIX) === 0 && a.visible !== false) {
        taken.push(item.box);
      }
    });

    var points = [];
    anns.forEach(function (a, i) {
      if (a && a.name === AUTO_LABEL) {
        points.push({ i: i, a: a, px: mapX(num(a.x)), py: mapY(num(a.y)) });
      }
    });
    var markerBoxes = points.filter(function (p) { return p.px !== null && p.py !== null; }).map(function (p) {
      return [p.px - 6, p.py - 6, p.px + 6, p.py + 6];
    });
    points.forEach(function (p) {
      var key = "annotations[" + p.i + "]";
      if (hideLabels || p.px === null || p.py === null || !inside([p.px, p.py, p.px, p.py], area)) {
        update[key + ".visible"] = false;
        return;
      }
      var size = (p.a.font && p.a.font.size) || 11;
      var w = textWidth(p.a.text, size, (p.a.font && p.a.font.family) || family);
      var h = size + 6;
      var best = null;
      candidates(w, h).forEach(function (off, order) {
        var cx = p.px + off[0];
        var cy = p.py + off[1];
        var box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2];
        if (!inside(box, area)) {
          return;
        }
        if (taken.some(function (t) { return overlaps(box, t, 2); })) {
          return;
        }
        if (markerBoxes.some(function (m) { return overlaps(box, m); })) {
          return;
        }
        var cost = grid.cost(box);
        if (cost[0]) {
          return;
        }
        var score = cost[1] * 4 + order * 1.5 + Math.hypot(off[0], off[1]) * 0.05;
        if (!best || score < best.score) {
          best = { score: score, off: off, box: box };
        }
      });
      if (!best) {
        update[key + ".visible"] = false;
        return;
      }
      taken.push(best.box);
      var far = Math.hypot(best.off[0], best.off[1]) > h / 2 + 12;
      var color = (p.a.font && p.a.font.color) || inkColor(gd);
      update[key + ".visible"] = true;
      update[key + ".ax"] = best.off[0];
      update[key + ".ay"] = best.off[1];
      update[key + ".arrowcolor"] = far ? color : "rgba(0,0,0,0)";
    });
    return update;
  }

  function readPath(obj, key) {
    var parts = key.replace(/\[(\d+)\]/g, ".$1").split(".");
    var cur = obj;
    for (var i = 0; i < parts.length; i++) {
      if (cur === null || cur === undefined) {
        return undefined;
      }
      cur = cur[parts[i]];
    }
    return cur;
  }

  // True when applying ``update`` would not change anything visible.
  function sameAsLayout(gd, update) {
    var layout = gd.layout || {};
    return Object.keys(update).every(function (key) {
      var cur = readPath(layout, key);
      if (cur === undefined && /\.visible$/.test(key)) {
        cur = true;
      }
      if (cur === undefined && /^legend\./.test(key)) {
        cur = readPath(gd._fullLayout || {}, key);
      }
      var next = update[key];
      if (typeof cur === "number" && typeof next === "number") {
        return Math.abs(cur - next) < 0.5 || (Math.abs(next) < 2 && Math.abs(cur - next) < 0.002);
      }
      return cur === next;
    });
  }

  // ----------------------------------------------------------------- studio

  function Studio(gd) {
    this.gd = gd;
    this.hist = [];
    this.redo = [];
    this.base = null;
    this.sig = "";
    this.suppress = 0;
    this.tool = "zoom";
    this.selected = null;
    this.layoutBusy = null;
    this.size = [0, 0];
    this.config = clone(gd._context && {
      edits: gd._context.edits,
      toImageButtonOptions: gd._context.toImageButtonOptions,
    }) || {};
    this.mount();
    this.listen();
  }

  Studio.prototype.quiet = function (promise) {
    var self = this;
    self.suppress++;
    return Promise.resolve(promise).then(
      function (v) { self.suppress--; return v; },
      function (e) { self.suppress--; throw e; }
    );
  };

  Studio.prototype.relayoutQuiet = function (update) {
    if (!update || !Object.keys(update).length) {
      return Promise.resolve();
    }
    return this.quiet(window.Plotly.relayout(this.gd, update));
  };

  Studio.prototype.signature = function () {
    var data = this.gd.data || [];
    return data.map(function (t) {
      var x = t.x || [];
      return [traceLabel(t) || "", x.length, x[0], x[x.length - 1]].join("|");
    }).join(";");
  };

  // Lay labels out at the real size; resolves once Plotly has applied it.
  Studio.prototype.autoLayout = function () {
    var self = this;
    var run = async function () {
      var update = null;
      try {
        var fit = fitRunLabels(self.gd);
        if (fit) { await self.quiet(fit); }
        update = computeLayout(self.gd, {});
      } catch (err) {
        update = null;
      }
      if (!update || sameAsLayout(self.gd, update)) {
        return Promise.resolve();
      }
      return self.relayoutQuiet(update).then(function () {
        // Let Dash finish applying the first relayout before measuring the
        // wrapped legend, or it can restore the old margin over the new one.
        return new Promise(window.requestAnimationFrame);
      }).then(function () {
        if (!self.gd.isConnected || !self.gd._fullLayout) { return null; }
        var again = computeLayout(self.gd, {});
        if (again && !sameAsLayout(self.gd, again)) {
          return self.relayoutQuiet(again);
        }
        return null;
      });
    };
    self.layoutBusy = (self.layoutBusy || Promise.resolve()).then(run, run);
    return self.layoutBusy;
  };

  Studio.prototype.snapshot = function () {
    var layout = this.gd.layout || {};
    var lay = {};
    SNAPSHOT_KEYS.forEach(function (key) {
      lay[key] = layout[key] === undefined ? null : clone(layout[key]);
    });
    if (lay.meta) {
      // The recorded view size is bookkeeping for the server render, not an edit.
      delete lay.meta.ms_view;
    }
    var styles = (this.gd.data || []).map(function (t) {
      var marker = t.marker || {};
      return {
        visible: t.visible === undefined ? true : t.visible,
        name: t.name === undefined ? null : t.name,
        opacity: t.opacity === undefined ? null : t.opacity,
        mode: t.mode === undefined ? null : t.mode,
        line: t.line ? clone(t.line) : null,
        marker: {
          size: marker.size === undefined ? null : clone(marker.size),
          color: typeof marker.color === "string" ? marker.color : null,
          symbol: marker.symbol === undefined ? null : clone(marker.symbol),
        },
      };
    });
    return { layout: lay, styles: styles };
  };

  Studio.prototype.apply = function (snap) {
    var self = this;
    var gd = self.gd;
    var data = (gd.data || []).map(function (t, i) {
      var s = snap.styles[i];
      if (!s) {
        return t;
      }
      var n = Object.assign({}, t);
      n.visible = s.visible;
      ["name", "opacity", "mode"].forEach(function (k) {
        if (s[k] === null) {
          delete n[k];
        } else {
          n[k] = s[k];
        }
      });
      if (s.line) {
        n.line = clone(s.line);
      } else {
        delete n.line;
      }
      n.marker = Object.assign({}, t.marker || {});
      ["size", "color", "symbol"].forEach(function (k) {
        if (s.marker[k] !== null) {
          n.marker[k] = clone(s.marker[k]);
        }
      });
      return n;
    });
    var layout = Object.assign({}, gd.layout);
    var view = gd.layout.meta && gd.layout.meta.ms_view;
    Object.keys(snap.layout).forEach(function (key) {
      if (snap.layout[key] === null) {
        delete layout[key];
      } else {
        layout[key] = clone(snap.layout[key]);
      }
    });
    if (view) {
      layout.meta = Object.assign({}, layout.meta || {}, { ms_view: view });
    }
    return self.quiet(window.Plotly.react(gd, data, layout, gd._context)).then(function () {
      self.sig = self.signature();
      // History can have been recorded before a screen rotation.
      return self.autoLayout();
    }).then(function () {
      self.refreshPanel();
      self.sync();
    });
  };

  Studio.prototype.record = function () {
    var self = this;
    clearTimeout(self.recordTimer);
    self.recordTimer = setTimeout(function () {
      Promise.resolve(self.layoutBusy).then(function () {
        var snap = self.snapshot();
        var top = self.hist[self.hist.length - 1];
        if (top && JSON.stringify(top) === JSON.stringify(snap)) {
          return;
        }
        self.hist.push(snap);
        if (self.hist.length > HISTORY_LIMIT) {
          self.hist.shift();
        }
        self.redo = [];
        self.updateButtons();
        self.refreshPanel();
        self.sync();
      });
    }, 180);
  };

  Studio.prototype.undo = function () {
    if (this.hist.length < 2) {
      return;
    }
    this.redo.push(this.hist.pop());
    this.updateButtons();
    this.apply(this.hist[this.hist.length - 1]);
  };

  Studio.prototype.redoStep = function () {
    if (!this.redo.length) {
      return;
    }
    var snap = this.redo.pop();
    this.hist.push(snap);
    this.updateButtons();
    this.apply(snap);
  };

  Studio.prototype.resetAll = function () {
    if (!this.base) {
      return;
    }
    var self = this;
    self.apply(self.base).then(function () {
      self.hist.push(clone(self.base));
      self.redo = [];
      self.updateButtons();
    });
  };

  // Write the current figure back into the Dash component so server-side
  // snapshot/report capture renders what the user sees.
  Studio.prototype.sync = function () {
    var self = this;
    clearTimeout(self.syncTimer);
    self.syncTimer = setTimeout(function () {
      var host = self.gd.closest(".dash-graph");
      var rawId = host && host.id;
      var dc = window.dash_clientside;
      // A pending timer from an unmounted plot must not clear its replacement.
      if (!rawId || !host.isConnected || !self.gd.data || !dc || typeof dc.set_props !== "function") {
        return;
      }
      var id = rawId;
      if (rawId.charAt(0) === "{") {
        try {
          id = JSON.parse(rawId);
        } catch (err) {
          id = rawId;
        }
      }
      var fl = self.gd._fullLayout || {};
      var layout = clone(self.gd.layout || {});
      layout.meta = Object.assign({}, layout.meta || {}, {
        ms_view: { width: Math.round(fl.width || 0), height: Math.round(fl.height || 0) },
      });
      self.syncing = true;
      try {
        dc.set_props(id, { figure: { data: self.gd.data, layout: layout } });
      } catch (err) {
        /* the graph may have been replaced meanwhile */
      }
      setTimeout(function () { self.syncing = false; }, 0);
    }, 60);
  };

  // ------------------------------------------------------------- listening

  Studio.prototype.listen = function () {
    var self = this;
    var gd = self.gd;

    gd.on("plotly_afterplot", function () {
      self.ensureMounted();
      // The DOM resizes before Plotly replaces _fullLayout. Use the completed
      // draw, not a timer racing Plotly's own debounced resize.
      var size = [Math.round(gd._fullLayout.width), Math.round(gd._fullLayout.height)];
      var resized = size[0] !== self.size[0] || size[1] !== self.size[1];
      self.size = size;
      var sig = self.signature();
      if (sig !== self.sig) {
        // A new figure from the server: fresh history and a fresh layout pass.
        self.sig = sig;
        self.hist = [];
        self.redo = [];
        self.selected = null;
        self.closePopover();
        self.autoLayout().then(function () {
          self.base = self.snapshot();
          self.hist = [clone(self.base)];
          self.updateButtons();
          self.refreshPanel();
          self.sync();
        });
      } else if (resized) {
        self.autoLayout().then(function () { self.sync(); });
      }
      self.positionOverlay();
    });

    gd.on("plotly_relayout", function (ev) {
      if (self.suppress > 0 || !ev) {
        return;
      }
      var keys = Object.keys(ev);
      if (keys.length === 1 && keys[0] === "autosize") {
        return;  // A window resize is not an undoable user edit.
      }
      var relabel = {};
      keys.forEach(function (key) {
        // A dragged auto label or caption now belongs to the user: freeze it.
        var m = key.match(/^annotations\[(\d+)\]\.(x|y|ax|ay|xshift|yshift)$/);
        if (m) {
          var ann = (gd.layout.annotations || [])[+m[1]];
          if (ann && ann.name === AUTO_LABEL) {
            relabel["annotations[" + m[1] + "].name"] = "ms-user-label";
          } else if (ann && ann.name === AUTO_GUIDE) {
            relabel["annotations[" + m[1] + "].name"] = "ms-user-guide";
          }
        }
      });
      if (keys.some(function (k) { return /^legend\.(x|y)$/.test(k); })) {
        // A legend dragged by hand stays where it was put.
        var meta = Object.assign({}, gd.layout.meta || {});
        meta.ms_studio = Object.assign({}, meta.ms_studio || {}, { legend_manual: true });
        relabel.meta = meta;
      }
      var chain = self.relayoutQuiet(relabel);
      var viewChanged = keys.some(function (key) {
        return /^(xaxis|yaxis)\.(range|autorange|type)/.test(key) || /^(legend|margin|font|xaxis\.tickfont|yaxis\.tickfont)/.test(key) || key === "showlegend";
      });
      if (keys.some(function (k) { return k.indexOf("shapes") === 0; }) && /^draw/.test(String(gd._fullLayout.dragmode))) {
        // A finished line/box drawing: go back to zoom like Origin does.
        chain = chain.then(function () { return self.setTool("zoom"); });
      }
      chain.then(function () {
        if (viewChanged) {
          return self.autoLayout();
        }
        return null;
      }).then(function () { self.record(); });
    });

    gd.on("plotly_restyle", function () {
      if (self.suppress > 0) {
        return;
      }
      self.autoLayout().then(function () { self.record(); });
    });

    gd.on("plotly_clickannotation", function (ev) {
      if (!ev || self.tool === "text" || self.tool === "arrow") {
        return;
      }
      self.selectAnnotation(ev.index, ev.event);
    });

    gd.addEventListener("pointerenter", function () { activeStudio = self; });
    gd.addEventListener("pointerdown", function () { activeStudio = self; });
  };

  // --------------------------------------------------------------- toolbar

  var ICONS = {
    zoom: '<path d="M10 4a6 6 0 1 1 0 12a6 6 0 0 1 0-12zM20 20l-5.6-5.6M8 10h4M10 8v4"/>',
    pan: '<path d="M12 3v18M3 12h18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3"/>',
    home: '<path d="M4 11l8-7l8 7M6 9.5V20h12V9.5"/>',
    undo: '<path d="M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3"/>',
    redo: '<path d="M15 14l5-5l-5-5M20 9H10a6 6 0 0 0 0 12h3"/>',
    text: '<path d="M5 6V4h14v2M12 4v16M9 20h6"/>',
    arrow: '<path d="M5 19L19 5M10 5h9v9"/>',
    line: '<path d="M5 19L19 5"/><circle cx="5" cy="19" r="1.6"/><circle cx="19" cy="5" r="1.6"/>',
    rect: '<rect x="4" y="6" width="16" height="12" rx="1"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>',
    format: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    export: '<path d="M12 4v11M7 10l5 5l5-5M5 20h14"/>',
    reset: '<path d="M4 12a8 8 0 1 0 2.3-5.6M4 4v4h4"/>',
  };

  function icon(name) {
    return '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + "</svg>";
  }

  Studio.prototype.mount = function () {
    var self = this;
    var gd = self.gd;
    if (window.getComputedStyle(gd).position === "static") {
      gd.style.position = "relative";
    }
    var btn = function (name, label, onClick, extra) {
      var node = el("button", {
        type: "button",
        className: "ms-studio__btn" + (extra ? " " + extra : ""),
        title: label,
        "aria-label": label,
        "data-tool": name,
        html: icon(name),
      });
      node.addEventListener("click", function (ev) {
        ev.preventDefault();
        ev.stopPropagation();
        activeStudio = self;
        onClick(ev);
      });
      return node;
    };
    var sep = function () { return el("span", { className: "ms-studio__sep", "aria-hidden": "true" }); };
    self.buttons = {
      zoom: btn("zoom", "Zoom (drag a box; double-click resets)", function () { self.setTool("zoom"); }),
      pan: btn("pan", "Pan", function () { self.setTool("pan"); }),
      home: btn("home", "Reset view", function () { self.resetView(); }),
      undo: btn("undo", "Undo (Ctrl+Z)", function () { self.undo(); }),
      redo: btn("redo", "Redo (Ctrl+Y)", function () { self.redoStep(); }),
      text: btn("text", "Add text (click on the plot)", function () { self.setTool(self.tool === "text" ? "zoom" : "text"); }),
      arrow: btn("arrow", "Draw arrow (drag from tail to head)", function () { self.setTool(self.tool === "arrow" ? "zoom" : "arrow"); }),
      line: btn("line", "Draw line", function () { self.setTool(self.tool === "line" ? "zoom" : "line"); }),
      rect: btn("rect", "Draw box", function () { self.setTool(self.tool === "rect" ? "zoom" : "rect"); }),
      trash: btn("trash", "Delete selected item (Del)", function () { self.deleteSelected(); }),
      format: btn("format", "Format plot", function () { self.togglePanel(); }),
      export: btn("export", "Export image", function () { self.toggleExport(); }),
    };
    var b = self.buttons;
    self.toolbar = el("div", { className: "ms-studio", role: "toolbar", "aria-label": "Plot tools" }, [
      b.zoom, b.pan, b.home, sep(), b.undo, b.redo, sep(), b.text, b.arrow, b.line, b.rect, b.trash, sep(), b.format, b.export,
    ]);
    self.toolbar.addEventListener("pointerdown", function (ev) { ev.stopPropagation(); });
    self.overlay = el("div", { className: "ms-studio-overlay", hidden: true });
    self.overlaySvg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    self.overlaySvg.setAttribute("class", "ms-studio-overlay__svg");
    self.overlay.appendChild(self.overlaySvg);
    self.bindOverlay();
    self.ensureMounted();
    self.updateButtons();
  };

  Studio.prototype.ensureMounted = function () {
    var gd = this.gd;
    [this.toolbar, this.overlay, this.panel, this.exportBox, this.popover].forEach(function (node) {
      if (node && !gd.contains(node)) {
        gd.appendChild(node);
      }
    });
    this.fitTitle();
  };

  // SVG titles cannot wrap. Only replace an overflowing screen title; keep
  // the authored rich text intact for Plotly, the editor and image exports.
  Studio.prototype.fitTitle = function () {
    var gd = this.gd;
    var host = gd.closest(".ms-figure-host .ms-result-graph");
    if (!host) { return; }
    var title = gd.querySelector(".gtitle");
    if (!title || title.getBoundingClientRect().right <= gd.getBoundingClientRect().right - 4) {
      if (this.caption) {
        this.caption.remove();
        this.caption = null;
        host.style.removeProperty("--ms-title-extra");
      }
      return;
    }
    if (!this.caption || !gd.contains(this.caption)) {
      this.caption = el("div", { className: "ms-studio-caption" });
      gd.appendChild(this.caption);
    }
    var text = scriptsToUnicode(gd._fullLayout.title.text).split(/<br\s*\/?>/i).map(stripMarkup).join("\n");
    if (this.caption.textContent !== text) { this.caption.textContent = text; }
    var meta = gd.layout.meta && gd.layout.meta.ms_layout;
    var extra = Math.max(0, this.caption.offsetHeight + 4 - ((meta && meta.title_h) || 40));
    host.style.setProperty("--ms-title-extra", extra + "px");
  };

  Studio.prototype.updateButtons = function () {
    var b = this.buttons;
    if (!b) {
      return;
    }
    b.undo.disabled = this.hist.length < 2;
    b.redo.disabled = !this.redo.length;
    var hasSelection = !!this.selected || this.activeShapeIndex() !== null;
    b.trash.disabled = !hasSelection;
    var tool = this.tool;
    ["zoom", "pan", "text", "arrow", "line", "rect"].forEach(function (name) {
      b[name].classList.toggle("is-active", tool === name);
      b[name].setAttribute("aria-pressed", tool === name ? "true" : "false");
    });
    b.format.classList.toggle("is-active", !!(this.panel && !this.panel.hidden));
    b.export.classList.toggle("is-active", !!(this.exportBox && !this.exportBox.hidden));
  };

  Studio.prototype.setTool = function (tool) {
    var self = this;
    self.tool = tool;
    self.overlay.hidden = !(tool === "text" || tool === "arrow");
    self.positionOverlay();
    self.updateButtons();
    var ink = inkColor(self.gd);
    var dragmode = { zoom: "zoom", pan: "pan", line: "drawline", rect: "drawrect" }[tool] || "zoom";
    var update = { dragmode: dragmode };
    if (tool === "line" || tool === "rect") {
      update.newshape = {
        line: { color: ink, width: 1.5, dash: "solid" },
        fillcolor: "rgba(0,0,0,0)",
        opacity: 1,
        layer: "above",
      };
    }
    return self.relayoutQuiet(update);
  };

  Studio.prototype.resetView = function () {
    var base = this.base && this.base.layout;
    if (!base || !base.xaxis || !base.yaxis) {
      return window.Plotly.relayout(this.gd, { "xaxis.autorange": true, "yaxis.autorange": true });
    }
    var update = {};
    ["xaxis", "yaxis"].forEach(function (ax) {
      if (base[ax].range) {
        update[ax + ".range"] = clone(base[ax].range);
      } else {
        update[ax + ".autorange"] = true;
      }
    });
    return window.Plotly.relayout(this.gd, update);
  };

  // --------------------------------------------------- text & arrow tools

  Studio.prototype.positionOverlay = function () {
    var fl = this.gd._fullLayout;
    if (!fl || !fl._size || !this.overlay) {
      return;
    }
    var s = fl._size;
    Object.assign(this.overlay.style, {
      left: s.l + "px",
      top: s.t + "px",
      width: s.w + "px",
      height: s.h + "px",
    });
  };

  Studio.prototype.toData = function (ev) {
    var fl = this.gd._fullLayout;
    var rect = this.overlay.getBoundingClientRect();
    var px = ev.clientX - rect.left;
    var py = ev.clientY - rect.top;
    return { px: px, py: py, x: fl.xaxis.p2l(px), y: fl.yaxis.p2l(py) };
  };

  Studio.prototype.bindOverlay = function () {
    var self = this;
    var start = null;
    var line = null;
    // Text is placed on click (after pointerup) so the new input keeps focus.
    self.overlay.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      if (self.tool === "text") {
        self.promptText(self.toData(ev));
      }
    });
    self.overlay.addEventListener("pointerdown", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      if (self.tool === "arrow") {
        start = self.toData(ev);
        self.overlay.setPointerCapture(ev.pointerId);
        line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        line.setAttribute("x1", start.px);
        line.setAttribute("y1", start.py);
        line.setAttribute("x2", start.px);
        line.setAttribute("y2", start.py);
        line.setAttribute("stroke", inkColor(self.gd));
        line.setAttribute("stroke-width", "1.5");
        self.overlaySvg.appendChild(line);
      }
    });
    self.overlay.addEventListener("pointermove", function (ev) {
      if (start && line) {
        var p = self.toData(ev);
        line.setAttribute("x2", p.px);
        line.setAttribute("y2", p.py);
      }
    });
    self.overlay.addEventListener("pointerup", function (ev) {
      if (!start) {
        return;
      }
      var end = self.toData(ev);
      if (line) {
        line.remove();
        line = null;
      }
      var tail = start;
      start = null;
      if (Math.hypot(end.px - tail.px, end.py - tail.py) < 8) {
        return;
      }
      var anns = (self.gd.layout.annotations || []).slice();
      anns.push({
        name: "ms-user-arrow",
        x: end.x,
        y: end.y,
        xref: "x",
        yref: "y",
        ax: tail.x,
        ay: tail.y,
        axref: "x",
        ayref: "y",
        text: "",
        showarrow: true,
        arrowhead: 2,
        arrowsize: 1.1,
        arrowwidth: 1.4,
        arrowcolor: inkColor(self.gd),
        standoff: 0,
      });
      window.Plotly.relayout(self.gd, { annotations: anns }).then(function () {
        self.setTool("zoom");
      });
    });
  };

  Studio.prototype.promptText = function (at, existingIndex) {
    var self = this;
    self.closeInlineInput();
    var fl = self.gd._fullLayout;
    var input = el("input", {
      type: "text",
      className: "ms-studio-input",
      placeholder: "Type text, Enter to place",
      "aria-label": "Annotation text",
    });
    var left = (fl._size.l + at.px);
    var top = (fl._size.t + at.py);
    Object.assign(input.style, { left: left + "px", top: top + "px" });
    self.inlineInput = input;
    self.gd.appendChild(input);
    input.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
    input.focus();
    var done = false;
    var commit = function () {
      if (done) {
        return;
      }
      done = true;
      var text = input.value.trim();
      self.closeInlineInput();
      if (!text) {
        return;
      }
      var anns = (self.gd.layout.annotations || []).slice();
      anns.push({
        name: "ms-user-text",
        x: at.x,
        y: at.y,
        xref: "x",
        yref: "y",
        text: text.replace(/</g, "&lt;"),
        showarrow: false,
        xanchor: "left",
        yanchor: "middle",
        font: { size: 12, color: inkColor(self.gd), family: (fl.font && fl.font.family) || undefined },
        bgcolor: "rgba(0,0,0,0)",
      });
      window.Plotly.relayout(self.gd, { annotations: anns }).then(function () {
        self.setTool("zoom");
      });
    };
    input.addEventListener("keydown", function (ev) {
      ev.stopPropagation();
      if (ev.key === "Enter") {
        commit();
      } else if (ev.key === "Escape") {
        done = true;
        self.closeInlineInput();
      }
    });
    input.addEventListener("blur", commit);
  };

  Studio.prototype.closeInlineInput = function () {
    if (this.inlineInput) {
      this.inlineInput.remove();
      this.inlineInput = null;
    }
  };

  // ------------------------------------------- selection, popover, delete

  Studio.prototype.activeShapeIndex = function () {
    var fl = this.gd._fullLayout;
    var idx = fl && fl._activeShapeIndex;
    return typeof idx === "number" && idx >= 0 ? idx : null;
  };

  Studio.prototype.selectAnnotation = function (index, ev) {
    var ann = (this.gd.layout.annotations || [])[index];
    if (!ann) {
      return;
    }
    this.selected = { type: "annotation", index: index };
    this.updateButtons();
    this.openPopover(index, ev);
  };

  Studio.prototype.deleteSelected = function () {
    var self = this;
    var gd = self.gd;
    if (self.selected && self.selected.type === "annotation") {
      var anns = (gd.layout.annotations || []).filter(function (_a, i) { return i !== self.selected.index; });
      self.selected = null;
      self.closePopover();
      self.updateButtons();
      return window.Plotly.relayout(gd, { annotations: anns });
    }
    var shapeIndex = self.activeShapeIndex();
    if (shapeIndex !== null) {
      var shapes = (gd.layout.shapes || []).filter(function (_s, i) { return i !== shapeIndex; });
      return window.Plotly.relayout(gd, { shapes: shapes }).then(function () { self.updateButtons(); });
    }
    return Promise.resolve();
  };

  Studio.prototype.closePopover = function () {
    if (this.popover) {
      this.popover.remove();
      this.popover = null;
    }
  };

  Studio.prototype.openPopover = function (index, ev) {
    var self = this;
    var gd = self.gd;
    self.closePopover();
    var ann = (gd.layout.annotations || [])[index];
    var key = "annotations[" + index + "]";
    var font = ann.font || {};
    var isArrow = !!ann.showarrow && ann.axref === "x";
    var set = function (prop, value) {
      var update = {};
      update[key + "." + prop] = value;
      if (String(ann.name || "").indexOf(USER_PREFIX) !== 0) {
        update[key + ".name"] = ann.name === AUTO_GUIDE ? "ms-user-guide" : "ms-user-label";
      }
      return window.Plotly.relayout(gd, update).then(function () {
        ann = (gd.layout.annotations || [])[index] || ann;
      });
    };
    var textInput = el("input", { type: "text", value: stripMarkup(ann.text || ""), "aria-label": "Text" });
    textInput.addEventListener("change", function () { set("text", textInput.value.replace(/</g, "&lt;")); });
    var sizeInput = el("input", { type: "number", min: "6", max: "40", step: "1", value: String(font.size || 11), "aria-label": "Font size" });
    sizeInput.addEventListener("change", function () { set("font.size", num(sizeInput.value) || 11); });
    var colorInput = el("input", { type: "color", value: hexColor(isArrow ? ann.arrowcolor : font.color, inkColor(gd)), "aria-label": "Color" });
    colorInput.addEventListener("change", function () {
      if (isArrow) {
        var update = {};
        update[key + ".arrowcolor"] = colorInput.value;
        update[key + ".font.color"] = colorInput.value;
        window.Plotly.relayout(gd, update);
      } else {
        set("font.color", colorInput.value);
      }
    });
    var boldInput = el("input", { type: "checkbox", "aria-label": "Bold" });
    boldInput.checked = /^<b>.*<\/b>$/.test(String(ann.text || ""));
    boldInput.addEventListener("change", function () {
      var plain = String(ann.text || "").replace(/^<b>(.*)<\/b>$/, "$1");
      set("text", boldInput.checked ? "<b>" + plain + "</b>" : plain);
    });
    var rows = [
      el("label", {}, ["Text", textInput]),
      el("div", { className: "ms-studio-row" }, [
        el("label", {}, ["Size", sizeInput]),
        el("label", {}, ["Color", colorInput]),
        el("label", { className: "ms-studio-check" }, [boldInput, "Bold"]),
      ]),
    ];
    if (isArrow || ann.showarrow) {
      var head = el("select", { "aria-label": "Arrow head" }, [
        el("option", { value: "0", text: "None" }),
        el("option", { value: "1", text: "Open" }),
        el("option", { value: "2", text: "Filled" }),
        el("option", { value: "6", text: "Dot" }),
      ]);
      head.value = String(ann.arrowhead || 0);
      head.addEventListener("change", function () { set("arrowhead", parseInt(head.value, 10)); });
      var width = el("input", { type: "number", min: "0.5", max: "6", step: "0.5", value: String(ann.arrowwidth || 1.4), "aria-label": "Arrow width" });
      width.addEventListener("change", function () { set("arrowwidth", num(width.value) || 1.4); });
      rows.push(el("div", { className: "ms-studio-row" }, [
        el("label", {}, ["Head", head]),
        el("label", {}, ["Width", width]),
      ]));
    }
    var del = el("button", { type: "button", className: "ms-studio-danger", text: "Delete" });
    del.addEventListener("click", function () { self.deleteSelected(); });
    var close = el("button", { type: "button", className: "ms-studio-plain", text: "Done" });
    close.addEventListener("click", function () {
      self.selected = null;
      self.closePopover();
      self.updateButtons();
    });
    rows.push(el("div", { className: "ms-studio-row ms-studio-row--end" }, [del, close]));
    var pop = el("div", { className: "ms-studio-popover", role: "dialog", "aria-label": "Edit annotation" }, rows);
    pop.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
    pop.addEventListener("keydown", function (e) { e.stopPropagation(); });
    var root = gd.getBoundingClientRect();
    var x = ev ? ev.clientX - root.left : 80;
    var y = ev ? ev.clientY - root.top : 80;
    gd.appendChild(pop);
    var pw = pop.offsetWidth || 240;
    var ph = pop.offsetHeight || 150;
    Object.assign(pop.style, {
      left: Math.max(6, Math.min(x + 12, root.width - pw - 6)) + "px",
      top: Math.max(40, Math.min(y + 12, root.height - ph - 6)) + "px",
    });
    self.popover = pop;
  };

  // ---------------------------------------------------------- format panel

  Studio.prototype.togglePanel = function () {
    if (this.exportBox && !this.exportBox.hidden) {
      this.exportBox.hidden = true;
    }
    if (!this.panel) {
      this.panel = el("div", { className: "ms-studio-panel", role: "dialog", "aria-label": "Format plot", hidden: true });
      this.panel.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
      this.panel.addEventListener("keydown", function (e) { e.stopPropagation(); });
      this.gd.appendChild(this.panel);
    }
    this.panel.hidden = !this.panel.hidden;
    this.refreshPanel(true);
    this.updateButtons();
  };

  Studio.prototype.refreshPanel = function (force) {
    if (!this.panel || this.panel.hidden) {
      return;
    }
    var focused = this.panel.contains(document.activeElement);
    if (focused && !force) {
      return;
    }
    var scroll = this.panel.scrollTop;
    this.panel.innerHTML = "";
    this.buildPanel(this.panel);
    this.panel.scrollTop = scroll;
  };

  function axisFrame(axis) {
    if (!axis || axis.showline === false) {
      return "none";
    }
    return axis.mirror ? "box" : "l";
  }

  Studio.prototype.buildPanel = function (panel) {
    var self = this;
    var gd = self.gd;
    var L = gd.layout;
    var fl = gd._fullLayout;
    var relayout = function (update) { return window.Plotly.relayout(gd, update); };
    var section = function (title, children) {
      return el("section", { className: "ms-studio-section" }, [el("h6", { text: title })].concat(children));
    };
    var field = function (label, input) { return el("label", {}, [label, input]); };
    var select = function (options, value, onChange, aria) {
      var s = el("select", { "aria-label": aria });
      options.forEach(function (o) { s.appendChild(el("option", { value: o[0], text: o[1] })); });
      s.value = value;
      s.addEventListener("change", function () { onChange(s.value); });
      return s;
    };
    var check = function (label, checked, onChange) {
      var c = el("input", { type: "checkbox" });
      c.checked = !!checked;
      c.addEventListener("change", function () { onChange(c.checked); });
      return el("label", { className: "ms-studio-check" }, [c, label]);
    };
    var numberInput = function (value, onChange, attrs) {
      var n = el("input", Object.assign({ type: "number", value: value === null || value === undefined ? "" : String(value) }, attrs || {}));
      n.addEventListener("change", function () { onChange(num(n.value)); });
      return n;
    };

    var head = el("div", { className: "ms-studio-panel__head" }, [
      el("strong", { text: "Format plot" }),
      el("button", { type: "button", className: "ms-studio-plain", text: "Close", onclick: function () { self.togglePanel(); } }),
    ]);
    panel.appendChild(head);

    // Axes
    var axisBlock = function (name, label) {
      var full = fl[name] || {};
      var user = L[name] || {};
      var rng = full.range || [null, null];
      var isLog = full.type === "log";
      var show = function (v) { return v === null ? "" : +(isLog ? Math.pow(10, v) : v).toPrecision(6); };
      var lo = numberInput(show(num(rng[0])), function () {}, { "aria-label": label + " from", step: "any" });
      var hi = numberInput(show(num(rng[1])), function () {}, { "aria-label": label + " to", step: "any" });
      var applyRange = function () {
        var a = num(lo.value);
        var b = num(hi.value);
        if (a === null || b === null || a === b) {
          return;
        }
        if (isLog) {
          if (a <= 0 || b <= 0) {
            return;
          }
          a = Math.log10(a);
          b = Math.log10(b);
        }
        var update = {};
        update[name + ".range"] = [a, b];
        relayout(update);
      };
      lo.addEventListener("change", applyRange);
      hi.addEventListener("change", applyRange);
      var titleText = (user.title && (user.title.text !== undefined ? user.title.text : user.title)) || "";
      var titleInput = el("input", { type: "text", value: stripMarkup(scriptsToUnicode(typeof titleText === "string" ? titleText : "")), "aria-label": label + " title" });
      titleInput.addEventListener("change", function () {
        var update = {};
        update[name + ".title.text"] = unicodeToScripts(titleInput.value);
        relayout(update);
      });
      return section(label, [
        field("Title", titleInput),
        el("div", { className: "ms-studio-row" }, [field("From", lo), field("To", hi)]),
        el("div", { className: "ms-studio-row" }, [
          el("button", {
            type: "button", className: "ms-studio-plain", text: "Auto range",
            onclick: function () { var u = {}; u[name + ".autorange"] = true; relayout(u); },
          }),
          el("button", {
            type: "button", className: "ms-studio-plain", text: "Flip",
            onclick: function () {
              var r = (gd._fullLayout[name] || {}).range;
              if (r) { var u = {}; u[name + ".range"] = [r[1], r[0]]; relayout(u); }
            },
          }),
        ]),
        el("div", { className: "ms-studio-row" }, [
          check("Log scale", isLog, function (on) { self.setLogAxis(name, on); }),
          check("Grid", full.showgrid !== false, function (on) { var u = {}; u[name + ".showgrid"] = on; relayout(u); }),
        ]),
      ]);
    };
    panel.appendChild(axisBlock("xaxis", "X axis"));
    panel.appendChild(axisBlock("yaxis", "Y axis"));

    // Frame & ticks
    var x = fl.xaxis || {};
    panel.appendChild(section("Frame & ticks", [
      el("div", { className: "ms-studio-row" }, [
        field("Frame", select([["box", "Box"], ["l", "L-shape"], ["none", "None"]], axisFrame(x), function (v) {
          relayout({
            "xaxis.showline": v !== "none", "yaxis.showline": v !== "none",
            "xaxis.mirror": v === "box", "yaxis.mirror": v === "box",
          });
        }, "Frame")),
        field("Ticks", select([["outside", "Outside"], ["inside", "Inside"], ["", "None"]], x.ticks || "", function (v) {
          relayout({ "xaxis.ticks": v, "yaxis.ticks": v, "xaxis.minor.ticks": v && (x.minor && x.minor.ticks ? v : ""), "yaxis.minor.ticks": v && (x.minor && x.minor.ticks ? v : "") });
        }, "Tick direction")),
      ]),
      el("div", { className: "ms-studio-row" }, [
        check("Minor ticks", !!(x.minor && x.minor.ticks), function (on) {
          var dir = x.ticks || "outside";
          relayout({ "xaxis.minor.ticks": on ? dir : "", "yaxis.minor.ticks": on ? dir : "" });
        }),
        check("Mirror ticks", x.mirror === "ticks" || x.mirror === "allticks", function (on) {
          var v = on ? "ticks" : (axisFrame(x) === "box");
          relayout({ "xaxis.mirror": v, "yaxis.mirror": v });
        }),
      ]),
      el("div", { className: "ms-studio-row" }, [
        field("Axis width", numberInput(x.linewidth || 1, function (v) {
          if (v) { relayout({ "xaxis.linewidth": v, "yaxis.linewidth": v, "xaxis.tickwidth": v, "yaxis.tickwidth": v }); }
        }, { min: "0.5", max: "4", step: "0.1" })),
        field("Tick length", numberInput(x.ticklen || 5, function (v) {
          if (v !== null) { relayout({ "xaxis.ticklen": v, "yaxis.ticklen": v }); }
        }, { min: "0", max: "20", step: "1" })),
      ]),
    ]));

    // Text
    var fontFamily = (fl.font && fl.font.family) || FONTS[0][0];
    var familyValue = FONTS.some(function (f) { return f[0] === fontFamily; }) ? fontFamily : FONTS[0][0];
    var labelsHidden = !!(L.meta && L.meta.ms_studio && L.meta.ms_studio.labels_hidden);
    var firstAutoLabel = (L.annotations || []).filter(function (a) { return a && a.name === AUTO_LABEL; })[0];
    panel.appendChild(section("Text", [
      field("Font", select(FONTS, familyValue, function (v) { self.setFontFamily(v); }, "Font family")),
      el("div", { className: "ms-studio-row" }, [
        field("Title", numberInput((fl.title && fl.title.font && fl.title.font.size) || 16, function (v) {
          if (v) { relayout({ "title.font.size": v }); }
        }, { min: "8", max: "40", step: "1" })),
        field("Axis titles", numberInput((x.title && x.title.font && x.title.font.size) || 13, function (v) {
          if (v) { relayout({ "xaxis.title.font.size": v, "yaxis.title.font.size": v }); }
        }, { min: "6", max: "36", step: "1" })),
      ]),
      el("div", { className: "ms-studio-row" }, [
        field("Tick labels", numberInput((x.tickfont && x.tickfont.size) || 12, function (v) {
          if (v) { relayout({ "xaxis.tickfont.size": v, "yaxis.tickfont.size": v }); }
        }, { min: "6", max: "36", step: "1" })),
        field("Data labels", numberInput((firstAutoLabel && firstAutoLabel.font && firstAutoLabel.font.size) || 11, function (v) {
          if (v) { self.setAutoLabelSize(v); }
        }, { min: "6", max: "30", step: "1" })),
      ]),
      el("div", { className: "ms-studio-row" }, [
        check("Show title", !!(fl.title && fl.title.text), function (on) { self.toggleTitle(on); }),
        check("Show data labels", !labelsHidden, function (on) { self.setLabelsHidden(!on); }),
      ]),
    ]));

    // Traces
    var traceRows = [];
    (gd.data || []).forEach(function (t, i) {
      if (!t.name || t.showlegend === false) {
        return;
      }
      var ft = (gd._fullData || [])[i] || {};
      var color = hexColor((ft.line && ft.line.color) || (ft.marker && typeof ft.marker.color === "string" && ft.marker.color), "#1c1a1a");
      var hasLines = String(ft.mode || "").indexOf("lines") >= 0;
      var hasMarkers = String(ft.mode || "").indexOf("markers") >= 0;
      var label = stripMarkup(traceLabel(t));
      var vis = el("input", { type: "checkbox", "aria-label": "Show " + label });
      vis.checked = t.visible === undefined || t.visible === true;
      vis.addEventListener("change", function () { window.Plotly.restyle(gd, { visible: vis.checked ? true : "legendonly" }, [i]); });
      var col = el("input", { type: "color", value: color, "aria-label": "Color of " + label });
      col.addEventListener("change", function () {
        var u = {};
        if (hasLines) { u["line.color"] = col.value; }
        if (hasMarkers) { u["marker.color"] = col.value; }
        window.Plotly.restyle(gd, u, [i]);
      });
      var controls = [el("label", { className: "ms-studio-check ms-studio-trace__name" }, [vis, label]), col];
      if (hasLines) {
        controls.push(numberInput((ft.line && ft.line.width) || 1.5, function (v) {
          if (v) { window.Plotly.restyle(gd, { "line.width": v }, [i]); }
        }, { min: "0.3", max: "8", step: "0.1", "aria-label": "Line width", title: "Line width" }));
        controls.push(select([["solid", "Solid"], ["dash", "Dash"], ["dot", "Dot"], ["dashdot", "Dash-dot"]], (ft.line && ft.line.dash) || "solid", function (v) {
          window.Plotly.restyle(gd, { "line.dash": v }, [i]);
        }, "Line style"));
      } else if (hasMarkers) {
        controls.push(numberInput(typeof (ft.marker && ft.marker.size) === "number" ? ft.marker.size : 8, function (v) {
          if (v) { window.Plotly.restyle(gd, { "marker.size": v }, [i]); }
        }, { min: "2", max: "30", step: "1", "aria-label": "Marker size", title: "Marker size" }));
      }
      traceRows.push(el("div", { className: "ms-studio-trace" }, controls));
    });
    if (traceRows.length) {
      panel.appendChild(section("Curves", traceRows));
    }

    // Legend & canvas
    panel.appendChild(section("Legend & canvas", [
      el("div", { className: "ms-studio-row" }, [
        field("Legend", select([
          ["keep", "As placed"], ["auto", "Automatic"], ["tr", "Top right"], ["tl", "Top left"], ["br", "Bottom right"], ["bl", "Bottom left"],
          ["right", "Outside right"], ["below", "Below plot"], ["hidden", "Hidden"],
        ], "keep", function (v) { self.setLegend(v); }, "Legend position")),
        field("Legend size", numberInput((fl.legend && fl.legend.font && fl.legend.font.size) || 11, function (v) {
          if (v) { relayout({ "legend.font.size": v }); }
        }, { min: "6", max: "30", step: "1" })),
      ]),
      el("div", { className: "ms-studio-row" }, [
        check("Legend frame", !!(fl.legend && fl.legend.borderwidth), function (on) { relayout({ "legend.borderwidth": on ? 1 : 0 }); }),
        field("Background", select([["theme", "Theme"], ["white", "White"], ["transparent", "Transparent"]],
          fl.paper_bgcolor === "rgba(0,0,0,0)" ? "transparent" : (hexColor(fl.paper_bgcolor) === "#ffffff" ? "white" : "theme"),
          function (v) { self.setBackground(v); }, "Background")),
      ]),
    ]));

    panel.appendChild(el("div", { className: "ms-studio-row ms-studio-row--end" }, [
      el("button", { type: "button", className: "ms-studio-danger", text: "Reset all edits", onclick: function () { self.resetAll(); } }),
    ]));
  };

  Studio.prototype.setLogAxis = function (name, on) {
    var gd = this.gd;
    var update = {};
    update[name + ".type"] = on ? "log" : "linear";
    update[name + ".autorange"] = true;
    // Annotations sit in axis units (log10 on log axes); convert them with the axis.
    var coord = name === "xaxis" ? "x" : "y";
    var tailKey = name === "xaxis" ? "ax" : "ay";
    var tailRef = name === "xaxis" ? "axref" : "ayref";
    (gd.layout.annotations || []).forEach(function (a, i) {
      if (!a || (a[coord + "ref"] || coord) !== coord) {
        return;
      }
      var convert = function (v) {
        v = num(v);
        if (v === null) { return null; }
        if (on) { return v > 0 ? Math.log10(v) : null; }
        return Math.pow(10, v);
      };
      var next = convert(a[coord]);
      if (next === null) {
        update["annotations[" + i + "].visible"] = false;
      } else {
        update["annotations[" + i + "]." + coord] = next;
      }
      if (a[tailRef] === coord) {
        var tail = convert(a[tailKey]);
        if (tail !== null) {
          update["annotations[" + i + "]." + tailKey] = tail;
        }
      }
    });
    return window.Plotly.relayout(gd, update);
  };

  Studio.prototype.setFontFamily = function (family) {
    var update = {
      "font.family": family,
      "title.font.family": family,
      "xaxis.tickfont.family": family,
      "yaxis.tickfont.family": family,
      "xaxis.title.font.family": family,
      "yaxis.title.font.family": family,
      "legend.font.family": family,
    };
    (this.gd.layout.annotations || []).forEach(function (_a, i) {
      update["annotations[" + i + "].font.family"] = family;
    });
    return window.Plotly.relayout(this.gd, update);
  };

  Studio.prototype.setAutoLabelSize = function (size) {
    var update = {};
    (this.gd.layout.annotations || []).forEach(function (a, i) {
      if (a && (a.name === AUTO_LABEL || a.name === AUTO_GUIDE)) {
        update["annotations[" + i + "].font.size"] = size;
      }
    });
    var meta = Object.assign({}, this.gd.layout.meta || {});
    if (meta.ms_layout) {
      meta.ms_layout = Object.assign({}, meta.ms_layout, { guide_row_h: size + 8 });
      update.meta = meta;
    }
    var self = this;
    return self.relayoutQuiet(update).then(function () { return self.autoLayout(); }).then(function () { self.record(); });
  };

  Studio.prototype.setLabelsHidden = function (hidden) {
    var meta = Object.assign({}, this.gd.layout.meta || {});
    meta.ms_studio = Object.assign({}, meta.ms_studio || {}, { labels_hidden: hidden });
    var self = this;
    return self.relayoutQuiet({ meta: meta }).then(function () { return self.autoLayout(); }).then(function () { self.record(); });
  };

  Studio.prototype.toggleTitle = function (on) {
    var gd = this.gd;
    var meta = Object.assign({}, gd.layout.meta || {});
    var studio = Object.assign({}, meta.ms_studio || {});
    var title = gd.layout.title || {};
    var text = typeof title === "string" ? title : title.text;
    if (!on && text) {
      studio.hidden_title = text;
      meta.ms_studio = studio;
      return window.Plotly.relayout(gd, { "title.text": "", meta: meta });
    }
    if (on && studio.hidden_title) {
      var restored = studio.hidden_title;
      delete studio.hidden_title;
      meta.ms_studio = studio;
      return window.Plotly.relayout(gd, { "title.text": restored, meta: meta });
    }
    return Promise.resolve();
  };

  Studio.prototype.setLegend = function (where) {
    var gd = this.gd;
    var fl = gd._fullLayout;
    var inset = 8;
    var s = fl._size || { w: 800, h: 400 };
    var fx = inset / Math.max(1, s.w);
    var fy = inset / Math.max(1, s.h);
    var base = { "legend.xref": "paper", "legend.yref": "paper", showlegend: true, "margin.r": 28 };
    var metaLayout = (gd.layout.meta && gd.layout.meta.ms_layout) || {};
    var baseBottom = metaLayout.legend === "below" ? (metaLayout.bottom || 90) - 30 : (metaLayout.bottom || 60);
    base["margin.b"] = baseBottom;
    var corner = function (right, topSide) {
      return Object.assign(base, {
        "legend.borderwidth": 1,
        "legend.orientation": "v",
        "legend.x": right ? 1 - fx : fx,
        "legend.xanchor": right ? "right" : "left",
        "legend.y": topSide ? 1 - fy : fy,
        "legend.yanchor": topSide ? "top" : "bottom",
      });
    };
    var update;
    var meta = Object.assign({}, gd.layout.meta || {});
    meta.ms_studio = Object.assign({}, meta.ms_studio || {}, { legend_manual: where !== "auto" });
    base.meta = meta;
    switch (where) {
      case "auto":
        update = { showlegend: true, meta: meta };
        break;
      case "tr": update = corner(true, true); break;
      case "tl": update = corner(false, true); break;
      case "br": update = corner(true, false); break;
      case "bl": update = corner(false, false); break;
      case "right":
        update = Object.assign(base, {
          "legend.orientation": "v", "legend.x": 1.02, "legend.xanchor": "left",
          "legend.y": 1, "legend.yanchor": "top", "margin.r": 190,
        });
        break;
      case "below":
        update = Object.assign(base, {
          "legend.orientation": "h", "legend.xref": "container", "legend.x": 0.5, "legend.xanchor": "center",
          "legend.yref": "container", "legend.y": 0, "legend.yanchor": "bottom", "margin.b": baseBottom + 32,
          "legend.borderwidth": 0,
        });
        break;
      case "hidden":
        update = { showlegend: false, meta: meta };
        break;
      default:
        return Promise.resolve();
    }
    return window.Plotly.relayout(gd, update);
  };

  Studio.prototype.setBackground = function (mode) {
    var meta = (this.gd.layout.meta && this.gd.layout.meta.ms_harmonized) || {};
    var dark = meta.theme === "dark";
    var color = mode === "transparent" ? "rgba(0,0,0,0)" : (mode === "white" ? "#FFFFFF" : (dark ? "#1A1917" : "#FFFFFF"));
    return window.Plotly.relayout(this.gd, { paper_bgcolor: color, plot_bgcolor: color });
  };

  // ---------------------------------------------------------------- export

  Studio.prototype.toggleExport = function () {
    var self = this;
    if (self.panel && !self.panel.hidden) {
      self.panel.hidden = true;
    }
    if (!self.exportBox) {
      var fl = self.gd._fullLayout || {};
      var filename = (self.config.toImageButtonOptions && self.config.toImageButtonOptions.filename) || "axisbench_figure";
      var fmt = el("select", { "aria-label": "Format" }, [
        el("option", { value: "png", text: "PNG" }),
        el("option", { value: "svg", text: "SVG (vector)" }),
        el("option", { value: "jpeg", text: "JPEG" }),
      ]);
      var sizeSel = el("select", { "aria-label": "Size" }, EXPORT_SIZES.map(function (s) { return el("option", { value: s[0], text: s[1] }); }));
      var w = el("input", { type: "number", min: "200", max: "4000", value: String(Math.round(fl.width || 1000)), "aria-label": "Width px" });
      var h = el("input", { type: "number", min: "150", max: "4000", value: String(Math.round(fl.height || 560)), "aria-label": "Height px" });
      var dpi = el("select", { "aria-label": "Resolution" }, [
        el("option", { value: "96", text: "96 dpi (screen)" }),
        el("option", { value: "150", text: "150 dpi" }),
        el("option", { value: "300", text: "300 dpi (print)" }),
        el("option", { value: "600", text: "600 dpi" }),
      ]);
      dpi.value = "300";
      var transparent = el("input", { type: "checkbox" });
      var name = el("input", { type: "text", value: filename, "aria-label": "File name" });
      var status = el("span", { className: "ms-studio-status", role: "status" });
      var customRow = el("div", { className: "ms-studio-row" }, [el("label", {}, ["Width", w]), el("label", {}, ["Height", h])]);
      customRow.hidden = true;
      sizeSel.addEventListener("change", function () { customRow.hidden = sizeSel.value !== "custom"; });
      var variant = self.themeVariant();
      var themeCards = {};
      var themeRow = null;
      if (variant) {
        themeRow = el("div", { className: "ms-studio-themes", role: "radiogroup", "aria-label": "Download theme" },
          ["light", "dark"].map(function (tone) {
            var img = el("img", { alt: "", className: "ms-studio-theme__img" });
            var name = tone === "dark" ? "Dark" : "Light";
            var card = el("button", {
              type: "button",
              role: "radio",
              className: "ms-studio-theme",
              "data-theme": tone,
              "aria-label": "Download in " + tone + " mode",
            }, [
              el("span", { className: "ms-studio-theme__frame" }, [img]),
              el("span", { className: "ms-studio-theme__label", text: name + (tone === variant.from ? " (current)" : "") }),
            ]);
            card.addEventListener("click", function () { self.exportTheme = tone; self.markTheme(); });
            themeCards[tone] = { card: card, img: img };
            return card;
          }));
        self.exportTheme = variant.from;
      }
      self.themeCards = themeCards;
      self.previewDims = function () { return self.exportDims(sizeSel.value, num(w.value), num(h.value)); };
      sizeSel.addEventListener("change", function () { self.refreshThemePreviews(); });
      var go = el("button", { type: "button", className: "ms-studio-primary", text: "Download" });
      go.addEventListener("click", function () {
        var dims = self.exportDims(sizeSel.value, num(w.value), num(h.value));
        status.textContent = "Rendering…";
        go.disabled = true;
        self.exportImage({
          format: fmt.value,
          width: dims[0],
          height: dims[1],
          scale: fmt.value === "svg" ? 1 : (num(dpi.value) || 96) / 96,
          filename: name.value || filename,
          transparent: transparent.checked,
          theme: self.exportTheme,
        }).then(function () {
          status.textContent = "Saved.";
        }, function (err) {
          status.textContent = "Export failed: " + (err && err.message ? err.message : err);
        }).then(function () { go.disabled = false; });
      });
      self.exportBox = el("div", { className: "ms-studio-panel ms-studio-panel--export", role: "dialog", "aria-label": "Export image", hidden: true }, [
        el("div", { className: "ms-studio-panel__head" }, [
          el("strong", { text: "Export image" }),
          el("button", { type: "button", className: "ms-studio-plain", text: "Close", onclick: function () { self.toggleExport(); } }),
        ]),
        themeRow ? el("div", { className: "ms-studio-theme-group" }, [el("span", { className: "ms-studio-theme-group__label", text: "Theme" }), themeRow]) : null,
        el("label", {}, ["Format", fmt]),
        el("label", {}, ["Size", sizeSel]),
        customRow,
        el("label", {}, ["Resolution", dpi]),
        el("label", { className: "ms-studio-check" }, [transparent, "Transparent background"]),
        el("label", {}, ["File name", name]),
        el("div", { className: "ms-studio-row ms-studio-row--end" }, [status, go]),
      ]);
      self.exportBox.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
      self.exportBox.addEventListener("keydown", function (e) { e.stopPropagation(); });
      self.gd.appendChild(self.exportBox);
    }
    self.exportBox.hidden = !self.exportBox.hidden;
    if (!self.exportBox.hidden) {
      self.markTheme();
      self.refreshThemePreviews();
    }
    self.updateButtons();
  };

  Studio.prototype.themeVariant = function () {
    var meta = this.gd.layout && this.gd.layout.meta;
    var v = meta && meta.ms_theme_variant;
    return v && v.from && v.to && v.template ? v : null;
  };

  Studio.prototype.markTheme = function () {
    var self = this;
    Object.keys(self.themeCards || {}).forEach(function (tone) {
      var on = tone === self.exportTheme;
      self.themeCards[tone].card.setAttribute("aria-checked", on ? "true" : "false");
      self.themeCards[tone].card.classList.toggle("is-active", on);
    });
  };

  // Small renders of the figure as it will be exported, in both themes. They
  // are redrawn each time the dialog opens so they include the latest edits.
  Studio.prototype.refreshThemePreviews = function () {
    var self = this;
    var tones = Object.keys(self.themeCards || {});
    if (!tones.length) {
      return;
    }
    var dims = self.previewDims();
    var scale = Math.min(1, 260 / dims[0]);
    var token = (self.previewToken || 0) + 1;
    self.previewToken = token;
    tones.reduce(function (chain, tone) {
      return chain.then(function () {
        if (self.previewToken !== token) {
          return null;
        }
        var card = self.themeCards[tone];
        card.card.classList.add("is-loading");
        return self.renderImage({ format: "png", width: dims[0], height: dims[1], scale: scale, theme: tone })
          .then(function (url) {
            if (self.previewToken === token) {
              card.img.src = url;
            }
          }, function () { /* a failed preview leaves the card empty */ })
          .then(function () { card.card.classList.remove("is-loading"); });
      });
    }, Promise.resolve());
  };

  Studio.prototype.exportDims = function (preset, w, h) {
    var fl = this.gd._fullLayout || {};
    switch (preset) {
      case "col1": return [Math.round(8.5 * CM), Math.round(6.4 * CM)];
      case "col15": return [Math.round(12 * CM), Math.round(8 * CM)];
      case "col2": return [Math.round(17.5 * CM), Math.round(10 * CM)];
      case "slide": return [1280, 720];
      case "custom": return [Math.max(200, w || 1000), Math.max(150, h || 560)];
      default: return [Math.round(fl.width || 1000), Math.round(fl.height || 560)];
    }
  };

  // Render the image and hand it to the browser as a download.
  Studio.prototype.exportImage = function (opts) {
    return this.renderImage(opts).then(function (url) {
      var a = el("a", { href: url, download: opts.filename + "." + (opts.format === "jpeg" ? "jpg" : opts.format) });
      document.body.appendChild(a);
      a.click();
      a.remove();
    });
  };

  // Render an off-screen copy at the export size in the requested theme and
  // redo the label layout there; resolves to the image data URL.
  Studio.prototype.renderImage = function (opts) {
    var gd = this.gd;
    var variant = this.themeVariant();
    var layout = clone(gd.layout);
    // Fixed-size captions and axes can consume the entire one-column canvas.
    // Lay out the copy on a larger grid, then scale back to the requested size.
    var fit = layout.meta && layout.meta.ms_layout ? Math.max(1, 360 / opts.height) : 1;
    var width = opts.width * fit;
    var height = opts.height * fit;
    var holder = el("div", { className: "ms-studio-offscreen" });
    Object.assign(holder.style, { width: width + "px", height: height + "px" });
    document.body.appendChild(holder);
    layout.width = width;
    layout.height = height;
    layout.autosize = false;
    var data = gd.data.map(function (t) { return Object.assign({}, t); });
    if (variant && opts.theme === variant.to) {
      var themed = applyThemeVariant(layout, data, variant);
      layout = themed.layout;
      data = themed.data;
    }
    if (opts.transparent) {
      layout.paper_bgcolor = "rgba(0,0,0,0)";
      layout.plot_bgcolor = "rgba(0,0,0,0)";
    }
    fitExportTitle(layout, width);
    var P = window.Plotly;
    return P.newPlot(holder, data, layout, { staticPlot: true, displayModeBar: false }).then(function () {
      return fitRunLabels(holder);
    }).then(function () {
      var update = computeLayout(holder, {});
      return update ? P.relayout(holder, update) : null;
    }).then(function () {
      var again = computeLayout(holder, {});
      return again && !sameAsLayout(holder, again) ? P.relayout(holder, again) : null;
    }).then(function () {
      return P.toImage(holder, { format: opts.format, width: width, height: height, scale: opts.scale / fit });
    }).then(function (url) {
      P.purge(holder);
      holder.remove();
      return url;
    }, function (err) {
      try { P.purge(holder); } catch (e) { /* ignore */ }
      holder.remove();
      throw err;
    });
  };

  // ------------------------------------------------------------ discovery

  function attach(gd) {
    if (gd.__msStudio || !gd._fullLayout || typeof gd.on !== "function") {
      return;
    }
    var studio = new Studio(gd);
    gd.__msStudio = studio;
    studios.push(studio);
    studio.sig = studio.signature();
    studio.size = [Math.round(gd._fullLayout.width), Math.round(gd._fullLayout.height)];
    studio.autoLayout().then(function () {
      studio.base = studio.snapshot();
      studio.hist = [clone(studio.base)];
      studio.updateButtons();
      studio.sync();
    });
  }

  function scan() {
    if (!window.Plotly) {
      return;
    }
    document.querySelectorAll(".ms-result-graph .js-plotly-plot").forEach(attach);
    studios = studios.filter(function (s) { return document.body.contains(s.gd); });
  }

  var scanTimer = null;
  function scheduleScan() {
    clearTimeout(scanTimer);
    scanTimer = setTimeout(scan, 60);
  }

  document.addEventListener("keydown", function (ev) {
    var studio = activeStudio;
    if (!studio || !document.body.contains(studio.gd) || isTypingTarget(ev.target)) {
      return;
    }
    var key = ev.key.toLowerCase();
    var mod = ev.ctrlKey || ev.metaKey;
    if (mod && key === "z" && !ev.shiftKey) {
      ev.preventDefault();
      studio.undo();
    } else if (mod && (key === "y" || (key === "z" && ev.shiftKey))) {
      ev.preventDefault();
      studio.redoStep();
    } else if (key === "delete" || key === "backspace") {
      if (studio.selected || studio.activeShapeIndex() !== null) {
        ev.preventDefault();
        studio.deleteSelected();
      }
    } else if (key === "escape") {
      studio.closePopover();
      studio.closeInlineInput();
      studio.selected = null;
      if (studio.tool !== "zoom" && studio.tool !== "pan") {
        studio.setTool("zoom");
      }
      studio.updateButtons();
    }
  });

  document.addEventListener("pointerdown", function (ev) {
    studios.forEach(function (s) {
      if (s.popover && !s.popover.contains(ev.target) && !(ev.target.closest && ev.target.closest(".annotation"))) {
        s.closePopover();
        s.selected = null;
        s.updateButtons();
      }
    });
  }, true);

  document.addEventListener("DOMContentLoaded", scan);
  new MutationObserver(scheduleScan).observe(document.documentElement, { childList: true, subtree: true });
  scheduleScan();

  window.MaterialScopePlotStudio = { scan: scan, computeLayout: computeLayout, studios: function () { return studios.slice(); } };
})();
