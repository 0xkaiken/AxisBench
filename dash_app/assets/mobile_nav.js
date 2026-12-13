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

  var mobile = window.matchMedia("(max-width: 991.98px)");

  function setOpen(open, navigating) {
    document.body.classList.toggle("nav-open", open);
    var toggle = document.querySelector(".mobile-nav-toggle");
    if (toggle) toggle.setAttribute("aria-expanded", open ? "true" : "false");
    document.querySelectorAll("#workbench-main, #skip-workbench, #feedback-open, .mobile-topbar").forEach(function (el) {
      el.inert = open;
    });
    if (mobile.matches && !navigating) {
      var next = open ? document.querySelector(".mobile-nav-close") : toggle;
      if (next) next.focus();
    }
  }

  mobile.addEventListener("change", function () {
    if (document.body.classList.contains("nav-open")) setOpen(false);
  });

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;
    if (target.closest(".mobile-nav-toggle")) {
      setOpen(!document.body.classList.contains("nav-open"));
      return;
    }
    var open = document.body.classList.contains("nav-open");
    if (target.closest(".sidebar a[href]")) {
      if (open) setOpen(false, true);
      if (open || event.detail === 0) document.getElementById("workbench-main").focus({ preventScroll: true });
    } else if (open && target.closest(".mobile-nav-backdrop, .mobile-nav-close")) {
      setOpen(false);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || event.defaultPrevented || !document.body.classList.contains("nav-open")) return;
    if (document.querySelector("dialog[open], .modal.show, [role='listbox']")) return;
    setOpen(false);
  });
})();
