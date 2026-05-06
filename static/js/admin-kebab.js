(function () {
  "use strict";

  var GAP = 6;
  var Z = 4000;

  function panel(details) {
    return details.querySelector(".admin-kebab-panel");
  }

  function trigger(details) {
    return details.querySelector(".admin-kebab-trigger");
  }

  function closeOthers(current) {
    document.querySelectorAll("details.admin-kebab[open]").forEach(function (d) {
      if (d !== current) {
        d.removeAttribute("open");
        clearPlace(d);
      }
    });
  }

  function place(details) {
    var p = panel(details);
    var sum = trigger(details);
    if (!p || !sum || !details.open) return;
    var r = sum.getBoundingClientRect();
    p.style.position = "fixed";
    p.style.left = "auto";
    p.style.top = r.bottom + GAP + "px";
    p.style.right = Math.max(8, window.innerWidth - r.right) + "px";
    p.style.bottom = "auto";
    p.style.zIndex = String(Z);
  }

  function clearPlace(details) {
    var p = panel(details);
    if (!p) return;
    p.style.position = "";
    p.style.top = "";
    p.style.right = "";
    p.style.left = "";
    p.style.bottom = "";
    p.style.zIndex = "";
  }

  function repositionOpen() {
    document.querySelectorAll("details.admin-kebab[open]").forEach(place);
  }

  document.addEventListener(
    "toggle",
    function (ev) {
      var d = ev.target;
      if (!d || !d.classList || !d.classList.contains("admin-kebab")) return;
      if (d.open) {
        closeOthers(d);
        place(d);
      } else {
        clearPlace(d);
      }
    },
    true
  );

  window.addEventListener("resize", repositionOpen);
  document.addEventListener("scroll", repositionOpen, true);

  document.addEventListener("click", function (ev) {
    var t = ev.target;
    if (!t || !t.closest) return;
    if (t.closest(".admin-kebab")) return;
    document.querySelectorAll("details.admin-kebab[open]").forEach(function (d) {
      d.removeAttribute("open");
      clearPlace(d);
    });
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape") return;
    document.querySelectorAll("details.admin-kebab[open]").forEach(function (d) {
      d.removeAttribute("open");
      clearPlace(d);
    });
  });
})();
