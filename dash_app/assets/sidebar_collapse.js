/*
 * AxisBench desktop sidebar collapse.
 *
 * The button beside the lockup slides the sidebar off to the left; the
 * button left on the page brings it back. The choice is kept in
 * localStorage. Event delegation, because Dash re-renders the sidebar on
 * locale and theme changes. Below 992px mobile_nav.js owns the sidebar.
 */
(function () {
  "use strict";

  var STORAGE_KEY = "axisbench.sidebarCollapsed";

  function remember(collapsed) {
    try {
      window.localStorage.setItem(STORAGE_KEY, collapsed ? "1" : "0");
    } catch (error) {
      /* private mode: the choice just isn't kept */
    }
  }

  function wasCollapsed() {
    try {
      return window.localStorage.getItem(STORAGE_KEY) === "1";
    } catch (error) {
      return false;
    }
  }

  // Restore without the slide, so a reload doesn't animate the sidebar away.
  if (wasCollapsed()) {
    document.body.classList.add("sidebar-collapsed", "sidebar-no-anim");
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () {
        document.body.classList.remove("sidebar-no-anim");
      });
    });
  }

  document.addEventListener("click", function (event) {
    var target = event.target;
    if (!(target instanceof Element)) return;
    var collapse = target.closest(".sidebar-collapse-toggle");
    if (!collapse && !target.closest(".sidebar-expand-toggle")) return;
    var collapsed = Boolean(collapse);
    // Animate explicit toggles, never a resize across the mobile breakpoint.
    document.body.classList.add("sidebar-sliding");
    document.body.classList.toggle("sidebar-collapsed", collapsed);
    remember(collapsed);
    // Keep keyboard focus on the control that undoes the action.
    var next = document.querySelector(collapsed ? ".sidebar-expand-toggle" : ".sidebar-collapse-toggle");
    if (next) next.focus({ preventScroll: true });
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.body.classList.remove("sidebar-sliding");
      window.dispatchEvent(new Event("resize"));
    }
  });

  // Plotly figures resize on window resize; the content width changes without one.
  document.addEventListener("transitionend", function (event) {
    var target = event.target;
    if (target instanceof Element && target.classList.contains("sidebar-container") && event.propertyName === "width") {
      document.body.classList.remove("sidebar-sliding");
      window.dispatchEvent(new Event("resize"));
    }
  });
})();
