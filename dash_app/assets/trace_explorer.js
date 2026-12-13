/* Teaching signals only. The overview, annotations and cursors share the CSV
   downloaded by Import; nothing here writes to the project. */
(() => {
  "use strict";

  const heat = { family: "thermal", xUnit: " \u00b0C" };
  const spectrum = { family: "spectral", xUnit: " cm\u207b\u00b9" };
  const notes = {
    DSC: { ...heat, unit: "mW/mg", focus: 246, marks: [[82, "Tg", "below"], [132, "Tc"], [246, "Tm"]] },
    TGA: { ...heat, unit: "%", focus: 332, marks: [[118], [332], [482]] },
    DTA: { ...heat, unit: "\u00b5V", focus: 452, marks: [[112], [452]] },
    FTIR: { ...spectrum, unit: "%T", focus: 1728, marks: [[3330, "O-H"], [1728, "C=O"], [1240, "C-O", "above"]] },
    Raman: { ...spectrum, unit: "a.u.", focus: 1585, marks: [[521, "Si"], [1352, "D", "below"], [1585, "G"]] },
    XRD: { family: "diffraction", xUnit: "\u00b0", unit: "cts", focus: 26.64, marks: [[20.86], [26.64], [50.14]] },
  };

  async function samples(run) {
    const response = await fetch(run.csv);
    if (!response.ok) throw new Error();
    const [header, ...rows] = (await response.text()).trimEnd().split(/\r?\n/);
    if (header !== run.header || rows.length < 2) throw new Error();
    return rows.map(row => {
      const cells = row.split(",");
      if (cells.length !== 2 || cells.some(c => !c.trim() || !Number.isFinite(+c))) throw new Error();
      return { x: +cells[0], y: +cells[1] };
    });
  }

  // The six teaching grids are equidistant in acquisition order, including
  // decreasing FTIR wavenumbers. All markers use integer sample indices.
  const fraction = (pts, i) => i / (pts.length - 1);
  const indexAt = (pts, f) => Math.round(Math.max(0, Math.min(1, f)) * (pts.length - 1));
  const nearest = (pts, x) => indexAt(pts, (x - pts[0].x) / (pts.at(-1).x - pts[0].x));
  const pointer = (plot, event) => {
    const { left, width } = plot.getBoundingClientRect();
    return (event.clientX - left) / width;
  };

  function draw(plot, pts, pad) {
    const y = pts.map(p => p.y);
    const lo = Math.min(...y), span = Math.max(...y) - lo || 1;
    const height = i => pad + (1 - (y[i] - lo) / span) * (1 - 2 * pad);
    const path = pts.map((_, i) =>
      `${i ? "L" : "M"}${(1000 * fraction(pts, i)).toFixed(2)} ${(300 * height(i)).toFixed(2)}`
    ).join("");
    plot.querySelector("path").setAttribute("d", path);
    return height;
  }

  function showAxis(container, run, number) {
    const [start, label, end] = container.children;
    start.textContent = number.format(run.pts[0].x);
    label.textContent = run.axis;
    end.textContent = number.format(run.pts.at(-1).x);
  }

  function installProbe(dialog, load, copy, number, locale) {
    const plot = dialog.querySelector(".probe__plot");
    const sliders = [...dialog.querySelectorAll("input")];
    const pins = dialog.querySelectorAll(".probe__pin");
    const readings = dialog.querySelectorAll("output");
    const instrument = dialog.querySelector("[data-instrument]");
    const status = dialog.querySelector("[role=status]");
    const download = dialog.querySelector("[download]");
    let revision = 0, current, dragged;
    const signed = n => `${n >= 0.0005 ? "+" : ""}${number.format(n)}`;

    function read() {
      if (!current) return;
      const { run, height } = current;
      const [a, b] = sliders.map((slider, i) => {
        const index = slider.valueAsNumber;
        const p = run.pts[index];
        pins[i].style.left = `${fraction(run.pts, index) * 100}%`;
        pins[i].style.setProperty("--pin-y", `${height(index) * 100}%`);
        const text = `${number.format(p.x)}${run.xUnit} / ${number.format(p.y)} ${run.unit}`;
        readings[i].textContent = text;
        slider.setAttribute("aria-valuetext", text);
        return p;
      });
      const [left, right] = sliders.map(s => fraction(run.pts, s.valueAsNumber));
      plot.style.setProperty("--left", `${Math.min(left, right) * 100}%`);
      plot.style.setProperty("--span", `${Math.abs(right - left) * 100}%`);
      dialog.querySelector("[data-delta-x]").textContent = `${signed(b.x - a.x)}${run.xUnit}`;
      dialog.querySelector("[data-delta-y]").textContent = `${signed(b.y - a.y)} ${run.unit.startsWith("%") ? "pp" : run.unit}`;
    }

    sliders.forEach(slider => slider.addEventListener("input", read));
    plot.onpointerdown = event => {
      if (!current || !event.isPrimary) return;
      const index = indexAt(current.run.pts, pointer(plot, event));
      dragged = Math.abs(sliders[0].value - index) < Math.abs(sliders[1].value - index) ? sliders[0] : sliders[1];
      plot.setPointerCapture(event.pointerId);
      dragged.value = index;
      read();
    };
    plot.onpointermove = event => {
      if (!dragged || !plot.hasPointerCapture(event.pointerId)) return;
      dragged.value = indexAt(current.run.pts, pointer(plot, event));
      read();
    };
    dialog.onclose = () => {
      revision++;
      current = dragged = null;
    };

    return async (run, hit) => {
      const requested = ++revision;
      dialog.style.setProperty("--c", run.color);
      dialog.querySelector("h2").textContent = run.title;
      dialog.querySelector("[data-open]").href = run.preview;
      instrument.hidden = download.hidden = true;
      status.textContent = copy.loading;
      dialog.showModal();
      const pts = await load(run);
      if (revision !== requested || !dialog.open) return;
      if (!pts) {
        status.textContent = copy.unavailable;
        return;
      }
      current = { run, height: draw(plot, pts, 0.14) };
      showAxis(dialog.querySelector(".trace-axis"), run, number);
      dialog.querySelector("[data-signal]").textContent = run.signal;
      dialog.querySelector("[data-count]").textContent = `${pts.length.toLocaleString(locale)} ${copy.points}`;
      const b = hit ?? nearest(pts, run.focus);
      const step = Math.round(0.14 * (pts.length - 1));
      sliders.forEach((slider, i) => {
        slider.max = pts.length - 1;
        slider.value = i ? b : (b < step ? b + step : b - step);
      });
      read();
      download.href = run.csv;
      instrument.hidden = download.hidden = false;
      status.textContent = run.unit.startsWith("%") ? copy.percent : "";
    };
  }

  function mount(config) {
    const host = document.getElementById("trace-explorer");
    if (!host || !config) return window.dash_clientside.no_update;
    const { labels: copy, locale } = config;
    const runs = config.runs.map(run => ({ ...run, ...notes[run.name] }));
    const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 3, useGrouping: false });
    const summary = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: false });
    const selected = host.querySelector('[aria-selected="true"]')?.textContent;
    const root = document.createElement("div");
    root.className = "trace-grid";
    const svg = '<svg viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true"><path/></svg>';
    const axis = '<div class="trace-axis"><span></span><span></span><span></span></div>';
    root.innerHTML = `
      <section class="trace-overview">
        <header><h3></h3><span></span></header>
        <div class="rec__body"></div>
      </section>
      <section class="trace-detail">
        <div role="tablist"></div>
        <div id="trace-panel" role="tabpanel">
          <h3></h3>
          <button class="btn btn-primary" type="button" aria-haspopup="dialog"></button>
          <div class="trace-plot">${svg}<div class="trace-marks"></div></div>
          ${axis}
          <p></p><a></a>
        </div>
      </section>
      <dialog class="probe" aria-labelledby="probe-title" aria-describedby="probe-note">
        <header><h2 id="probe-title"></h2><form method="dialog"><button class="btn btn-outline-secondary" autofocus></button></form></header>
        <p id="probe-note"></p><p role="status"></p>
        <div data-instrument hidden>
          <div class="probe__units"><span data-signal></span><span data-count></span></div>
          <div class="probe__plot">${svg}<div class="probe__interval"></div>
            <div class="probe__pin"><span>A</span></div><div class="probe__pin"><span>B</span></div>
          </div>
          ${axis}
          <div class="probe__readings">
            ${["A", "B"].map(id => `<label><span></span><output data-reading="${id}"></output><input type="range" min="0" step="1"></label>`).join("")}
            <div class="probe__delta" aria-live="polite"><span></span><strong data-delta-y></strong><span data-delta-x></span></div>
          </div>
        </div>
        <footer><a class="btn btn-outline-secondary" download></a><a class="btn btn-primary" data-open></a></footer>
      </dialog>`;
    // Each Dash mount owns its event handlers and in-flight reads. A late
    // response can only draw into the original, possibly detached instrument.
    host.replaceChildren(root);
    const $ = selector => root.querySelector(selector);
    $(".trace-overview h3").textContent = copy.techniques;
    $(".trace-overview header span").textContent = copy.run;
    const body = $(".rec__body"), panel = $("#trace-panel"), tablist = $("[role=tablist]");
    const measure = $("#trace-panel button"), marks = $(".trace-marks");
    measure.textContent = copy.measure;
    $("#trace-panel a").textContent = copy.compare;
    tablist.setAttribute("aria-label", copy.techniques);
    $(".probe button").textContent = copy.close;
    $("#probe-note").textContent = copy.note;
    $(".probe [download]").textContent = copy.download;
    $(".probe [data-open]").textContent = copy.open;
    $(".probe__delta span").textContent = copy.delta;
    root.querySelectorAll(".probe label").forEach((label, i) => {
      label.querySelector("span").textContent = copy.markers[i];
      label.querySelector("input").setAttribute("aria-label", copy.markers[i]);
    });

    const inspect = installProbe($(".probe"), load, copy, number, locale);
    let active, hit = -1, cursor = 0.59;
    function reading(run) {
      if (!run.pts) return;
      const p = run.pts[indexAt(run.pts, cursor)];
      run.read[0].textContent = number.format(p.x) + run.xUnit;
      run.read[1].textContent = `${summary.format(p.y)} ${run.unit}`;
    }
    function render(run) {
      if (active !== run) return;
      const plot = $(".trace-plot");
      const scale = $("#trace-panel .trace-axis");
      marks.replaceChildren();
      scale.hidden = !run.pts;
      if (!run.pts) {
        $(".trace-plot path").removeAttribute("d");
        marks.textContent = run.request ? copy.loading : copy.unavailable;
        return;
      }
      showAxis(scale, run, number);
      const height = draw(plot, run.pts, 0.2);
      // Reserve the top and bottom margins for labels. Close neighbours
      // can use opposite edges without shifting the actual measurement.
      for (const [x, tag, edge] of run.marks) {
        const index = nearest(run.pts, x);
        const pos = fraction(run.pts, index);
        const mark = document.createElement("button");
        mark.type = "button";
        mark.setAttribute("aria-haspopup", "dialog");
        mark.className = edge || (height(index) > 0.5 ? "below" : "above");
        mark.style.left = `${pos * 100}%`;
        mark.style.setProperty("--point", `${height(index) * 100}%`);
        const label = document.createElement("span");
        label.textContent = `${tag ? tag + " " : ""}${number.format(x)}${run.family === "spectral" ? "" : run.xUnit}`;
        mark.append(label);
        mark.onclick = () => inspect(run, index);
        marks.append(mark);
      }
    }
    function load(run) {
      if (!run.request) {
        run.request = samples(run).then(pts => {
          run.pts = pts;
          draw(run.lane, pts, 0.11);
          reading(run);
          render(run);
          return pts;
        }, () => {
          run.request = null;
          run.read[0].textContent = copy.retry;
          render(run);
          return null;
        });
      }
      return run.request;
    }
    function select(run, focus) {
      active = run;
      for (const item of runs) {
        item.tab.setAttribute("aria-selected", String(item === run));
        item.tab.tabIndex = item === run ? 0 : -1;
      }
      if (focus) run.tab.focus();
      panel.setAttribute("aria-labelledby", run.tab.id);
      panel.style.setProperty("--c", run.color);
      $("#trace-panel h3").textContent = run.label;
      $("#trace-panel p").textContent = run.caption;
      $("#trace-panel a").href = run.compare;
      measure.onclick = () => inspect(run);
      load(run);
      render(run);
    }
    runs.forEach((run, i) => {
      run.color = `var(--ms-${run.family})`;
      const row = document.createElement("button");
      row.type = "button";
      row.className = "rec__row";
      row.style.setProperty("--c", run.color);
      row.setAttribute("aria-label", run.inspect);
      row.setAttribute("aria-haspopup", "dialog");
      row.setAttribute("aria-describedby", `rec-read-${i}`);
      row.innerHTML = `<span><b></b><small></small></span><span class="rec__lane">${svg}</span>
        <span class="rec__read" id="rec-read-${i}"><span></span><span></span></span>`;
      row.querySelector("b").textContent = run.name;
      row.querySelector("small").textContent = run.unit;
      run.lane = row.querySelector(".rec__lane");
      run.read = row.querySelector(".rec__read").children;
      // Click coordinates get rounded to whole pixels. Use the pointer that
      // produced the visible readout, not a different, rounded sample.
      row.onclick = e => inspect(run, e.detail && run.pts && hit >= 0 && hit <= 1 ? indexAt(run.pts, hit) : null);
      body.append(row);
      const tab = document.createElement("button");
      tab.type = "button";
      tab.id = `trace-tab-${i}`;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", panel.id);
      tab.style.setProperty("--c", run.color);
      tab.textContent = run.name;
      tab.onclick = () => select(run, true);
      tab.onkeydown = event => {
        const next = { ArrowRight: i + 1, ArrowLeft: i - 1, ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: -1 }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        select(runs[(next + runs.length) % runs.length], true);
      };
      tablist.append(tab);
      run.tab = tab;
      load(run);
    });
    body.onpointerdown = body.onpointermove = event => {
      hit = pointer(runs[0].lane, event);
      cursor = Math.min(1, Math.max(0, hit));
      body.style.setProperty("--cursor", `${cursor * 100}%`);
      runs.forEach(reading);
    };
    select(runs.find(run => run.name === selected) || runs[0], false);
    return locale;
  }

  window.dash_clientside = window.dash_clientside || {};
  window.dash_clientside.traceExplorer = { mount };
})();
