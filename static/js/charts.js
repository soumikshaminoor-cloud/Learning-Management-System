/* Small Chart.js helper with light/dark awareness. Usage: dlmsChart("canvasId", "jsonScriptId", "bar"|"line"|"doughnut", {label}) */
window.dlmsChart = function (canvasId, dataId, type, opts) {
  opts = opts || {};
  var el = document.getElementById(canvasId), node = document.getElementById(dataId);
  if (!el || !node || !window.Chart) return;
  var data = JSON.parse(node.textContent);
  var palette = ["#2563EB", "#06B6D4", "#16A34A", "#F59E0B", "#8b5cf6", "#ef4444"];
  var isDonut = type === "doughnut";
  var chart = new Chart(el, {
    type: type,
    data: { labels: data.labels, datasets: [{
      label: opts.label || "", data: data.data,
      backgroundColor: isDonut ? palette : (type === "line" ? "rgba(6,182,212,.18)" : "#2563EB"),
      borderColor: type === "line" ? "#06B6D4" : undefined, borderWidth: isDonut ? 0 : (type === "line" ? 2 : 0),
      fill: type === "line", tension: .35, borderRadius: 6, pointRadius: type === "line" ? 2 : 0 }] },
    options: { responsive: true, maintainAspectRatio: false, cutout: isDonut ? "65%" : undefined,
      plugins: { legend: { display: isDonut, position: "bottom", labels: { color: "#667085" } } },
      scales: isDonut ? {} : { y: { beginAtZero: true, max: opts.max, ticks: { precision: 0, color: "#667085" }, grid: { color: "rgba(148,163,184,.2)" } },
                               x: { ticks: { color: "#667085", maxRotation: 0, autoSkip: true }, grid: { display: false } } } }
  });
  function applyTheme() {
    var dark = document.documentElement.getAttribute("data-bs-theme") === "dark";
    var text = dark ? "#98a2b3" : "#667085", grid = dark ? "rgba(148,163,184,.15)" : "rgba(148,163,184,.25)";
    var o = chart.options;
    o.plugins.legend.labels.color = text;
    if (o.scales.x) { o.scales.x.ticks.color = text; o.scales.y.ticks.color = text; o.scales.y.grid.color = grid; }
    chart.update("none");
  }
  document.addEventListener("themechange", applyTheme); applyTheme();
};
