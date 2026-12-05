/* AxisBench technique pages: nav state, mobile menu, theme switch.
   The same behaviour as the landing's app.js, without its figures. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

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
  menu.querySelectorAll("a").forEach((a) => a.addEventListener("click", () => setMenu(false)));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) setMenu(false); });

  const themeBtn = $("[data-theme-switch]");
  const themeMeta = $('meta[name="theme-color"]');
  const syncTheme = () => {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    themeBtn.setAttribute("aria-checked", String(dark));
    themeMeta.setAttribute("content", dark ? "#0f1216" : "#f4f1ea");
  };
  syncTheme();
  themeBtn.addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    if (!reduceMotion) {
      root.classList.add("theme-anim");
      setTimeout(() => root.classList.remove("theme-anim"), 450);
    }
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("ms-theme", next); } catch (e) { /* storage unavailable: theme still switches */ }
    syncTheme();
  });

  const year = $("[data-year]");
  if (year) year.textContent = String(new Date().getFullYear());
})();
