// Sets the colour theme before the page paints, so a reader who chose dark never sees a light flash.
// Choices: light (the default), dark, or system. The choice is kept in this browser only.
(function () {
  var KEY = "conviction.theme.v1", root = document.documentElement, mq = window.matchMedia && matchMedia("(prefers-color-scheme: dark)");
  function stored() { try { var v = localStorage.getItem(KEY); return v === "dark" || v === "system" ? v : "light"; } catch (e) { return "light"; } }
  function apply(mode) {
    var dark = mode === "dark" || (mode === "system" && mq && mq.matches);
    root.setAttribute("data-theme", dark ? "dark" : "light");
    root.setAttribute("data-theme-mode", mode);
  }
  window.__setTheme = function (mode) {
    try { localStorage.setItem(KEY, mode); } catch (e) { /* private mode: the choice lasts for this page only */ }
    apply(mode);
  };
  if (mq && mq.addEventListener) mq.addEventListener("change", function () { if (stored() === "system") apply("system"); });
  apply(stored());
})();
