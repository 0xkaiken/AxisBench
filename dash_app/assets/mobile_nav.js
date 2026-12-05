/*
 * AxisBench mobile navigation.
 *
 * Below 992px the sidebar is an off-canvas panel. The menu button in the
 * top bar opens it; the backdrop, a navigation link or Escape closes it.
 * Event delegation, because Dash re-renders the sidebar on locale and
 * theme changes.
 */
(function () {
  "use strict";

  function setOpen(open) {
    document.body.classList.toggle("nav-open", open);
    var toggle = document.querySelector(".mobile-nav-toggle");
    if (toggle) toggle.setAttribute("aria-expanded", open ? "true" : "false");
  }

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;
    if (target.closest(".mobile-nav-toggle")) {
      setOpen(!document.body.classList.contains("nav-open"));
      return;
    }
    if (!document.body.classList.contains("nav-open")) return;
    if (target.closest(".mobile-nav-backdrop") || target.closest(".sidebar a[href]")) {
      setOpen(false);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("nav-open")) setOpen(false);
  });
})();
