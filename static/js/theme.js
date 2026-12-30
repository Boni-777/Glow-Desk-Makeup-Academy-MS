// Runs before the page paints so the saved theme never flashes.
(function () {
  let theme = "light";
  try { theme = localStorage.getItem("glow-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"); } catch (e) {}
  document.documentElement.dataset.theme = theme;
})();
